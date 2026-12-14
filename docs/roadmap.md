# JustLearn requirements and delivery gates

## Confirmed scope
- Two roles: teacher (initial owner, can invite additional teachers), student (initially one test learner). Single-use student-specific activation codes expire after 24 hours; regeneration revokes old pending code. Username/password sign-in across devices; student password change only with teacher permission.
- N5 first, 25 lesson slots following Minna no Nihongo; future N4–N2. Teacher-authored universal flashcard sets for vocab/kanji/grammar/custom content, optional pictures on either side. Shuffle, tap flip, swipe right memorized/left not memorized, persistent status and filters. Daily cumulative revision of studied sets, automatic shuffle and re-shuffle, configurable card count per student per level. Teacher sees activity, time and repeat count.
- Tests and assignments: optional images; teacher controls open time, attempts, pass mark, mandatory retake. Randomized questions and answer options per attempt, stable during refresh, server grading and all scores persisted. Progression unlock rules. Home prioritizes tests/assignments, due revision and reminders. Separate notification inbox.
- Student streak records, leaderboard per level. Lifetime earned XP per level is independent of available spendable XP; spending must never reduce leaderboard score.
- Chibi customization shop: actual item thumbnails and free live try-on on own character before purchasing; prices reflect visual appeal/detail. Inventory, tools, accessories, purchasable greetings and show-off animations, time-limited rotatable 3D avatar (e.g. 7 days), other learners can rotate it when active.
- iOS-inspired responsive UI for Android/iOS; blue water-inspired COLORS only, no aquatic storyline, no decorative digital backgrounds, no glassmorphism. Tailored logo/icons/graphics. Approved 学 logo direction. Soft 3D visual treatment, transitions, reduced motion. Loading: simple round dot accelerating around logo at changing angles, front/back occlusion, fading water-flow blue trail.

## Gates
1. Authentication foundation: owner bootstrap, invites, role checks, approval, tests and local mobile acceptance.
2. Courses, lessons, enrollments, teacher authoring and generic image-backed flashcards.
3. Learning sessions, cumulative daily revision, per-level settings, activity history, notification inbox; browser push later with HTTPS and supported platform permission.
4. Tests, attempt lifecycle, grading, assignments and progression.
5. Streaks, XP ledger (idempotent awards), level leaderboard and wallet.
6. Visual shop, inventory and real rigged chibi assets; temporary 3D entitlement, social animations.
7. Production data migration, security, deployment, physical Android/iOS acceptance.

## Decisions still open
XP award/pricing schedule, streak qualifying activity, leaderboard privacy, cross-level wallet, renewal stacking, social cooldown, final deployment service. Proposed Phase 1 assumptions: owner-only teacher creation; other teachers manage their own students; password approval valid for 24 hours; owner may change own password; forgotten-password recovery deferred. English UI labels provisional. Local SQLite is not a final hosting decision. Do not copy textbook content without appropriate rights; teacher provides content.
