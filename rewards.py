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

    # Old reward URLs remain safe bookmarks. Customization is retired; no purchase or
    # pet actions can modify the preserved legacy data.
    @bp.route("/avatar/customize",methods=["GET","POST"])
    @require("student")
    def customize_avatar():
        if request.method=="POST": abort(410)
        return redirect(url_for("me"))

    @bp.get("/inventory")
    @require("student")
    def inventory(): return redirect(url_for("me"))

    @bp.get("/pets")
    @require("student")
    def pets(): return redirect(url_for("me"))

    @bp.get("/shop")
    @require("student")
    def shop(): return redirect(url_for("me"))

    @bp.post("/pets/<pet_id>/gear")
    @require("student")
    def pet_gear(pet_id): abort(410)

    @bp.post("/pets/feed/<item_id>")
    @require("student")
    def feed_pet(item_id): abort(410)

    @bp.post("/shop/<item_id>/buy")
    @require("student")
    def buy(item_id): abort(410)

    @bp.post("/shop/<item_id>/equip")
    @require("student")
    def equip(item_id): abort(410)

    @bp.get("/avatar/<int:student_id>")
    @require()
    def avatar_profile(student_id):
        if g.user["role"]=="teacher":
            student=db().execute("SELECT id,name FROM users WHERE id=? AND role='student' AND (?=1 OR created_by=?)",(student_id,g.user["owner"],uid())).fetchone()
            if not student: abort(403)
            return redirect(url_for("person_profile",uid=student_id))
        student=peer(student_id)
        if student_id==uid(): return redirect(url_for("me"))
        xp=db().execute("SELECT COALESCE(SUM(amount),0) FROM learning_xp WHERE student_id=?",(student_id,)).fetchone()[0]
        return page("avatar",student=student,xp=xp,badges=badges_for(db(),student_id))

    @bp.post("/avatar/<int:student_id>/greet")
    @require("student")
    def greet(student_id): abort(410)

    @bp.get("/greetings/<int:gid>")
    @require("student")
    def greeting(gid):
        if not db().execute("SELECT 1 FROM greetings WHERE id=? AND recipient=?",(gid,uid())).fetchone():abort(404)
        return redirect(url_for("learning.notifications"))

    @bp.post("/greetings/<int:gid>/read")
    @require("student")
    def read_greeting(gid): abort(410)

    @bp.get("/reward-admin")
    @require("teacher")
    def reward_admin():
        if not g.user["owner"]:abort(403)
        return redirect(url_for("home"))

    @bp.post("/reward-admin/<item_id>")
    @require("teacher")
    def update_item(item_id):
        if not g.user["owner"]:abort(403)
        abort(410)
