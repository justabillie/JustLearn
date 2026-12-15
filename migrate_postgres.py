"""One-time atomic copy from an up-to-date SQLite DB to an empty Postgres DB.

Never writes to the source database; no passwords or row data in logs.
"""
import argparse
import os
import re
import sqlite3
from pathlib import Path
from app import ALL_SCHEMA
from postgres_db import Postgres,AUTO_TABLES

def migrate(path,url):
    path=Path(path).resolve()
    if not path.is_file():raise ValueError("SQLite database not found.")
    source=sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)
    snap=sqlite3.connect(":memory:")
    target=None
    try:
        source.backup(snap)
        if snap.execute("PRAGMA integrity_check").fetchone()[0]!="ok" or snap.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("SQLite integrity check failed.")
        tables=re.findall(r"CREATE TABLE IF NOT EXISTS (\w+)",ALL_SCHEMA,re.I)
        existing={r[0] for r in snap.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
        if set(tables)!=existing:
            raise ValueError("Source tables differ from current app schema. Run local init-db first. Missing: "+", ".join(sorted(set(tables)-existing))+"; extra: "+", ".join(sorted(existing-set(tables))))
        target=Postgres(url)
        target.begin()
        # Refuse to populate any existing user database, even if tables look empty.
        if target.raw.execute("SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_type='BASE TABLE' LIMIT 1").fetchone():
            raise ValueError("Target database is not empty. No changes made.")
        target.executescript(ALL_SCHEMA)
        # Activity triggers would synthesize records before the original study_days
        # table is copied. Disable ONLY our four triggers during the import.
        trigger_tables={"practice_items":"day_on_rating","attempts":"day_on_exam","submissions":"day_on_assignment","lecture_completions":"day_on_lecture"}
        for table,trigger in trigger_tables.items():
            target.raw.execute(f'ALTER TABLE "{table}" DISABLE TRIGGER "{trigger}"')
        counts={}
        for table in tables:
            columns=[r[1] for r in snap.execute(f'PRAGMA table_info("{table}")')]
            names=", ".join('"'+c+'"' for c in columns)
            rows=snap.execute(f'SELECT {names} FROM "{table}"'+(' ORDER BY id' if table=="users" else ""))
            sql=f'INSERT INTO "{table}" ({names}) VALUES ('+",".join("?" for _ in columns)+")"
            n=0
            while batch:=rows.fetchmany(200):
                target.executemany(sql,batch);n+=len(batch)
            if target.raw.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]!=n:
                raise ValueError("Row count mismatch in "+table)
            counts[table]=n
            if table in AUTO_TABLES:
                target.raw.execute("SELECT setval(pg_get_serial_sequence(%s,'id'),GREATEST(COALESCE(MAX(id),0),1),COUNT(*)>0) FROM "+'"'+table+'"',(table,))
        for table,trigger in trigger_tables.items():
            target.raw.execute(f'ALTER TABLE "{table}" ENABLE TRIGGER "{trigger}"')
        target.commit()
        return counts
    except BaseException:
        if target:target.rollback()
        raise
    finally:
        if target:target.close()
        snap.close();source.close()

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",nargs="?",default="instance/justlearn.sqlite3")
    args=parser.parse_args()
    url=os.getenv("DATABASE_URL")
    if not url:parser.error("Set DATABASE_URL privately in your terminal.")
    try:counts=migrate(args.source,url)
    except Exception as exc:
        print("Migration stopped:",str(exc) if isinstance(exc,ValueError) else type(exc).__name__)
        raise SystemExit(1)
    print("Migration committed:",sum(counts.values()),"rows in",len(counts),"tables.")
    for key in ("users","courses","lessons","decks","cards","learning_xp","card_progress","profile_photos"):
        print(key,counts.get(key,0))
