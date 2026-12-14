# JustLearn acceptance gate

The development branch is not a production release. The current engine uses procedural WebGL meshes. Do not describe it as the approved premium modular rigged art.

## Functional scope
Account activation and role checks, student profiles, course categories, revision policies, question-bank sampling, grade release, assignments, XP wallet, inventory, per-pet feeding, visibility, progression and accessories, public profiles and timed rotation. Existing SQLite data must survive init-db.

## Visual acceptance
- 320, 390 and 430 CSS pixel widths, iOS Safari and Android Chrome, light/dark persisted before first paint.
- No clipped items, overlapping controls, redundant navigation, scroll jumps or hard-to-reach purchase controls.
- Character, clothes, hair, face, pets and their motions must be approved against the reference concept. Static concept art is not an interactive asset.
- Replace procedural characters with modular rigged GLBs (separable base body, hair, clothes, gear, skin/eye materials and morphs); consistent skeleton and animations, pet rigs and mobile texture budgets. Test fit and animation on all body variants, and multi-pet scenes.
- Current fal account has no free 3D generation; no paid submission was made. Artist assets or budgeted generation plus rigging/asset cleanup are needed.
- Physical device performance and production deployment, backup/restore, security review and owner acceptance remain release gates.

## Test evidence
Use GitHub Actions for exact head commit; browser screenshots are evidence of rendering, not evidence of aesthetic approval. Do not merge based on passing tests alone.
