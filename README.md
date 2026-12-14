# JustLearn 学

Phase 1 — local authentication foundation. **Not production-ready.** No real student records should be entered until security and deployment acceptance are complete.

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

See docs/roadmap.md for the remaining system. No real course content or 3D avatar assets yet. The SVG/CSS brand implementation is a web approximation of the approved 学 direction, not the exact generated branding image.
