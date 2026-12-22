---
name: reopen
description: Reopen an approved gate. Only the person can run this command.
argument-hint: "<initiative> <gate> [note]"
disable-model-invocation: true
---

In these instructions, `oracle` means `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/oracle.py"`.

The approval hook recorded this command: $ARGUMENTS

1. Run `oracle status`.
2. List the later gates and the open tickets that this change affects.
3. Ask what must change, if the note does not say it.
