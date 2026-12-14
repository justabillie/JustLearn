"""Real-browser acceptance checks. Uses a disposable DB, never the user's data."""
import os
import re
import tempfile
import time
import threading
import sqlite3
from pathlib import Path
from PIL import Image
from werkzeug.security import generate_password_hash
from werkzeug.serving import make_server
from playwright.sync_api import sync_playwright, expect
from app import create_app

OUT=Path("browser-previews")
OUT.mkdir(exist_ok=True)
for asset in ("brand-mark.webp","brand-icons.webp"):
    with Image.open(Path("static")/asset) as im:
        im.load()
        assert im.width>0

with tempfile.TemporaryDirectory() as tmp:
    db=Path(tmp)/"visual.sqlite3"
    app=create_app({"TESTING":True,"SECRET_KEY":"browser-only-test-secret-"*3,"DATABASE":str(db),"SESSION_COOKIE_SECURE":False})
    runner=app.test_cli_runner()
    assert runner.invoke(args=["init-db"]).exit_code==0
    assert runner.invoke(args=["create-owner","--name","Teacher","--username","teacher","--password","teach123"]).exit_code==0
    ts=int(time.time())
    with sqlite3.connect(db) as con:
        con.execute("INSERT INTO users(id,name,role,created_by,username,password_hash,created_at) VALUES(2,'Hana','student',1,'hana',?,?)",(generate_password_hash("learn123"),ts))
        con.execute("INSERT INTO users(id,name,role,created_by,username,password_hash,created_at) VALUES(3,'Ren','student',1,'ren',?,?)",(generate_password_hash("learn123"),ts))
        con.execute("INSERT INTO courses(id,teacher_id,level,title,published) VALUES(1,1,'N5','Japanese N5',1)")
        con.execute("INSERT INTO lessons(id,course_id,position,title) VALUES(1,1,1,'Lesson 1')")
        con.executemany("INSERT INTO enrollments VALUES(1,?)",[(2,),(3,)])
        con.execute("INSERT INTO decks(id,lesson_id,title,category,published) VALUES(1,1,'Everyday Japanese','Vocabulary',1)")
        con.executemany("INSERT INTO cards(id,deck_id,front,back) VALUES(?,1,?,?)",[(1,"学校","がっこう · School"),(2,"先生","せんせい · Teacher"),(3,"学生","がくせい · Student")])
        con.execute("INSERT INTO exams(id,course_id,title,opens,closes,minutes,max_attempts,pass_mark,published) VALUES(1,1,'Lesson 1 quiz',?,?,15,2,70,1)",(ts-60,ts+86400))
        con.execute("INSERT INTO assignments(id,course_id,title,instructions,due,published) VALUES(1,1,'Writing practice','Write three sentences.',?,1)",(ts+86400,))
        con.execute("INSERT INTO learning_xp(student_id,level,source,source_id,amount,earned_at) VALUES(2,'N5','fixture','1',1200,?)",(ts,))
    server=make_server("127.0.0.1",0,app,threaded=True)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    base=f"http://127.0.0.1:{server.server_port}"
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
            ctx=browser.new_context(viewport={"width":390,"height":844},device_scale_factor=1,is_mobile=True,has_touch=True,color_scheme="light")
            page=ctx.new_page();errors=[]
            page.on("pageerror",lambda e: errors.append(str(e)))
            def go(path):
                page.goto(base+path,wait_until="networkidle")
            def shot(name,full=False):
                page.screenshot(path=str(OUT/(name+".png")),full_page=full,animations="disabled")
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"),"horizontal overflow on "+name
            go("/login")
            shot("01-login-light")
            page.locator('input[name=username]').fill("hana")
            page.locator('input[name=password]').fill("learn123")
            page.get_by_role("button",name="Sign in",exact=True).click()
            expect(page.locator(".welcome")).to_be_visible()
            expect(page.locator(".welcome .chibi-view")).to_have_attribute("data-render-state","ready")
            assert page.locator(".welcome .chibi-view").evaluate("(c)=>c.getContext('2d').getImageData(0,0,c.width,c.height).data.some((v,i)=>i%4===3&&v>100)")
            expect(page.get_by_text("Lesson 1 quiz",exact=True)).to_be_visible()
            expect(page.get_by_text("Writing practice",exact=True)).to_be_visible()
            shot("02-student-home-light",True)
            # Verify saved light theme even when OS prefers dark and a new tab is opened.
            page.evaluate("localStorage.setItem('jl-theme','light')")
            page.emulate_media(color_scheme="dark")
            go("/")
            expect(page.locator("html")).to_have_attribute("data-theme","light")
            new_tab=ctx.new_page()
            new_tab.emulate_media(color_scheme="dark")
            new_tab.goto(base+"/learn/",wait_until="domcontentloaded")
            expect(new_tab.locator("html")).to_have_attribute("data-theme","light")
            assert new_tab.evaluate("getComputedStyle(document.body).backgroundColor")=="rgb(246, 248, 251)"
            new_tab.close()
            go("/learn/pets")
            expect(page.locator(".pet-detail")).to_have_count(1)
            expect(page.locator(".pet-detail")).to_contain_text("Baby")
            assert page.locator(".profile-showcase .chibi-view").evaluate("(c)=>JSON.parse(c.dataset.equipped).pets.length")==1
            expect(page.locator(".pet-detail")).to_have_count(1)
            expect(page.locator(".pet-detail")).to_contain_text("Baby")
            go("/learn/shop")
            expect(page.locator(".wallet-main h2")).to_have_text("1200")
            expect(page.locator(".shop-item[data-id=beret]")).to_have_count(0)
            expect(page.locator(".shop-item[data-id=pet_puppy]")).to_be_visible()
            page.evaluate("localStorage.setItem('jl-theme','dark')")
            go("/")
            shot("03-student-home-dark",True)
            go("/learn/shop")
            expect(page.locator(".chibi-view")).to_have_attribute("data-render-state","ready")
            expect(page.locator(".item-thumb").first).to_have_attribute("data-render-state","ready")
            page.locator('[data-shop-tab="Pet"]').click()
            assert page.locator(".shop-item:visible").count()==14
            page.locator('[data-item="pet_puppy"].item-preview').click()
            expect(page.locator("#preview-label")).to_contain_text("Honey puppy")
            page.locator('[data-item="pet_puppy"].item-preview').click()
            expect(page.locator("#preview-label")).to_have_text("Removed from preview")
            page.locator('[data-item="pet_puppy"].item-preview').click()
            shot("04-shop-dark",True)
            page.locator("#compare-avatar").click()
            expect(page.locator("#compare-avatar")).to_contain_text("Show try-on")
            page.locator("#compare-avatar").click()
            page.locator("#shop-action").click()
            expect(page.locator("#confirm-sheet")).to_be_visible()
            page.locator("#confirm-cancel").click()
            expect(page.locator(".wallet-main h2")).to_have_text("1200")
            page.locator('[data-shop-tab="Animation"]').click()
            wave=page.locator('[data-item="wave"].item-thumb')
            wave.scroll_into_view_if_needed()
            initial_wave=wave.evaluate("(c)=>c.toDataURL()")
            page.wait_for_function("(old)=>document.querySelector('.item-thumb[data-item=wave]').toDataURL()!==old",arg=initial_wave)
            shot("05-greeting-preview")
            go("/learn/decks/1")
            page.get_by_role("button",name="Start or resume practice").click()
            card=page.locator("#practice-card")
            expect(card).to_be_visible();card.click()
            expect(card).to_have_class("panel flashcard flipped")
            shot("06-flashcard-flip")
            page.locator("#known").click()
            expect(page.get_by_text("1 / 3 answered",exact=False)).to_be_visible()
            shot("07-flashcard-next")
            with sqlite3.connect(db) as con:
                con.executemany("INSERT OR IGNORE INTO reward_inventory VALUES(2,?,0)",[("pet_dragon",),("wave",)])
                con.executemany("INSERT OR IGNORE INTO pet_display(student_id,item_id) VALUES(2,?)",[("pet_dragon",)])
                con.execute("INSERT INTO avatar_equipped VALUES(2,'Animation','wave')")
                con.execute("INSERT INTO pet_food VALUES(2,'pet_biscuit',2)")
                con.execute("INSERT INTO avatar_access VALUES(2,?)",(int(time.time())+86400,))
            go("/learn/avatar/2")
            full=page.locator(".profile-showcase .chibi-view")
            expect(full).to_have_attribute("data-rotate","1")
            expect(full).to_have_attribute("data-animation","wave")
            assert full.evaluate("(c)=>JSON.parse(c.dataset.equipped).pets.length")==2
            before=full.evaluate("(c)=>c.toDataURL()")
            page.wait_for_function("(old)=>document.querySelector('.profile-showcase .chibi-view').toDataURL()!==old",arg=before)
            shot("13-multi-pet-profile")
            go("/learn/pets")
            expect(page.locator(".pet-detail")).to_have_count(2)
            page.locator(".pet-detail").filter(has_text="Lilac dragon").locator("summary").click()
            page.get_by_role("button",name="Feed Lilac dragon Pet biscuit").click()
            expect(page.locator(".profile-showcase .chibi-view")).to_have_attribute("data-animation","feed:pet_dragon:pet_biscuit")
            shot("14-pet-feeding")
            go("/learn/inventory")
            expect(page.locator(".shop-item[data-id=pet_dragon]")).to_be_visible()
            expect(page.locator(".back-control")).to_have_attribute("href","/learn/avatar/2")
            assert not errors,errors
            ctx.close()
            teacher=browser.new_context(viewport={"width":1280,"height":900},color_scheme="light")
            page=teacher.new_page()
            page.on("pageerror",lambda e: errors.append(str(e)))
            go("/login");page.locator('input[name=username]').fill("teacher");page.locator('input[name=password]').fill("teach123")
            page.get_by_role("button",name="Sign in",exact=True).click()
            expect(page.locator(".dashboard-hero")).to_be_visible()
            shot("08-teacher-desktop")
            go("/learn/courses/1");shot("09-teacher-course")
            go("/people");shot("11-people-directory")
            expect(page.locator(".directory-row").first).to_be_visible()
            page.locator(".directory-row").first.click()
            expect(page.locator(".person-detail")).to_be_visible()
            expect(page.locator(".back-control")).to_have_attribute("href","/people")
            shot("12-student-profile")
            page.get_by_text("Learning activity",exact=True).click()
            expect(page.locator(".back-control")).to_have_attribute("href",re.compile(r"/people/\d+$"))
            page.locator(".back-control").click()
            expect(page.locator(".person-detail")).to_be_visible()
            assert not errors,errors
            teacher.close();browser.close()
    finally:
        server.shutdown()
print("Browser checks passed; screenshots in browser-previews.")
