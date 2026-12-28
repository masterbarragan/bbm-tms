---
description: Delete all data from the local database, keeping only the superadmin
disable-model-invocation: true
---

1. In `backend/`, run `uv run python -m tms clear < /dev/null` with the Bash tool. It deletes nothing and shows what would be deleted.
2. Show the user the database name and the counts. Say that this cannot be undone, and ask for a clear yes.
3. Only after that yes, run `uv run python -m tms clear --confirm <database name>`, with the name you showed.
4. Report the result. Everyone has to sign in again, and only the superadmin from `.env` is left. Mention `/seed-db` for sample data.
