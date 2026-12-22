---
name: deliver
description: Phase 5, Implementation. Delegate approved tickets to agents that use worktrees, TDD, proofs, and adversarial review, then open draft PRs.
---

In these instructions, `oracle` means `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/oracle.py"`.

Initiative: $ARGUMENTS

You delegate. You do not write the code.

1. Run `oracle next <id>`. It gives the tickets that can start and applies the limit on active work.
2. Run `oracle worktree <id> <ticket>` for each ready ticket. Keep the path that it prints.
   If it reports that the branch already has commits, show the commits to the person and ask. Use `--use-existing` only if the person agrees.
   If the ticket has a `source`, examine the status of that tracker ticket. If it is before In Progress, move it to In Progress. Do not move a ticket back. If the move fails, tell the person and continue.
3. Read `max_repair_attempts` and `review_lenses` from `oracle policy`. Read the ticket level in `tickets.json`.
4. Run the `oracle:run-delivery` workflow with this input:
   `{"initiative": "<id>", "dir": "<output of: oracle path <id>>", "maxRepairs": 2, "models": <models from: oracle policy>, "remote": false, "tickets": [{"id": "T-001", "worktree": "<path>", "assurance": "F0", "tdd": true, "lenses": ["correctness", "security"]}]}`
   Add the lens `specification` for F1, F2, and F3. Set `remote` to true if this session does not run on the PC of the person. The agents then push each step, because a cloud sandbox can stop.
   Copy `models` from `oracle policy` without a change.
5. If workflows are not available, give each agent its `model` from `oracle policy`. Use the `escalation` model for the engineer and the test author at F1 or higher, and for each repair. Use the agents in this order for each ticket: `test-author`, `proof-engineer` (F2 and F3), `engineer`, then one `reviewer` for each lens. Then run `oracle verify` and `oracle pr` in the worktree.
   If the `oracle` agents are not available, give the file `${CLAUDE_PLUGIN_ROOT}/agents/<role>.md` to a general agent as its instructions.
   Examine the output of `oracle pr`. If the PR has no assignee, assign it to the person. Do the same if you create the PR with a GitHub tool. Do not guess the GitHub login. If you do not know it, ask.
6. Report each draft PR with its goal, its assurance level, its largest risk, and what the person must examine.
7. Use the `oracle:notify` skill for the draft PRs and for each ticket that stopped.
   If a ticket stopped, give the cause and two options. Do not weaken a check to continue.
8. Stop. The person reviews and merges. Then run this skill again for the next tickets.
   For T1, the work is complete after the merge.
9. When all tickets are merged, tell the person. Continue with `oracle:release` for T2 and T3.
