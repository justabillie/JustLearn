# JustLearn 学

Integrated local development build — authentication, courses, practice, assessments, rewards, avatar shop and notifications. **Not production-ready.** No real student records should be entered until security and deployment acceptance are complete.

## Run locally (Python 3.11+)
    python3 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
    export JUSTLEARN_SECRET="$(python -c 'import secrets; print(secrets.token_hex(32))')"
    flask --app app init-db
    flask --app app create-owner
    flask --app app run

Visit http://127.0.0.1:5000. Sign in with the owner username/password you chose at the interactive prompt. Create one Test Student in the teacher dashboard, copy the activation code, and open the activation screen in a private browser. No default credentials or public registration. Keep the same secret across restarts; changing it invalidates sessions. Database and secrets are ignored by Git.

For same-LAN testing only, use flask --app app run --host=0.0.0.0 on a trusted network, never public internet. Do not use real credentials on HTTP. Production requires HTTPS, JUSTLEARN_SECURE_COOKIE=1, a durable database, a stable secret, production WSGI server, backup, distributed rate limiting, and security review.

## Tests
    python -m unittest discover -s tests -v

## Scope
Phase 1: owner bootstrap, teacher/student invitation, one-time 24-hour activation, regeneration for pending accounts, password approval/change for logged-in students and teachers, session invalidation, role/scoped authorization, local mobile UI, reduced-motion support. Teacher creation is owner-only, teachers manage students they create. Forgotten-password recovery is not yet implemented. A test student is created manually via teacher UI, not hardcoded.

See docs/roadmap.md for the remaining system. No textbook content is bundled; author your own cards. No 3D avatar assets yet. The SVG/CSS brand implementation is a web approximation of the approved 学 direction, not the exact generated branding image.

## Phase 2 upgrade and use
After pulling development, run pip install -r requirements.txt and flask --app app init-db (additive schema; does not reset accounts). Sign in as teacher, open Courses, create the N5 Minna no Nihongo course with 25 lesson slots, enroll your test student, publish the course, create a set in Lesson 1, add cards with text and/or optional pictures on either side, then publish the set. The student can browse assigned published courses and sets. Learning sessions, memorization, revision and tracking are Phase 3. Uploaded images are validated, resized, re-encoded and stored privately in SQLite; production storage and backup decisions remain open.

## Practice upgrade
Run flask --app app init-db after pulling. Student Learn > course > lesson > set starts persistent practice. Review opens per-level daily review and settings. Teacher Home > Learning activity shows the student's session history. XP awards are provisional: +2 per first card, +20 per completed daily revision. Streak is consecutive completed daily revisions, per level, Asia/Yangon day boundaries. In-app review reminders only; scheduled device notifications, actual wallet spending and shop remain unimplemented. Ranking currently includes enrolled active students at the same level, using display names. All existing data is preserved; archive duplicate student accounts rather than deleting them. An existing daily revision does not change when settings change until the next day.

## Assessments and progression
After additive init-db, open Tests & assignments. Teachers can author 2–6 option MCQs with optional question images, set open/close time, duration, pass mark, attempt limit and retake requirement, and publish. Randomized question/option ordering is persisted per attempt. Assignments support text and image responses, review and feedback. Configure an optional next-level course; progression requires every published set studied and every required published assessment passed/accepted. Current question format is MCQ only; listening, grouped reading, audio/PDF assignment submissions and a complete reminder inbox remain future work. Provisional XP: first exam pass +50, first accepted assignment +30. Deadlines use Myanmar time.

## Rewards, avatars and notifications
Run init-db to seed the shop. Available XP is lifetime earned XP minus immutable purchase records; spending never changes the leaderboard. Items have procedural 3D thumbnails, modular chibi try-on, inventory and equip controls. 7-day public rotation pass expires server-side; renewal is allowed after expiry. Shop preview is freely rotatable. Preset greetings and show-off animations are available to peers sharing an enrolled level, with a one-per-hour recipient limit. Owner can adjust prices and visibility. The built-in geometry renderer is a functional prototype, not a final artist-authored or rigged chibi asset set. In-app notifications and home tasks are computed from test/assignment/review state; no background push delivery. Prices, XP rules, privacy scope, Myanmar timezone and cooldown are provisional defaults.

## Integrated build notes
After pulling, stop the old process, activate your virtual environment, install requirements, and run flask --app app init-db before starting. No database reset is needed. Teacher Home has separate People management; account creation uses idempotent form tokens and duplicate-name confirmation. Archive the duplicate account only after checking its ID, username and activity. Student Home surfaces urgent tasks and notifications; navigation uses Home/Learn/Tests/Tasks/Me. Manifest and network-only service worker provide basic PWA groundwork; actual installability and iOS/Android physical testing remain unverified. Authenticated pages are not cached. Tailored SVG icons and procedural 3D avatars are implemented; final generated brand asset integration and visual acceptance remain outstanding. Do not deploy until HTTPS, persistent database, stable secret, backups, push delivery and production security have been addressed.

