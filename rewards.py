"""XP wallet, modular avatars, visual shop and scoped peer greetings."""
import time
from flask import abort, flash, g, redirect, render_template, request, url_for

SCHEMA="""
CREATE TABLE IF NOT EXISTS avatar_appearance (
 student_id INTEGER PRIMARY KEY REFERENCES users(id),
 gender TEXT NOT NULL CHECK(gender IN ('neutral','feminine','masculine')),
 skin TEXT NOT NULL, hair TEXT NOT NULL, hair_color TEXT NOT NULL,
 height INTEGER NOT NULL CHECK(height BETWEEN 80 AND 120),
 body INTEGER NOT NULL CHECK(body BETWEEN 80 AND 120)
);
CREATE TABLE IF NOT EXISTS reward_catalog (
 id TEXT PRIMARY KEY, name TEXT NOT NULL, category TEXT NOT NULL,
 price INTEGER NOT NULL CHECK(price>=0), description TEXT NOT NULL,
 active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS reward_inventory (
 student_id INTEGER NOT NULL REFERENCES users(id), item_id TEXT NOT NULL REFERENCES reward_catalog(id),
 acquired INTEGER NOT NULL, PRIMARY KEY(student_id,item_id)
);
CREATE TABLE IF NOT EXISTS avatar_equipped (
 student_id INTEGER NOT NULL REFERENCES users(id), category TEXT NOT NULL,
 item_id TEXT NOT NULL REFERENCES reward_catalog(id), PRIMARY KEY(student_id,category)
);
CREATE TABLE IF NOT EXISTS xp_spending (
 id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES users(id),
 item_id TEXT NOT NULL REFERENCES reward_catalog(id), amount INTEGER NOT NULL CHECK(amount>=0),
 spent INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS avatar_access (
 student_id INTEGER PRIMARY KEY REFERENCES users(id), expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS greetings (
 id INTEGER PRIMARY KEY, sender INTEGER NOT NULL REFERENCES users(id),
 recipient INTEGER NOT NULL REFERENCES users(id), item_id TEXT NOT NULL REFERENCES reward_catalog(id),
 created INTEGER NOT NULL, read_at INTEGER
);
CREATE TABLE IF NOT EXISTS notice_reads (
 student_id INTEGER NOT NULL REFERENCES users(id), notice_key TEXT NOT NULL, read_at INTEGER NOT NULL,
 PRIMARY KEY(student_id,notice_key)
);
"""
SKINS={"porcelain":"#f9dfce","fair":"#f1c6a8","peach":"#e8ad89","tan":"#c58e65","brown":"#986345","deep":"#67432f"}
HAIR_COLORS={"black":"#292d39","navy":"#354864","brown":"#694637","chestnut":"#925c43","blonde":"#d5ae6c","silver":"#aab8c8","pink":"#bf819f","blue":"#4877ac"}
HAIR_STYLES={"side":"Side swept","bob":"Bob","long":"Long","bun":"Bun","ponytail":"Ponytail","spiky":"Spiky","buzz":"Buzz cut","curly":"Curly","bald":"Bald"}
DEFAULT_APPEARANCE=dict(gender="neutral",skin="fair",hair="side",hair_color="navy",height=100,body=100)
def appearance_for(con,student_id):
    row=con.execute("SELECT gender,skin,hair,hair_color,height,body FROM avatar_appearance WHERE student_id=?",(student_id,)).fetchone()
    return dict(row) if row else dict(DEFAULT_APPEARANCE)

CATALOG=[
("beret","Cloud beret","Headwear",120,"Soft blue cap"),
("headphones","Studio headphones","Headwear",260,"Padded headphones"),
("crown","Star crown","Headwear",650,"Gold points and star details"),
("glasses","Round glasses","Face",100,"Fine silver frames"),
("star_glasses","Star glasses","Face",280,"Playful star-shaped frames"),
("sweater","Sky sweater","Outfit",180,"Comfortable blue knit"),
("kimono","Sakura kimono","Outfit",580,"Rose fabric and gold sash"),
("uniform","Academy uniform","Outfit",320,"Navy jacket and ribbon"),
("book","Study book","Prop",90,"A little hardcover book"),
("wand","Star wand","Prop",500,"A golden star with a blue handle"),
("bag","Satchel","Prop",240,"Small caramel school bag"),
("wave","Friendly wave","Animation",150,"Wave hello"),
("bow","Japanese bow","Animation",200,"Polite greeting"),
("dance","Victory dance","Animation",450,"A joyful celebration"),
("cat_ears","Mooncat ears","Headwear",240,"Velvet midnight ears with pink inner details"),
("bunny_hood","Marshmallow bunny ears","Headwear",380,"Pastel plush rabbit ears"),
("flower_crown","Sakura festival crown","Headwear",480,"Five tiny blossoms and golden centers"),
("moon_staff","Moonlight staff","Prop",720,"Crescent staff with a floating star"),
("plush","Pocket panda","Prop",300,"A little panda companion to carry"),
("rotate7","3D view · 7 days","Access",350,"You and classmates can rotate your avatar for seven days."),
]
def now():return int(time.time())
def seed(con):
    con.executemany("INSERT OR IGNORE INTO reward_catalog(id,name,category,price,description) VALUES(?,?,?,?,?)",CATALOG)
