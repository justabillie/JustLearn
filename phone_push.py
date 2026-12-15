"""Opt-in Web Push. The deployed host runs the delivery command every minute."""
import os,json,base64,re
from urllib.parse import urlparse
from datetime import datetime
from zoneinfo import ZoneInfo
from flask import abort,g,request,session,jsonify
import click
SCHEMA="""
CREATE TABLE IF NOT EXISTS push_subscriptions(
 id INTEGER PRIMARY KEY AUTOINCREMENT,student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 user_version INTEGER NOT NULL,endpoint TEXT NOT NULL UNIQUE,payload TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS push_deliveries(
 subscription_id INTEGER NOT NULL REFERENCES push_subscriptions(id) ON DELETE CASCADE,
 reminder_id INTEGER NOT NULL REFERENCES category_reminders(id) ON DELETE CASCADE,
 day TEXT NOT NULL,PRIMARY KEY(subscription_id,reminder_id,day));
"""
ZONE=ZoneInfo("Asia/Yangon")
def public_key():
    from importlib.util import find_spec
    return os.getenv("JUSTLEARN_PUSH_PUBLIC","") if find_spec("pywebpush") and os.getenv("JUSTLEARN_PUSH_PRIVATE") and os.getenv("JUSTLEARN_PUSH_SUBJECT") else ""
def valid_subscription(raw):
    try:
        data=json.loads(raw)
        endpoint=data["endpoint"]
        u=urlparse(endpoint);host=u.hostname or ""
        if u.scheme!="https" or u.username or u.password or u.port not in (None,443) or u.fragment or len(endpoint)>2048:return None
        if not (host in ("fcm.googleapis.com","updates.push.services.mozilla.com","push.services.mozilla.com") or host.endswith(".push.apple.com") or host=="web.push.apple.com"):return None
        keys={}
        for k,length in (("p256dh",65),("auth",16)):
            v=data["keys"][k]
            if not isinstance(v,str) or not re.fullmatch(r"[A-Za-z0-9_-]+={0,2}",v) or len(v)>120 or len(base64.urlsafe_b64decode(v+"="*((-len(v))%4)))!=length:return None
            keys[k]=v
        return dict(endpoint=endpoint,keys=keys)
    except (ValueError,TypeError,KeyError,AttributeError):return None
def send(payload,title,body,url,tag):
    from pywebpush import webpush
    import requests
    class NoRedirect(requests.Session):
        def request(self,*args,**kwargs):
            kwargs["allow_redirects"]=False
            return super().request(*args,**kwargs)
    data=valid_subscription(payload)
    if not data:raise ValueError("Unsupported subscription")
    with NoRedirect() as transport:
        return webpush(subscription_info=data,data=json.dumps(dict(title=title,body=body,url=url,tag=tag),ensure_ascii=False),
            vapid_private_key=os.environ["JUSTLEARN_PUSH_PRIVATE"],vapid_claims={"sub":os.environ["JUSTLEARN_PUSH_SUBJECT"]},
            ttl=900,timeout=10,requests_session=transport)
def register_push(app,db,require):
    @app.post("/push/subscribe")
    @require("student")
    def push_subscribe():
        if not public_key():abort(503)
        raw=request.form.get("subscription","")
        data=valid_subscription(raw) if len(raw)<=8192 else None
        if not data:abort(400)
        con=db();uid=g.user["id"]
        con.execute("""INSERT INTO push_subscriptions(student_id,user_version,endpoint,payload) VALUES(?,?,?,?)
          ON CONFLICT(endpoint) DO UPDATE SET student_id=excluded.student_id,user_version=excluded.user_version,payload=excluded.payload""",(uid,g.user["version"],data["endpoint"],json.dumps(data)))
        sid=con.execute("SELECT id FROM push_subscriptions WHERE endpoint=?",(data["endpoint"],)).fetchone()[0]
        con.commit();session["push_id"]=sid
        return jsonify(ok=True)
    @app.post("/push/disable")
    @require("student")
    def push_disable():
        db().execute("DELETE FROM push_subscriptions WHERE id=? AND student_id=?",(session.pop("push_id",None),g.user["id"]))
        db().commit();return jsonify(ok=True)
    @app.post("/push/test")
    @require("student")
    def push_test():
        if not public_key():abort(503)
        row=db().execute("SELECT payload FROM push_subscriptions WHERE id=? AND student_id=? AND user_version=?",(session.get("push_id"),g.user["id"],g.user["version"])).fetchone()
        if not row:abort(409)
        try: send(row[0],"JustLearn","Phone alerts are enabled.","/learn/?tab=review","jl-test")
        except Exception: return jsonify(ok=False),502
        return jsonify(ok=True)
    @app.cli.command("deliver-reminders")
    def deliver_reminders():
        if not public_key():raise click.ClickException("Configure Web Push keys on the server first.")
        from pywebpush import WebPushException
        con=db();local=datetime.now(ZONE);day=local.date().isoformat();minute=local.hour*60+local.minute
        rows=con.execute("""SELECT p.id sid,p.student_id,p.payload,r.id rid,r.lesson_id,r.time FROM push_subscriptions p JOIN users u ON u.id=p.student_id AND u.version=p.user_version
          JOIN category_reminders r ON r.student_id=u.id JOIN lessons l ON l.id=r.lesson_id JOIN courses c ON c.id=l.course_id
          JOIN enrollments e ON e.student_id=u.id AND e.course_id=c.id
          WHERE r.weekday=? AND c.published=1 AND NOT EXISTS(SELECT 1 FROM archived_students a WHERE a.user_id=u.id)""",(local.weekday(),)).fetchall()
        from reminders import learned_categories,due_after_study
        learned={}
        sent=failed=0
        for r in rows:
            uid=r["student_id"]
            if uid not in learned: learned[uid]=learned_categories(con,uid)
            if not due_after_study(learned[uid],r["lesson_id"],day):continue
            h,m=map(int,r["time"].split(":"))
            if not 0<=minute-h*60-m<15:continue
            # Claim before sending: concurrent schedulers cannot send the same reminder twice.
            result=con.execute("INSERT OR IGNORE INTO push_deliveries VALUES(?,?,?)",(r["sid"],r["rid"],day));con.commit()
            if not result.rowcount:continue
            try:
                # Generic lock-screen text avoids revealing private course content.
                send(r["payload"],"JustLearn","Time for your scheduled study session.","/learn/lessons/"+str(r["lesson_id"]),"study-"+str(r["rid"])+"-"+day)
                sent+=1
            except Exception as ex:
                failed+=1
                if isinstance(ex,WebPushException) and getattr(ex.response,"status_code",None) in (404,410):
                    con.execute("DELETE FROM push_subscriptions WHERE id=?",(r["sid"],))
                else:con.execute("DELETE FROM push_deliveries WHERE subscription_id=? AND reminder_id=? AND day=?",(r["sid"],r["rid"],day))
                con.commit()
        click.echo(f"Push deliveries: {sent} sent, {failed} failed.")
