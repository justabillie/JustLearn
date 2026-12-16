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
            expect(page.locator(".welcome .learning-mascot")).to_be_visible()
            assert page.locator(".welcome .learning-mascot").evaluate("(img)=>img.complete&&img.naturalWidth>0")
            assert page.locator("script[src*=chibi]").count()==0
            expect(page.get_by_text("Lesson 1 quiz",exact=True)).to_be_visible()
            expect(page.get_by_text("Writing practice",exact=True)).to_be_visible()
            shot("02-student-home-light",True)
            # A warm dock destination must switch in the same JavaScript turn,
            # without waiting for a network response or replacing the app shell.
            page.evaluate("window.fastNavHeader = document.querySelector('.top'); window.fastNavDock = document.querySelector('.dock')")
            page.wait_for_function("getPageEntry(new URL('/learn/',location.href).href)?.page",timeout=15000)
            assert page.evaluate("""() => {
                document.querySelector('.dock a[href="/learn/"]').click();
                return location.pathname==='/learn/' &&
                    document.body.classList.contains('page-learning') &&
                    document.querySelector('main').classList.contains('jl-fast-page') &&
                    document.querySelector('.top')===window.fastNavHeader &&
                    document.querySelector('.dock')===window.fastNavDock;
            }"""), "warm Learn navigation must render synchronously"
            assert page.evaluate("""() => {
                document.querySelector('.dock a[href="/"]').click();
                return location.pathname==='/' && document.body.classList.contains('page-student');
            }"""), "warm Home navigation must render synchronously"
            page.evaluate("invalidatePages()")
            assert page.evaluate("pageCache.size") == 0
            go("/me")
            page.locator("#choose-profile-photo").click()
            sample=Path(tmp)/"photo.png"
            Image.new("RGB",(480,320),(36,120,190)).save(sample)
            page.locator("#profile-photo-file").set_input_files(str(sample))
            expect(page.locator("#photo-canvas")).to_be_visible()
            expect(page.locator("#apply-photo")).to_be_visible()
            expect(page.locator("#photo-status")).to_have_text("")
            page.locator("#rotate-right").click()
            page.locator("#zoom-in").click()
            shot("17-photo-crop")
            page.locator("#apply-photo").click()
            expect(page.locator(".photo-avatar img")).to_be_visible()
            assert page.locator(".photo-avatar img").evaluate("img=>img.complete && img.naturalWidth===320")
            with sqlite3.connect(db) as con:
                assert con.execute("SELECT length(image) FROM profile_photos WHERE user_id=2").fetchone()[0]>0
            go("/")
            # Verify saved light theme even when OS prefers dark and a new tab is opened.
            page.evaluate("localStorage.setItem('jl-theme','light')")
            page.emulate_media(color_scheme="dark")
            go("/")
            expect(page.locator("html")).to_have_attribute("data-theme","light")
            page.locator("#theme").click()
            expect(page.locator("html")).to_have_attribute("data-theme","dark")
            page.locator("#theme").click()
            expect(page.locator("html")).to_have_attribute("data-theme","light")
            new_tab=ctx.new_page()
            new_tab.emulate_media(color_scheme="dark")
            new_tab.goto(base+"/learn/",wait_until="domcontentloaded")
            expect(new_tab.locator("html")).to_have_attribute("data-theme","light")
            assert new_tab.evaluate("getComputedStyle(document.body).backgroundColor")=="rgb(246, 248, 251)"
            new_tab.close()
            page.evaluate("localStorage.setItem('jl-theme','dark')")
            go("/")
            shot("03-student-home-dark",True)
            for path in ("/","/learn/","/learn/?tab=review","/learn/review","/learn/assessments","/learn/assessments?tab=tests","/learn/assessments?tab=tasks","/learn/leaderboard","/me"):
                go(path)
                expect(page.locator(".back-control")).to_have_count(0)
            for path,parent in [("/learn/courses/1","/learn/"),("/learn/lessons/1","/learn/courses/1"),("/learn/assessments?cid=1","/learn/courses/1"),("/learn/exams/1","/learn/assessments?cid=1"),("/learn/assignments/1","/learn/assessments?cid=1"),("/account","/me"),("/learn/notifications","/")]:
                go(path)
                expect(page.locator(".back-control")).to_be_visible()
                expect(page.locator(".back-control")).to_have_attribute("href",parent)
                expect(page.locator(".page-title > .back-control")).to_have_count(1)
                expect(page.locator("header .back-control")).to_have_count(0)
                shot("nav-"+re.sub(r"[^a-z0-9]+","-",path))
            go("/account")
            expect(page.locator("#choose-profile-photo")).to_be_visible()
            expect(page.locator(".compact-profile .uploaded-avatar")).to_be_visible()
            expect(page.locator("#photo-dialog")).to_have_count(1)
            go("/learn/")
            expect(page.locator(".dock a")).to_have_count(5)
            page.get_by_role("link",name="Review",exact=True).click()
            expect(page.locator(".learn-tabs a[aria-current=page]")).to_have_text("Review")
            expect(page.locator(".dock a[aria-current=page]")).to_have_text("Learn")
            shot("16-integrated-review")
            page.get_by_role("link",name="Lessons",exact=True).click()
            expect(page.locator(".learn-tabs a[aria-current=page]")).to_have_text("Lessons")
            go("/learn/lessons/1")
            expect(page.locator(".path-step.is-current")).to_be_visible()
            page.get_by_text("Everyday Japanese",exact=True).click()
            expect(page.locator(".back-control")).to_have_attribute("href","/learn/lessons/1")
            assert page.get_by_text("Start or resume practice",exact=True).count()==0
            expect(page.locator(".card-filter .select-trigger")).to_be_visible()
            expect(page.get_by_role("button",name="Shuffle remaining cards")).to_be_visible()
            page.evaluate("window.cardNavigationSentinel = 'same-document'")
            page.get_by_role("link",name="Next card").click()
            expect(page.get_by_role("link",name="Previous card")).to_be_visible()
            assert page.evaluate("window.cardNavigationSentinel")=="same-document"
            page.get_by_role("link",name="Previous card").click()
            expect(page.locator(".card-position")).to_have_text("1 / 3")
            assert page.evaluate("window.cardNavigationSentinel")=="same-document"
            card=page.locator("#practice-card")
            expect(card).to_be_visible();card.click()
            expect(card).to_have_class("panel flashcard flipped")
            shot("06-flashcard-flip")
            page.locator("#known").click()
            expect(page.get_by_text("1 / 3 answered",exact=False)).to_be_visible()
            shot("07-flashcard-next")
            go("/learn/decks/1")
            expect(page.get_by_text("1 / 3 answered",exact=False)).to_be_visible()
            page.locator(".back-control").click()
            expect(page.get_by_text("Everyday Japanese",exact=True)).to_be_visible()
            for path in ("/learn/pets","/learn/shop","/learn/inventory"):
                go(path)
                assert page.url.endswith("/me")
            go("/learn/avatar/3")
            expect(page.locator(".back-control")).to_have_attribute("href","/learn/leaderboard")
            assert not errors,errors
            ctx.close()
            teacher=browser.new_context(viewport={"width":1280,"height":900},color_scheme="light")
            page=teacher.new_page()
            page.on("pageerror",lambda e: errors.append(str(e)))
            go("/login");page.locator('input[name=username]').fill("teacher");page.locator('input[name=password]').fill("teach123")
            page.get_by_role("button",name="Sign in",exact=True).click()
            expect(page.locator(".dashboard-hero")).to_be_visible()
            shot("08-teacher-desktop")
            for path in ("/","/people","/learn/","/learn/assessments","/account"):
                go(path)
                expect(page.locator(".back-control")).to_have_count(0)
            for path,parent in [("/people/2","/people"),("/people/2/delete","/people/2"),("/learn/activity/2","/people/2"),("/learn/courses/1","/learn/"),("/learn/courses/1/delete","/learn/courses/1"),("/learn/lessons/1","/learn/courses/1"),("/learn/decks/1","/learn/lessons/1"),("/learn/cards/1/edit","/learn/decks/1"),("/learn/exams/1","/learn/assessments?cid=1"),("/learn/assignments/1","/learn/assessments?cid=1")]:
                go(path)
                expect(page.locator(".back-control")).to_be_visible()
                expect(page.locator(".back-control")).to_have_attribute("href",parent)
                expect(page.locator(".page-title > .back-control")).to_have_count(1)
                expect(page.locator("header .back-control")).to_have_count(0)
            go("/account")
            expect(page.locator(".compact-profile .quiet-icon[aria-label='Sign out']")).to_have_count(1)
            expect(page.locator("#choose-profile-photo")).to_be_visible()
            page.locator("#choose-profile-photo").click()
            teacher_photo=Path(tmp)/"teacher-photo.png"
            Image.new("RGB",(480,320),(90,140,190)).save(teacher_photo)
            page.locator("#profile-photo-file").set_input_files(str(teacher_photo))
            expect(page.locator("#photo-canvas")).to_be_visible()
            page.locator("#apply-photo").click()
            expect(page.locator(".compact-profile .uploaded-avatar")).to_be_visible()
            with sqlite3.connect(db) as con:
                assert con.execute("SELECT length(image) FROM profile_photos WHERE user_id=1").fetchone()[0]>0
            go("/learn/decks/1")
            page.evaluate("window.cardNavigationSentinel = 'same-document'")
            page.get_by_role("link",name="Next card").click()
            expect(page.locator(".card-position")).to_have_text("2/3")
            assert page.evaluate("window.cardNavigationSentinel")=="same-document"
            expect(page.get_by_role("link",name="Edit card")).to_have_attribute("href","/learn/cards/2/edit")
            go("/learn/courses/1");expect(page.locator(".mini-mascot-banner img")).to_be_visible();shot("09-teacher-course")
            go("/people");shot("11-people-directory")
            expect(page.locator(".directory-row")).to_have_count(2)
            expect(page.locator(".directory-row").nth(0)).to_contain_text("Student #1")
            expect(page.locator(".directory-row").nth(1)).to_contain_text("Student #2")
            expect(page.locator(".directory-row").first).to_be_visible()
            page.locator(".directory-row").first.click()
            expect(page.locator(".person-detail")).to_be_visible()
            expect(page.locator(".back-control")).to_have_attribute("href","/people")
            expect(page.locator("main > .page-title > .back-control")).to_have_count(1)
            shot("12-student-profile")
            expect(page.locator(".access-panel")).to_have_count(0)
            go("/people")
            page.get_by_role("button",name="+ Invite").click()
            page.locator('input[name=name]').fill("Pending student")
            page.get_by_role("button",name="Create & generate code").click()
            expect(page.locator("#activation-code")).to_be_visible()
            page.evaluate("""() => Object.defineProperty(navigator,'clipboard',{
                configurable:true,value:{writeText:async value=>{window.copiedActivationCode=value}}
            })""")
            page.locator("#copy-code").click()
            expect(page.locator("#copy-code")).to_have_text("Copied")
            assert page.locator("#copy-status").count()==0
            assert page.evaluate("window.copiedActivationCode===document.querySelector('#activation-code').textContent.trim()")
            page.wait_for_timeout(1600)
            expect(page.locator("#copy-code")).to_have_text("Copy code")
            page.get_by_text("Pending student",exact=True).click()
            expect(page.get_by_role("button",name="Generate new code")).to_be_visible()
            page.get_by_role("button",name="Generate new code").click()
            expect(page.locator("#activation-code")).to_be_visible()
            expect(page.locator(".back-control")).to_have_attribute("href","/people")
            shot("15-pending-code")
            go("/people/2")
            expect(page.locator(".person-detail .uploaded-avatar")).to_be_visible()
            page.get_by_text("Learning activity",exact=True).click()
            expect(page.locator(".back-control")).to_have_attribute("href",re.compile(r"/people/\d+$"))
            page.locator(".back-control").click()
            expect(page.locator(".person-detail")).to_be_visible()
            assert not errors,errors
            teacher.close();browser.close()
    finally:
        server.shutdown()
print("Browser checks passed; screenshots in browser-previews.")