def register_rewards(bp,db,require):
    def uid():return g.user["id"]
    def page(view,**kw):return render_template("app.html",page="rewards",view=view,**kw)
    def wallet(student):
        con=db()
        earned=con.execute("SELECT COALESCE(SUM(amount),0) FROM learning_xp WHERE student_id=?",(student,)).fetchone()[0]
        spent=con.execute("SELECT COALESCE(SUM(amount),0) FROM xp_spending WHERE student_id=?",(student,)).fetchone()[0]
        return dict(earned=earned,spent=spent,available=earned-spent)
    def avatar(student):
        con=db()
        eq={r["category"]:r["item_id"] for r in con.execute("SELECT * FROM avatar_equipped WHERE student_id=?",(student,))}
        eq["appearance"]=appearance_for(con,student)
        access=con.execute("SELECT expires FROM avatar_access WHERE student_id=?",(student,)).fetchone()
        return eq,(access["expires"] if access else 0)
    def peer(student):
        row=db().execute("""SELECT id,name FROM users WHERE id=? AND role='student' AND username IS NOT NULL
          AND NOT EXISTS(SELECT 1 FROM archived_students WHERE user_id=users.id)""",(student,)).fetchone()
        if not row: abort(404)
        if student!=uid() and not db().execute("""SELECT 1 FROM enrollments a JOIN courses c ON c.id=a.course_id
          JOIN courses d ON d.level=c.level AND d.published=1 JOIN enrollments b ON b.course_id=d.id
          WHERE a.student_id=? AND b.student_id=? AND c.published=1""",(uid(),student)).fetchone():
            abort(403)
        return row

    @bp.route("/avatar/customize",methods=["GET","POST"])
    @require("student")
    def customize_avatar():
        con=db()
        if request.method=="POST":
            gender=request.form.get("gender")
            skin=request.form.get("skin")
            hair=request.form.get("hair")
            color=request.form.get("hair_color")
            height=request.form.get("height",type=int)
            body=request.form.get("body",type=int)
            if gender not in ("neutral","feminine","masculine") or skin not in SKINS or hair not in HAIR_STYLES or color not in HAIR_COLORS or height is None or body is None or not 80<=height<=120 or not 80<=body<=120:
                abort(400)
            con.execute("""INSERT INTO avatar_appearance(student_id,gender,skin,hair,hair_color,height,body)
                VALUES(?,?,?,?,?,?,?) ON CONFLICT(student_id) DO UPDATE SET gender=excluded.gender,skin=excluded.skin,hair=excluded.hair,hair_color=excluded.hair_color,height=excluded.height,body=excluded.body""",(uid(),gender,skin,hair,color,height,body))
            con.commit()
            flash("Appearance saved. No XP spent.")
            return redirect(url_for("learning.customize_avatar"))
        eq,expiry=avatar(uid())
        return page("customize",equipped=eq,appearance=eq["appearance"],skins=SKINS,hair_colors=HAIR_COLORS,hair_styles=HAIR_STYLES,expiry=expiry,now=now())

    @bp.get("/shop")
    @require("student")
    def shop():
        items=db().execute("""SELECT r.*,EXISTS(SELECT 1 FROM reward_inventory i WHERE i.student_id=? AND i.item_id=r.id) owned
          FROM reward_catalog r WHERE active=1 ORDER BY category,price,id""",(uid(),)).fetchall()
        eq,expiry=avatar(uid())
        return page("shop",items=items,wallet=wallet(uid()),equipped=eq,expiry=expiry,now=now())

    @bp.post("/shop/<item_id>/buy")
    @require("student")
    def buy(item_id):
        con=db();con.execute("BEGIN IMMEDIATE")
        item=con.execute("SELECT * FROM reward_catalog WHERE id=? AND active=1",(item_id,)).fetchone()
        if not item:abort(404)
        owned=con.execute("SELECT 1 FROM reward_inventory WHERE student_id=? AND item_id=?",(uid(),item_id)).fetchone()
        if item["category"]=="Access":
            # A live access pass must expire before a new pass can be bought; refresh cannot double-charge.
            access=con.execute("SELECT expires FROM avatar_access WHERE student_id=?",(uid(),)).fetchone()
            if access and access["expires"]>now():
                con.rollback();flash("Your 3D access is already active.");return redirect(url_for("learning.shop"))
        elif owned:
            con.rollback();flash("Already in your inventory.");return redirect(url_for("learning.shop"))
        if wallet(uid())["available"]<item["price"]:
            con.rollback();flash("Not enough available XP.");return redirect(url_for("learning.shop"))
        con.execute("INSERT INTO xp_spending(student_id,item_id,amount,spent) VALUES(?,?,?,?)",(uid(),item_id,item["price"],now()))
        if item["category"]=="Access":
            con.execute("INSERT INTO avatar_access VALUES(?,?) ON CONFLICT(student_id) DO UPDATE SET expires=excluded.expires",(uid(),now()+7*86400))
        else:
            con.execute("INSERT INTO reward_inventory VALUES(?,?,?)",(uid(),item_id,now()))
            con.execute("INSERT INTO avatar_equipped VALUES(?,?,?) ON CONFLICT(student_id,category) DO UPDATE SET item_id=excluded.item_id",(uid(),item["category"],item_id))
        con.commit();flash("Purchase complete. Lifetime XP has not changed.")
        return redirect(url_for("learning.shop"))

    @bp.post("/shop/<item_id>/equip")
    @require("student")
    def equip(item_id):
        con=db();item=con.execute("""SELECT r.* FROM reward_catalog r JOIN reward_inventory i ON i.item_id=r.id
          WHERE i.student_id=? AND r.id=?""",(uid(),item_id)).fetchone()
        if not item:abort(403)
        if request.form.get("action")=="remove":
            con.execute("DELETE FROM avatar_equipped WHERE student_id=? AND category=? AND item_id=?",(uid(),item["category"],item_id))
        else:
            con.execute("INSERT INTO avatar_equipped VALUES(?,?,?) ON CONFLICT(student_id,category) DO UPDATE SET item_id=excluded.item_id",(uid(),item["category"],item_id))
        con.commit();return redirect(url_for("learning.shop"))

    @bp.get("/avatar/<int:student_id>")
    @require()
    def avatar_profile(student_id):
        if g.user["role"]=="teacher":
            student=db().execute("SELECT id,name FROM users WHERE id=? AND role='student' AND (?=1 OR created_by=?)",(student_id,g.user["owner"],uid())).fetchone()
            if not student: abort(403)
        else:
            student=peer(student_id)
        eq,expiry=avatar(student_id)
        animations=db().execute("""SELECT r.* FROM reward_catalog r JOIN reward_inventory i ON i.item_id=r.id
          WHERE i.student_id=? AND r.category='Animation' ORDER BY r.price""",(uid(),)).fetchall()
        return page("avatar",student=student,equipped=eq,expiry=expiry,now=now(),animations=animations,wallet=wallet(student_id))

    @bp.post("/avatar/<int:student_id>/greet")
    @require("student")
    def greet(student_id):
        peer(student_id)
        if student_id==uid():abort(400)
        item=request.form.get("item_id","")
        con=db();con.execute("BEGIN IMMEDIATE")
        if not con.execute("""SELECT 1 FROM reward_inventory i JOIN reward_catalog r ON r.id=i.item_id WHERE
          i.student_id=? AND i.item_id=? AND r.category='Animation'""",(uid(),item)).fetchone():abort(403)
        if con.execute("SELECT 1 FROM greetings WHERE sender=? AND recipient=? AND created>?",(uid(),student_id,now()-3600)).fetchone():
            con.rollback();flash("You can greet this learner once per hour.")
        else:
            con.execute("INSERT INTO greetings(sender,recipient,item_id,created) VALUES(?,?,?,?)",(uid(),student_id,item,now()))
            con.commit();flash("Greeting sent.")
        return redirect(url_for("learning.avatar_profile",student_id=student_id))

    @bp.get("/greetings/<int:gid>")
    @require("student")
    def greeting(gid):
        row=db().execute("""SELECT g.*,u.name FROM greetings g JOIN users u ON u.id=g.sender WHERE g.id=? AND g.recipient=?""",(gid,uid())).fetchone()
        if not row:abort(404)
        eq,expiry=avatar(row["sender"])
        return page("greeting",greeting=row,equipped=eq,expiry=expiry,now=now())

    @bp.post("/greetings/<int:gid>/read")
    @require("student")
    def read_greeting(gid):
        db().execute("UPDATE greetings SET read_at=? WHERE id=? AND recipient=? AND read_at IS NULL",(now(),gid,uid()))
        if db().execute("SELECT 1 FROM greetings WHERE id=? AND recipient=?",(gid,uid())).fetchone():
            db().execute("INSERT OR IGNORE INTO notice_reads VALUES(?,?,?)",(uid(),"greet:"+str(gid),now()))
        db().commit()
        return redirect(url_for("learning.notifications"))

    @bp.get("/reward-admin")
    @require("teacher")
    def reward_admin():
        if not g.user["owner"]:abort(403)
        return page("admin",equipped={"appearance":DEFAULT_APPEARANCE},items=db().execute("SELECT * FROM reward_catalog ORDER BY category,price").fetchall(),
                    spending=db().execute("""SELECT s.*,u.name,r.name item FROM xp_spending s JOIN users u ON u.id=s.student_id JOIN reward_catalog r ON r.id=s.item_id ORDER BY spent DESC LIMIT 100""").fetchall())

    @bp.post("/reward-admin/<item_id>")
    @require("teacher")
    def update_item(item_id):
        if not g.user["owner"]:abort(403)
        price=request.form.get("price",type=int)
        if price is None or not 0<=price<=100000:abort(400)
        db().execute("UPDATE reward_catalog SET price=?,active=? WHERE id=?",(price,int(request.form.get("active")=="1"),item_id));db().commit()
        return redirect(url_for("learning.reward_admin"))
