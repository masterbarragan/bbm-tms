---
description: Show every slice, where it stands, and what is waiting on the user
---

Read `docs/slices.md`, `docs/specs/` and the latest runs in `docs/uat/runs/`. Change nothing. Show:

| Slice | Title | Status | Needs | Latest UAT | Waiting on | Next command |

| Status | Waiting on | Next |
|---|---|---|
| `todo` | the user, if everything it needs is `done` | `/spec <id>` |
| `spec` | the user (Gate 1) | "approve spec <id>", or feedback |
| `ready` | Claude | `/build <id>` |
| `building`, `review` | Claude; may have been interrupted | `/build <id>` |
| `uat` | the user (Gate 2), once a run is recorded | `/approve <id>` or `/revise <id> <feedback>` |
| `done` | nobody | |

Below the table, say which slice you would do next, whether there are uncommitted changes, and whether the API (port 8000) and the UI (port 5173) are running.
