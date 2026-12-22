---
name: status
description: Show the state of all initiatives, gates, tickets, and decisions that wait for the person. Use for a status report.
---

In these instructions, `oracle` means `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/oracle.py"`.

Run `oracle status $ARGUMENTS`. Then report in this order:

1. Decisions that wait for the person, with the link to the desk page.
2. Work that stopped, and the cause.
3. Draft PRs that are ready for review.
4. The next action that you will do.

Use a maximum of 10 lines. Do not report activity that needs no decision.
