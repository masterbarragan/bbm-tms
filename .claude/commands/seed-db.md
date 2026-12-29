---
description: Add sample users, projects, tokens and test cases to the local database
---

1. In `backend/`, run `uv run python -m tms seed`. It only works on a local database, adds what is missing and deletes nothing. If the database is not reachable or has no tables, do step 1 of `/run-app` first.
2. Report what was added and who can sign in, with their roles. The people and projects are listed at the top of `backend/tms/sample_data.py`. Their password is the value of `SUPERADMIN_PASSWORD` in `.env`. Do not print it.
