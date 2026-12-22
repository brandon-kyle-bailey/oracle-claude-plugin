---
name: approve
description: Approve a gate. Only the person can run this command.
argument-hint: "<initiative> <gate> [note]"
disable-model-invocation: true
---

In these instructions, `oracle` means `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/oracle.py"`.

The approval hook examined and recorded this command before you received it: $ARGUMENTS

1. Confirm the result with `oracle status`. If the status is not `approved`, explain why. Do not try to record the approval yourself.
2. In repo mode, commit the `.oracle` directory if the current branch is not the default branch.
3. Tell the person the next phase in one sentence, and continue with it.
