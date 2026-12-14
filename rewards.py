"""XP wallet, modular avatars, visual shop and scoped peer greetings."""
import time
from secrets import choice as choose_starter
from flask import abort, flash, g, redirect, render_template, request, url_for

SCHEMA="""
CREATE TABLE IF NOT EXISTS avatar_appearance (
 student_id INTEGER PRIMARY KEY REFERENCES users(id),
 gender TEXT NOT NULL CHECK(gender IN ('neutral','feminine','masculine')),
 skin TEXT NOT NULL, hair TEXT NOT NULL, hair_color TEXT NOT NULL,
 height INTEGER NOT NULL CHECK(height BETWEEN 80 AND 120),
 body INTEGER NOT NULL CHECK(body BETWEEN 80 AND 120)
);
CREATE TABLE IF NOT EXISTS avatar_details (
 student_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
 eye_color TEXT NOT NULL, eye_shape TEXT NOT NULL, face TEXT NOT NULL, basic_outfit TEXT NOT NULL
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
CREATE TABLE IF NOT EXISTS pet_progress (
 student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 item_id TEXT NOT NULL REFERENCES reward_catalog(id),
 affection INTEGER NOT NULL DEFAULT 0 CHECK(affection>=0),
 PRIMARY KEY(student_id,item_id)
);
CREATE TABLE IF NOT EXISTS pet_display (
 student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 item_id TEXT NOT NULL REFERENCES reward_catalog(id),
 shown INTEGER NOT NULL DEFAULT 1 CHECK(shown IN (0,1)),
 gear_id TEXT REFERENCES reward_catalog(id),
 PRIMARY KEY(student_id,item_id),
 UNIQUE(student_id,gear_id)
);
CREATE TABLE IF NOT EXISTS pet_food (
 student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 item_id TEXT NOT NULL REFERENCES reward_catalog(id),
 quantity INTEGER NOT NULL DEFAULT 0 CHECK(quantity>=0),
 PRIMARY KEY(student_id,item_id)
);
CREATE TABLE IF NOT EXISTS notice_reads (
 student_id INTEGER NOT NULL REFERENCES users(id), notice_key TEXT NOT NULL, read_at INTEGER NOT NULL,
 PRIMARY KEY(student_id,notice_key)
);
"""
SKINS={"porcelain":"#f9dfce","fair":"#f1c6a8","peach":"#e8ad89","tan":"#c58e65","brown":"#986345","deep":"#67432f"}
HAIR_COLORS={"black":"#292d39","navy":"#354864","brown":"#694637","chestnut":"#925c43","blonde":"#d5ae6c","silver":"#aab8c8","pink":"#bf819f","blue":"#4877ac"}
HAIR_STYLES={"side":"Side swept","bob":"Bob","long":"Long","bun":"Bun","ponytail":"Ponytail","spiky":"Spiky","buzz":"Buzz cut","curly":"Curly","bald":"Bald"}
EYE_COLORS={"brown":"#76503b","blue":"#587ba3","green":"#60886b","gray":"#7d8193","violet":"#866baf","amber":"#b88b45"}
EYE_SHAPES={"round":"Round","almond":"Almond","soft":"Soft"}
FACES={"round":"Round","oval":"Oval","heart":"Heart"}
BASIC_OUTFITS={"hoodie":"Sky hoodie","cream":"Cream knit","mint":"Mint casual","lilac":"Lilac casual"}
DETAIL_DEFAULTS=dict(eye_color="blue",eye_shape="round",face="round",basic_outfit="hoodie")
DEFAULT_APPEARANCE=dict(gender="neutral",skin="fair",hair="side",hair_color="navy",height=100,body=100)
def appearance_for(con,student_id):
    row=con.execute("SELECT gender,skin,hair,hair_color,height,body FROM avatar_appearance WHERE student_id=?",(student_id,)).fetchone()
    details=con.execute("SELECT eye_color,eye_shape,face,basic_outfit FROM avatar_details WHERE student_id=?",(student_id,)).fetchone()
    return {**(dict(row) if row else DEFAULT_APPEARANCE),**(dict(details) if details else DETAIL_DEFAULTS)}

