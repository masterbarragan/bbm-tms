---
description: Start the database, API and UI so the user can try the app
---

1. If there is no `.env`, follow "First time in a checkout" in `CLAUDE.md`. Otherwise run `docker compose up -d --wait`, then `uv run alembic upgrade head` in `backend/`.
2. Check whether the API (http://localhost:8000/health) and the UI (http://localhost:5173) already answer. The user may be running them in their own terminal, so leave a running server alone.
3. Start what is missing with `preview_start`, using `api` and `web` from `.claude/launch.json`. Without that tool, run the commands from `CLAUDE.md` in the background.
4. Check that both answer and that their logs show no errors.
5. Report:
   - App: http://localhost:5173
   - API docs: http://localhost:8000/api/v1/docs
   - Sign in with the values of `SUPERADMIN_EMAIL` and `SUPERADMIN_PASSWORD` in `.env`. Do not print the password.
   - the test cases of the slice in `uat`, if there is one