## Visual rebuild
The approved 学 branding-board crops are integrated directly (compact WebP logo/icon sprites); new light/dark design system, grouped iOS-style lists, genuine urgent home dashboard, individual stats, sticky visual fitting room, live try-on, purchase sheet, card flip and swipe transition, delayed orbital loading and smooth WebGL chibi geometry are now implemented. The avatar uses original procedural articulated geometry, not generated or artist-authored character meshes; WebGL is required for customization rendering. No database schema changes in this visual rebuild. Final visual acceptance and physical iOS/Android checks are still required.

## Compact appearance update
Run init-db once after pulling (additive avatar_appearance table). Basic avatar appearance is free and persists by student ID; gender presentation, six skin tones, nine hairstyles, eight hair colors, and height/body sliders (80–120%) are independent of accessory ownership and XP. All hair styles are available for all genders. Accessories, paid animations and public 3D passes still use the existing wallet. Local theme is initialized synchronously before CSS with a cookie fallback, default light, and storage sync across tabs. Navigation uses crisp vector icons rather than raster sprites. Character geometry remains procedural WebGL, not a generated sculpt.

## Permanent student deletion
Run init-db after pulling. People > Delete account (or Archived students > Delete) opens a confirmation page. Permanent deletion removes that student's account and all dependent learning, assessment, XP and avatar records, and invalidates old sessions/codes. Other students and course content are preserved. Retired numeric IDs and opaque creation tokens prevent stale session and form replay; an anonymous teacher deletion event is retained. Database backups are not automatically erased. Use Archive for reversible access removal.

## Mobile navigation and shop update
Sticky header with back fallback, student tabs Home/Learn/Tasks/Chibi/Me, sticky mobile fitting room without automatic scroll jumps, scoped teacher access to student avatars and visual catalog previews. Character art remains procedural until rigged modular assets are provided.

## Flexible course structure
New courses start empty; add named categories for flashcards, tests or assignments. Existing lessons remain accessible and can be renamed/reordered. Category daily revision rules control inclusion in the level review pool. Run init-db after pulling. Existing uncategorized tests remain under all course assessments.

Tests may draw a random subset (0 = whole bank); teacher review can hold the grade until manually released, with feedback. Practice after passing is optional and remains within the configured attempt cap. These are MCQ tests with teacher score override, not new free-text test types.

To resolve a duplicate pending account safely, run `flask --app app remove-unused-duplicate jpnmaster`. It acts only when exactly one activated account and one unused pending account share the same display name and teacher. It asks for confirmation and preserves enrollments. Other cases require manual inspection. The shop also includes additional procedural cat ears, bunny ears, blossom crown, crescent staff and panda plush items.

## Directory and studio usability
People uses role tabs, search, status filtering and clickable avatar profiles. Owner can suspend/restore teacher access; published courses remain available and the owner can manage them. Student records are available on the profile. Course deletion is permanent only when no learning history exists; otherwise unpublish to preserve records. Shop filter is a select + owned toggle, items fit their actual geometry, animated thumbnails show actual motion, and tapping an item twice removes the temporary preview (saved equipment still changes via Equip/Remove). The chibi geometry has been adjusted but remains procedural, not final rigged art. All data is preserved by this update unless a user explicitly deletes a course.

Parent navigation is resolved on the server for nested pages. The shop uses one contextual purchase/equip/remove action in the preview panel rather than a button on each card; selecting an item twice removes it from the fitting room. Saved gear is changed only by the contextual action. Browser checks cover animated thumbnails, tap toggles, directory profiles and parent navigation. Latest tests must pass before claiming visual acceptance.

## Companions and inventory (development)
Run init-db after updating. Chibi root links to Inventory, Pets, Appearance and Shop. Pet food is consumable, feeding is atomic, and affection is saved per companion. Four companions, two foods and two pet accessories are included as procedural 3D placeholders. Prices and affection thresholds are provisional. Public profiles show badges and saved avatar/pet, not XP totals. Pending accounts have an explicit activation-code control. Production-quality rigged character and pet art still requires a separate asset pipeline.

## Multiple companions
Run init-db once after pulling. All previously owned pets migrate to the new display table without charges or affection loss. Students can own one of each species, with no separate active limit; each has independent affection, visibility and gear. A purchased gear item can be transferred between pets (one wearer at a time). Feeding explicitly targets a pet. Visible companions use a shared approach/turn/hop play cycle in profile and shop scenes. Existing artwork remains a placeholder; interaction animation is procedural. Resting pets remain owned and can be shown again.

Extended free appearance, additional companions, food, gear and effects are available after init-db. See docs/release-gate.md for the explicit production and visual acceptance blockers.