# Age is elapsed time, not login count. Care gives a bounded developmental boost.
PET_LEVELS=(0,15,40,80,140)
GROWTH_DAYS=(0,3,10,21,45)
GROWTH_NAMES=("Baby","Juvenile","Young","Adult","Mature")
PET_CATEGORIES=("Pet","Food","PetGear","Animation","Effect","Access")
STARTER_IDS=("pet_kitten","pet_corgi","pet_bunny")
def pet_growth(acquired,affection,at=None):
    at=int(time.time()) if at is None else at
    age=max(0,(at-acquired)//86400) if acquired>0 else 0
    developmental_age=age+min(14,max(0,affection)//15)
    stage=sum(developmental_age>=n for n in GROWTH_DAYS)-1
    # Care alone cannot skip all chronological development.
    stage=min(stage,1+sum(age>=n for n in GROWTH_DAYS[2:]))
    return dict(age_days=age,growth=stage,stage=GROWTH_NAMES[stage])
def spent_xp(con,student_id):
    # Retired human cosmetics are credited back without deleting purchase history.
    return con.execute("""SELECT COALESCE(SUM(s.amount),0) FROM xp_spending s
        JOIN reward_catalog r ON r.id=s.item_id WHERE s.student_id=?
        AND r.category IN ('Pet','Food','PetGear','Animation','Effect','Access')""",(student_id,)).fetchone()[0]
FOOD_POINTS={"pet_biscuit":5,"star_fruit":12,"fish_snack":8,"berry_treat":10}
def pet_level(points):
    return sum(points>=n for n in PET_LEVELS)
def saved_avatar(con,student_id):
    eq={r["category"]:r["item_id"] for r in con.execute("SELECT category,item_id FROM avatar_equipped WHERE student_id=?",(student_id,))}
    eq={k:v for k,v in eq.items() if k in ("Animation","Effect")}
    eq["pet_only"]=True
    eq["pets"]=[dict(id=p["item_id"],level=pet_level(p["affection"]),gear=p["gear_id"],**pet_growth(p["acquired"],p["affection"]))
        for p in con.execute("""SELECT d.item_id,d.gear_id,i.acquired,COALESCE(p.affection,0) affection
          FROM pet_display d JOIN reward_inventory i ON i.student_id=d.student_id AND i.item_id=d.item_id
          LEFT JOIN pet_progress p ON p.student_id=d.student_id AND p.item_id=d.item_id
          WHERE d.student_id=? AND d.shown=1 ORDER BY i.acquired,d.item_id""",(student_id,))]
    return eq
def avatar_expiry(con,student_id):
    row=con.execute("SELECT expires FROM avatar_access WHERE student_id=?",(student_id,)).fetchone()
    return row["expires"] if row else 0
def badges_for(con,student_id):
    xp=con.execute("SELECT COALESCE(SUM(amount),0) FROM learning_xp WHERE student_id=?",(student_id,)).fetchone()[0]
    badges=[]
    if xp>=1: badges.append("First steps")
    if xp>=250: badges.append("Dedicated learner")
    if xp>=1000: badges.append("Learning star")
    if con.execute("SELECT 1 FROM pet_progress WHERE student_id=? AND affection>=80",(student_id,)).fetchone(): badges.append("Companion friend")
    return badges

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
("pet_kitten","Mochi kitten","Pet",350,"Curious cream kitten"),
("pet_bunny","Cloud bunny","Pet",420,"Bouncy little rabbit"),
("pet_dragon","Lilac dragon","Pet",850,"A tiny floating dragon"),
("pet_spirit","Starlight spirit","Pet",600,"A floating star companion"),
("pet_biscuit","Pet biscuit","Food",25,"Five affection points"),
("star_fruit","Star fruit","Food",55,"Twelve affection points"),
("pet_ribbon","Pet ribbon","PetGear",100,"A soft pink bow"),
("pet_halo","Pet halo","PetGear",200,"A golden floating ring"),
("pet_corgi","Toast corgi","Pet",450,"A cheerful little dog"),
("pet_fox","Snow fox","Pet",650,"A curious silver fox"),
("pet_puppy","Honey puppy","Pet",380,"A floppy-eared golden puppy"),
("pet_panda","Bamboo panda","Pet",550,"A gentle round panda"),
("pet_hamster","Peanut hamster","Pet",300,"A tiny curious hamster"),
("pet_penguin","Pebble penguin","Pet",500,"A waddling little penguin"),
("pet_redpanda","Maple red panda","Pet",720,"A fluffy red panda"),
("pet_turtle","Fern turtle","Pet",480,"A little green turtle"),
("pet_otter","Pudding otter","Pet",620,"A playful river otter"),
("pet_fawn","Dewdrop fawn","Pet",680,"A shy spotted fawn"),
("fish_snack","Fish snack","Food",35,"Eight affection points"),
("berry_treat","Berry treat","Food",45,"Ten affection points"),
("pet_scarf","Tiny explorer scarf","PetGear",160,"A soft teal scarf"),
("pet_wings","Cloud wings","PetGear",280,"Little cloud wings"),
("confetti","Celebration aura","Effect",280,"Floating celebratory stars"),
("fireflies","Firefly aura","Effect",380,"Gentle floating lights"),
("jump","Happy jump","Animation",220,"A joyful little bounce"),
("cuddle","Companion cuddle","Animation",480,"A friendly pose with companions"),
("rotate7","3D view · 7 days","Access",350,"You and classmates can rotate your avatar for seven days."),
]
def now():return int(time.time())
def needs_starter(con,student_id):
    return bool(con.execute("""SELECT 1 FROM users u WHERE u.id=? AND u.role='student'
        AND u.username IS NOT NULL AND NOT EXISTS(SELECT 1 FROM reward_inventory i
        JOIN reward_catalog r ON r.id=i.item_id WHERE i.student_id=u.id AND r.category='Pet')""",
        (student_id,)).fetchone())

def ensure_starter(con,student_id):
    """Grant once to an activated student with no owned pet. Caller owns write transaction."""
    if not needs_starter(con,student_id):
        return None
    item_id=choose_starter(STARTER_IDS)
    con.execute("INSERT INTO reward_inventory VALUES(?,?,?)",(student_id,item_id,now()))
    con.execute("INSERT OR IGNORE INTO pet_progress VALUES(?,?,0)",(student_id,item_id))
    con.execute("INSERT OR IGNORE INTO pet_display(student_id,item_id) VALUES(?,?)",(student_id,item_id))
    return item_id

def seed(con):
    con.executemany("INSERT OR IGNORE INTO reward_catalog(id,name,category,price,description) VALUES(?,?,?,?,?)",CATALOG)
    # Idempotent upgrade: preserve ownership and affection, show all existing companions.
    con.execute("""INSERT OR IGNORE INTO pet_display(student_id,item_id)
        SELECT i.student_id,i.item_id FROM reward_inventory i JOIN reward_catalog r ON r.id=i.item_id WHERE r.category='Pet'""")
    con.execute("""UPDATE pet_display SET gear_id=(SELECT e.item_id FROM avatar_equipped e
        JOIN reward_inventory i ON i.student_id=e.student_id AND i.item_id=e.item_id
        WHERE e.student_id=pet_display.student_id AND e.category='PetGear')
        WHERE EXISTS(SELECT 1 FROM avatar_equipped e WHERE e.student_id=pet_display.student_id
          AND e.category='Pet' AND e.item_id=pet_display.item_id)""")
    con.execute("DELETE FROM avatar_equipped WHERE category IN ('Pet','PetGear')")
    for row in con.execute("SELECT id FROM users WHERE role='student' AND username IS NOT NULL").fetchall():
        ensure_starter(con,row[0])
def register_rewards(bp,db,require):
    def uid():return g.user["id"]
    def page(view,**kw):return render_template("app.html",page="rewards",view=view,**kw)
    def wallet(student):
        con=db()
        earned=con.execute("SELECT COALESCE(SUM(amount),0) FROM learning_xp WHERE student_id=?",(student,)).fetchone()[0]
        spent=spent_xp(con,student)
        return dict(earned=earned,spent=spent,available=earned-spent)
    def avatar(student):
        con=db()
        return saved_avatar(con,student),avatar_expiry(con,student)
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
        # Keep the old URL as a safe redirect; legacy appearance data is retained.
        return redirect(url_for("learning.pets"))

    @bp.get("/inventory")
    @require("student")
    def inventory():
        return shop(True)

    @bp.get("/pets")
    @require("student")
    def pets():
        con=db();eq,expiry=avatar(uid())
        companions=[dict(p,level=pet_level(p["affection"]),**pet_growth(p["acquired"],p["affection"])) for p in con.execute("""SELECT r.*,i.acquired,COALESCE(p.affection,0) affection,d.shown,d.gear_id
          FROM reward_inventory i JOIN reward_catalog r ON r.id=i.item_id
          JOIN pet_display d ON d.student_id=i.student_id AND d.item_id=i.item_id
          LEFT JOIN pet_progress p ON p.student_id=i.student_id AND p.item_id=i.item_id
          WHERE i.student_id=? AND r.category='Pet' ORDER BY r.name""",(uid(),))]
        food=con.execute("""SELECT r.*,f.quantity FROM pet_food f JOIN reward_catalog r ON r.id=f.item_id
          WHERE f.student_id=? AND f.quantity>0 ORDER BY r.name""",(uid(),)).fetchall()
        gear=con.execute("""SELECT r.* FROM reward_inventory i JOIN reward_catalog r ON r.id=i.item_id
          WHERE i.student_id=? AND r.category='PetGear' ORDER BY r.name""",(uid(),)).fetchall()
        fed=request.args.get("fed","");fed_food=request.args.get("food","pet_biscuit")
        if fed_food not in FOOD_POINTS: fed_food="pet_biscuit"
        target=next((p for p in companions if p["id"]==fed),None)
        # A resting pet may be fed without changing its saved public visibility.
        if target and not target["shown"]:
            eq["pets"].append(dict(id=target["id"],level=target["level"],gear=target["gear_id"],growth=target["growth"],age_days=target["age_days"],stage=target["stage"]))
        return page("pets",equipped=eq,expiry=expiry,now=now(),companions=companions,food=food,gear=gear,
                    fed=fed if any(p["id"]==fed for p in companions) else "",fed_food=fed_food)

    @bp.post("/pets/<pet_id>/gear")
    @require("student")
    def pet_gear(pet_id):
        con=db();con.execute("BEGIN IMMEDIATE")
        if not con.execute("SELECT 1 FROM pet_display WHERE student_id=? AND item_id=?",(uid(),pet_id)).fetchone(): abort(403)
        gear=request.form.get("gear","")
        if gear:
            if not con.execute("""SELECT 1 FROM reward_inventory i JOIN reward_catalog r ON r.id=i.item_id
                WHERE i.student_id=? AND i.item_id=? AND r.category='PetGear'""",(uid(),gear)).fetchone(): abort(403)
            # A single purchased accessory can be worn by one pet at a time.
            con.execute("UPDATE pet_display SET gear_id=NULL WHERE student_id=? AND gear_id=?",(uid(),gear))
        con.execute("UPDATE pet_display SET gear_id=? WHERE student_id=? AND item_id=?",(gear or None,uid(),pet_id))
        con.commit();return redirect(url_for("learning.pets"))

    @bp.post("/pets/feed/<item_id>")
    @require("student")
    def feed_pet(item_id):
        if item_id not in FOOD_POINTS: abort(404)
        con=db();con.execute("BEGIN IMMEDIATE")
        pet_id=request.form.get("pet_id","")
        owned=con.execute("""SELECT d.item_id FROM pet_display d JOIN reward_inventory i
          ON i.student_id=d.student_id AND i.item_id=d.item_id WHERE d.student_id=?""",(uid(),)).fetchall()
        if not pet_id and len(owned)==1: pet_id=owned[0]["item_id"]
        if not pet_id: abort(409)
        if not any(p["item_id"]==pet_id for p in owned): abort(403)
        spent=con.execute("UPDATE pet_food SET quantity=quantity-1 WHERE student_id=? AND item_id=? AND quantity>0",(uid(),item_id))
        if spent.rowcount!=1: abort(409)
        con.execute("""INSERT INTO pet_progress VALUES(?,?,?) ON CONFLICT(student_id,item_id)
             DO UPDATE SET affection=affection+excluded.affection""",(uid(),pet_id,FOOD_POINTS[item_id]))
        con.commit()
        return redirect(url_for("learning.pets",fed=pet_id,food=item_id))

    @bp.get("/shop")
    @require("student")
    def shop(owned_only=False):
        items=db().execute("""SELECT r.*,EXISTS(SELECT 1 FROM reward_inventory i WHERE i.student_id=? AND i.item_id=r.id) owned,
          COALESCE((SELECT quantity FROM pet_food f WHERE f.student_id=? AND f.item_id=r.id),0) quantity
          FROM reward_catalog r ORDER BY category,price,id""",(uid(),uid())).fetchall()
        eq,expiry=avatar(uid())
        items=[i for i in items if i["category"] in PET_CATEGORIES and ((i["owned"] or i["quantity"] or (i["category"]=="Access" and expiry>now())) if owned_only else i["active"])]
        return page("shop",items=items,wallet=wallet(uid()),equipped=eq,expiry=expiry,now=now(),owned_only=owned_only)

    @bp.post("/shop/<item_id>/buy")
    @require("student")
    def buy(item_id):
        con=db();con.execute("BEGIN IMMEDIATE")
        item=con.execute("SELECT * FROM reward_catalog WHERE id=? AND active=1",(item_id,)).fetchone()
        if not item or item["category"] not in PET_CATEGORIES:abort(404)
        owned=con.execute("SELECT 1 FROM reward_inventory WHERE student_id=? AND item_id=?",(uid(),item_id)).fetchone()
        if item["category"]=="Access":
            # A live access pass must expire before a new pass can be bought; refresh cannot double-charge.
            access=con.execute("SELECT expires FROM avatar_access WHERE student_id=?",(uid(),)).fetchone()
            if access and access["expires"]>now():
                con.rollback();flash("Your 3D access is already active.");return redirect(url_for("learning.shop"))
        elif owned and item["category"]!="Food":
            con.rollback();flash("Already in your inventory.");return redirect(url_for("learning.shop"))
        if wallet(uid())["available"]<item["price"]:
            con.rollback();flash("Not enough available XP.");return redirect(url_for("learning.shop"))
        con.execute("INSERT INTO xp_spending(student_id,item_id,amount,spent) VALUES(?,?,?,?)",(uid(),item_id,item["price"],now()))
        if item["category"]=="Access":
            con.execute("INSERT INTO avatar_access VALUES(?,?) ON CONFLICT(student_id) DO UPDATE SET expires=excluded.expires",(uid(),now()+7*86400))
        elif item["category"]=="Food":
            con.execute("INSERT INTO pet_food VALUES(?,?,1) ON CONFLICT(student_id,item_id) DO UPDATE SET quantity=quantity+1",(uid(),item_id))
        else:
            con.execute("INSERT INTO reward_inventory VALUES(?,?,?)",(uid(),item_id,now()))
            if item["category"]=="Pet":
                con.execute("INSERT OR IGNORE INTO pet_progress VALUES(?,?,0)",(uid(),item_id))
                con.execute("INSERT INTO pet_display(student_id,item_id) VALUES(?,?)",(uid(),item_id))
            elif item["category"]!="PetGear":
                con.execute("INSERT INTO avatar_equipped VALUES(?,?,?) ON CONFLICT(student_id,category) DO UPDATE SET item_id=excluded.item_id",(uid(),item["category"],item_id))
        con.commit()
        return redirect(url_for("learning.shop"))

    @bp.post("/shop/<item_id>/equip")
    @require("student")
    def equip(item_id):
        con=db();item=con.execute("""SELECT r.* FROM reward_catalog r JOIN reward_inventory i ON i.item_id=r.id
          WHERE i.student_id=? AND r.id=?""",(uid(),item_id)).fetchone()
        if not item or item["category"] not in PET_CATEGORIES:abort(403)
        if item["category"]=="Pet":
            con.execute("UPDATE pet_display SET shown=? WHERE student_id=? AND item_id=?",(int(request.form.get("action")!="remove"),uid(),item_id))
        elif item["category"]=="PetGear":
            return redirect(url_for("learning.pets"))
        elif request.form.get("action")=="remove":
            con.execute("DELETE FROM avatar_equipped WHERE student_id=? AND category=? AND item_id=?",(uid(),item["category"],item_id))
        else:
            con.execute("INSERT INTO avatar_equipped VALUES(?,?,?) ON CONFLICT(student_id,category) DO UPDATE SET item_id=excluded.item_id",(uid(),item["category"],item_id))
        con.commit()
        return redirect(url_for({"inventory":"learning.inventory","pets":"learning.pets"}.get(request.form.get("return_to"),"learning.shop")))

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
        return page("avatar",student=student,equipped=eq,expiry=expiry,now=now(),animations=animations,wallet=wallet(student_id) if student_id==uid() or g.user["role"]=="teacher" else None,badges=badges_for(db(),student_id))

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
        return page("admin",equipped={"pet_only":True,"pets":[]},items=[i for i in db().execute("SELECT * FROM reward_catalog ORDER BY category,price") if i["category"] in PET_CATEGORIES],
                    spending=db().execute("""SELECT s.*,u.name,r.name item FROM xp_spending s JOIN users u ON u.id=s.student_id JOIN reward_catalog r ON r.id=s.item_id ORDER BY spent DESC LIMIT 100""").fetchall())

    @bp.post("/reward-admin/<item_id>")
    @require("teacher")
    def update_item(item_id):
        if not g.user["owner"]:abort(403)
        if not db().execute("SELECT 1 FROM reward_catalog WHERE id=? AND category IN ('Pet','Food','PetGear','Animation','Effect','Access')",(item_id,)).fetchone(): abort(404)
        price=request.form.get("price",type=int)
        if price is None or not 0<=price<=100000:abort(400)
        db().execute("UPDATE reward_catalog SET price=?,active=? WHERE id=?",(price,int(request.form.get("active")=="1"),item_id));db().commit()
        return redirect(url_for("learning.reward_admin"))
