"""Sequential N5 flashcards and idempotent local curriculum import."""
import json
import re
import unicodedata
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS retired_curriculum_cards (id INTEGER PRIMARY KEY);
CREATE TABLE IF NOT EXISTS curriculum_tracks (
 course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
 track TEXT NOT NULL CHECK(track IN ('kanji','vocabulary')),
 lesson_id INTEGER NOT NULL UNIQUE REFERENCES lessons(id) ON DELETE CASCADE,
 PRIMARY KEY(course_id,track)
);
CREATE TABLE IF NOT EXISTS deck_sequence (
 deck_id INTEGER PRIMARY KEY REFERENCES decks(id) ON DELETE CASCADE,
 lesson_id INTEGER NOT NULL REFERENCES lessons(id) ON DELETE CASCADE,
 position INTEGER NOT NULL CHECK(position>0),
 UNIQUE(lesson_id,position)
);
"""
# Unlock is enforced against all earlier units, not just the displayed UI.
# A completed deck is one whose entire card set has been reviewed once.
def unlocked_sql(deck_expr, student_expr):
    return f"""NOT EXISTS (
      SELECT 1 FROM deck_sequence cur JOIN deck_sequence prev
      ON prev.lesson_id=cur.lesson_id AND prev.position<cur.position
      WHERE cur.deck_id={deck_expr} AND NOT EXISTS (
        SELECT 1 FROM studied_decks sd WHERE sd.deck_id=prev.deck_id
        AND sd.student_id={student_expr}))"""

def is_unlocked(con,deck_id,student_id):
    return bool(con.execute("SELECT "+unlocked_sql("?", "?"),(deck_id,student_id)).fetchone()[0])

def next_deck(con,deck_id,student_id):
    if not con.execute("SELECT 1 FROM studied_decks WHERE deck_id=? AND student_id=?",(deck_id,student_id)).fetchone():
        return None
    row=con.execute("""SELECT d.id,d.title FROM deck_sequence cur JOIN deck_sequence nxt
       ON nxt.lesson_id=cur.lesson_id AND nxt.position=cur.position+1
       JOIN decks d ON d.id=nxt.deck_id WHERE cur.deck_id=? AND d.published=1""",(deck_id,)).fetchone()
    return row if row and is_unlocked(con,row["id"],student_id) else None

HAN=re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
INTRODUCED=("山川田日月火水木金土","一二三四五六七八九十","百千万円年上下中半分","人子女男目口耳手足力","父母先生学校友毎何本","前後外左右東西南北名","牛馬魚貝雨天気車門午","大小高安新古長多少早","行来食見入出立書言飲","話読語間聞買休時週道","今会社店駅花国白空電")

def validate_payload(data):
    if data.get("format")!="justlearn-n5-v1" or set(data.get("tracks",{}))!={"kanji","vocabulary"}:
        raise ValueError("Invalid curriculum format.")
    known=set();kanji_seen=set()
    for track,total in (("kanji",11),("vocabulary",25)):
        units=data["tracks"][track]
        if [u.get("unit") for u in units]!=list(range(1,total+1)):
            raise ValueError("Invalid unit order for "+track)
        for unit in units:
            n=unit["unit"]
            if track=="kanji":
                if unit.get("introduced")!=INTRODUCED[n-1]:
                    raise ValueError(f"Unexpected kanji syllabus in unit {n}.")
                known.update(unit["introduced"])
            cards=unit.get("cards")
            if not isinstance(cards,list) or not cards or len(cards)>500:
                raise ValueError(f"Invalid cards in {track} {n}.")
            seen=set()
            for card in cards:
                front,back=card.get("front"),card.get("back")
                if not isinstance(front,str) or not isinstance(back,str) or not front.strip() or not back.strip() or len(front)>500 or len(back)>2000:
                    raise ValueError("Invalid card text.")
                front_key=unicodedata.normalize("NFKC",front.strip())
                if track=="kanji":
                    if front_key in kanji_seen or set(HAN.findall(front))-known:
                        raise ValueError(f"Duplicate or untaught kanji in unit {n}: {front}")
                    kanji_seen.add(front_key)
                key=(front_key,back.strip())
                if key in seen: raise ValueError(f"Duplicate in {track} {n}.")
                seen.add(key)
    return data

def load_payload(path):
    p=Path(path)
    if p.stat().st_size>2_000_000: raise ValueError("Curriculum file too large.")
    return validate_payload(json.loads(p.read_text(encoding="utf-8")))

def import_curriculum(con,course_id,data):
    validate_payload(data)
    course=con.execute("SELECT * FROM courses WHERE id=? AND level='N5'",(course_id,)).fetchone()
    if not course: raise ValueError("Choose an existing N5 course.")
    counts={"created_decks":0,"created_cards":0,"existing_decks":0}
    for track,title,prefix in (("kanji","Kanji","Unit"),("vocabulary","Vocabulary","Lesson")):
        existing=con.execute("SELECT lesson_id FROM curriculum_tracks WHERE course_id=? AND track=?",(course_id,track)).fetchone()
        if existing:
            lid=existing[0]
        else:
            # Reuse only a single empty compatible category. Never overwrite teacher-authored content.
            candidates=con.execute("""SELECT l.id FROM lessons l LEFT JOIN category_rules r ON r.lesson_id=l.id
              WHERE l.course_id=? AND lower(l.title)=lower(?) AND COALESCE(r.kind,'flashcards')='flashcards'
              AND NOT EXISTS(SELECT 1 FROM decks d WHERE d.lesson_id=l.id)""",(course_id,title)).fetchall()
            if len(candidates)==1: lid=candidates[0][0]
            else:
                pos=con.execute("SELECT COALESCE(MAX(position),0)+1 FROM lessons WHERE course_id=?",(course_id,)).fetchone()[0]
                lid=con.execute("INSERT INTO lessons(course_id,position,title) VALUES(?,?,?)",(course_id,pos,title)).lastrowid
            con.execute("INSERT OR IGNORE INTO category_rules VALUES(?, 'flashcards',1)",(lid,))
            con.execute("INSERT INTO curriculum_tracks VALUES(?,?,?)",(course_id,track,lid))
        for u in data["tracks"][track]:
            n=u["unit"]
            if con.execute("SELECT 1 FROM deck_sequence WHERE lesson_id=? AND position=?",(lid,n)).fetchone():
                counts["existing_decks"]+=1
                continue
            name=f"{prefix} {n}"
            if track=="kanji": name+=" · "+u["introduced"]
            did=con.execute("INSERT INTO decks(lesson_id,title,category,published) VALUES(?,?,?,1)",(lid,name,title)).lastrowid
            con.execute("INSERT INTO deck_sequence VALUES(?,?,?)",(did,lid,n))
            # Match normal editor's non-reusable card id policy.
            first=con.execute("""SELECT COALESCE(MAX(id),0)+1 FROM
              (SELECT id FROM cards UNION ALL SELECT card_id FROM practice_items UNION ALL SELECT card_id FROM card_progress UNION ALL SELECT id FROM retired_curriculum_cards)""").fetchone()[0]
            from vocab_format import convert
            values=[]
            for i,c in enumerate(u["cards"]):
                sides=convert(c["front"],c["back"]) if track=="vocabulary" else None
                values.append((first+i,did,*(sides or (c["front"],c["back"]))))
            con.executemany("INSERT INTO cards(id,deck_id,front,back) VALUES(?,?,?,?)",values)
            counts["created_decks"]+=1;counts["created_cards"]+=len(u["cards"])
    return counts

def remove_test_lessons(con,course_id):
    """Remove only legacy top-level Lesson 1–25 categories in the selected N5 course.
    The imported tracks and other courses are never targeted. Caller owns transaction."""
    tracks=con.execute("SELECT COUNT(*) FROM curriculum_tracks WHERE course_id=?",(course_id,)).fetchone()[0]
    if tracks!=2:
        raise ValueError("Import both N5 tracks before removing test lessons.")
    ids=[r[0] for r in con.execute("""SELECT l.id,l.title FROM lessons l WHERE l.course_id=?
        AND NOT EXISTS(SELECT 1 FROM curriculum_tracks t WHERE t.lesson_id=l.id)
        AND NOT EXISTS(SELECT 1 FROM deck_sequence s WHERE s.lesson_id=l.id)""",(course_id,))
        if r[1].strip().casefold() in {f"lesson {n}" for n in range(1,26)}]
    counts={"lessons":len(ids),"decks":0,"cards":0,"assessment_links":0}
    if not ids: return counts
    marks=",".join("?" for _ in ids)
    ds=f"SELECT id FROM decks WHERE lesson_id IN ({marks})"
    cs=f"SELECT id FROM cards WHERE deck_id IN ({ds})"
    counts["decks"]=con.execute(f"SELECT COUNT(*) FROM decks WHERE id IN ({ds})",ids).fetchone()[0]
    counts["cards"]=con.execute(f"SELECT COUNT(*) FROM cards WHERE id IN ({cs})",ids).fetchone()[0]
    # Remember deleted card IDs, including deleted historical test cards, so XP awards
    # and stale card URLs can never attach to a newly created card.
    con.execute(f"INSERT OR IGNORE INTO retired_curriculum_cards SELECT id FROM cards WHERE deck_id IN ({ds})",ids)
    con.execute(f"INSERT OR IGNORE INTO retired_curriculum_cards SELECT card_id FROM practice_items WHERE deck_id IN ({ds})",ids)
    revision_ids=[r[0] for r in con.execute(f"""SELECT DISTINCT s.id FROM practice_sessions s JOIN practice_items i ON i.session_id=s.id
        WHERE s.kind='revision' AND i.deck_id IN ({ds})""",ids)]
    con.execute(f"DELETE FROM card_progress WHERE card_id IN ({cs})",ids)
    con.execute(f"DELETE FROM card_progress WHERE card_id IN (SELECT card_id FROM practice_items WHERE deck_id IN ({ds}))",ids)
    con.execute(f"DELETE FROM practice_items WHERE deck_id IN ({ds}) OR session_id IN (SELECT id FROM practice_sessions WHERE deck_id IN ({ds}))",ids+ids)
    con.execute(f"DELETE FROM practice_sessions WHERE deck_id IN ({ds})",ids)
    for sid in revision_ids:
        con.execute("DELETE FROM practice_sessions WHERE id=? AND NOT EXISTS(SELECT 1 FROM practice_items WHERE session_id=?)",(sid,sid))
    con.execute(f"DELETE FROM studied_decks WHERE deck_id IN ({ds})",ids)
    # Preserve exams/assignments themselves and their submissions; only detach deleted categories.
    for table in ("exam_categories","assignment_categories"):
        counts["assessment_links"]+=con.execute(f"DELETE FROM {table} WHERE lesson_id IN ({marks})",ids).rowcount
    con.execute(f"DELETE FROM cards WHERE deck_id IN ({ds})",ids)
    con.execute(f"DELETE FROM decks WHERE lesson_id IN ({marks})",ids)
    con.execute(f"DELETE FROM category_rules WHERE lesson_id IN ({marks})",ids)
    con.execute(f"DELETE FROM lessons WHERE id IN ({marks})",ids)
    return counts
