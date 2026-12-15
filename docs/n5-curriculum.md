# N5 curriculum import
Use the UTF-8 JSON curriculum supplied with the source scans:
`flask --app app import-n5 --file ~/Downloads/JustLearn_N5_curriculum.json`.
If more than one N5 course exists, specify `--course-id` from the command's list.
Existing enrollment/publication remains unchanged. Only empty compatible categories are reused. Other authored content is never replaced. Running again skips existing imported units. Existing XP and learning records remain intact.
Kanji units and vocabulary lessons unlock independently when every card in all previous units has been reviewed at least once (not necessarily marked memorized). The server enforces this for direct deck access, practice and review. Teachers can access all decks.
The import validates the 110-character cumulative syllabus, distinct kanji fronts, nonempty cards and all 36 units. Unknown-kanji compounds are excluded. The JSON audit preserves excluded entries for review; the app never exposes them as flashcards.

For the original test-only categories, add `--remove-test-lessons` to the import command. A consistent local SQLite backup is written before cleanup. The option deletes only top-level Lesson 1–25 categories in the selected N5 course, including their old flashcards and related practice records. Imported tracks, other categories, accounts, enrollment, XP, pets and assessment submissions remain. Assessments linked to removed categories are detached, not deleted. Re-running is safe.

Existing imports: run `flask --app app format-n5-vocab` once to convert the 25 N5 vocabulary lessons in place. A SQLite backup is created; IDs and progress are preserved. Re-running skips converted cards. Newly imported vocabulary uses Burmese front and Japanese back; only kanji-containing words retain a hiragana reading on a second storage line, rendered with native HTML ruby. Teacher editing uses plain text, not HTML. Kanji track is unchanged.
