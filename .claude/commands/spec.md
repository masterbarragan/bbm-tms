---
description: Write the spec for a slice, one whole feature from database to UI, and stop at Gate 1 for approval
argument-hint: <slice id such as S02, or a new feature idea>
---

Slice or idea: $ARGUMENTS

1. Read `docs/slices.md`, the parts of the implementation guide it touches, and how the finished slices work. For a new idea, propose a new row with the next free number and what it needs. Keep a slice as one whole feature. Never cut it by layer.
2. Write `docs/specs/<id>-<short-name>.md`:
   - who it is for and what they can do afterwards
   - numbered acceptance criteria (`AC1`, `AC2`), each something you can observe, with concrete values. Cover every "Accept when" point in `docs/slices.md`.
   - data model changes, API requests and responses with error cases, and MCP tools
   - each screen, with its empty, loading and error states
   - what is out of scope
   - open questions, each with a suggested answer
3. Set the slice's status to `spec` in `docs/slices.md`.
4. Present the acceptance criteria word for word, what is out of scope, and the open questions as a numbered list.

**GATE 1: STOP.** Write no application code. Ask the user to answer the questions, ask for changes, or say "approve spec <id>".

When the user approves, record their answers in the spec, set the status to `ready`, and suggest `/build <id>`.
