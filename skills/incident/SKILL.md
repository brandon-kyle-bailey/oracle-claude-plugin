---
name: incident
description: Investigate a production problem and write the postmortem and root cause analysis. Use for an outage, a regression, or an urgent alert.
---

In these instructions, `oracle` means `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/oracle.py"`.

Problem: $ARGUMENTS

1. State the effect on users, the start time, and the current status.
2. Give the investigation to an `oracle:incident-lead` agent. If there are different hypotheses, use one agent for each.
3. Propose the safest mitigation first. Give the command, its effect, and how to reverse it. The person runs it.
4. After recovery, copy the template with `oracle doc <id> postmortem.md`.
5. Ask why the tests, proofs, reviews, and monitors did not find the defect. Give each gap an action.
6. If a proven property failed, find the false assumption. This is the most important result.
