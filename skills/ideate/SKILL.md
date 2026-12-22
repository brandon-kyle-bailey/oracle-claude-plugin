---
name: ideate
description: Phase 1, Ideation. Produce the opportunity brief and spike report for gate G1.
---

In these instructions, `oracle` means `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/oracle.py"`.

Initiative: $ARGUMENTS

1. Copy the templates: `oracle doc <id> opportunity-brief.md` and `oracle doc <id> spike-report.md`.
2. Give the brief to an `oracle:product-lead` agent.
3. If one technical question decides whether the work is possible, give it to an `oracle:architect` agent as a spike. Set a limit for the effort. Discard the spike code.
4. If no spike is necessary, run `oracle na <id> spike-report.md --reason "..."`.

## Finish

1. Run the `oracle:run-panel` workflow with `{"gate": "G1", "dir": "<output of: oracle path <id>>", "models": <models from: oracle policy>}`. If workflows are not available, start one `oracle:approver` agent for each advisor that `oracle policy G1` prints.
2. Correct the documents, or record why you did not accept an objection. Do not hide a disagreement.
3. Write a decision brief of one page or less to a temporary file. Include the decision, the options, and the cost of an error. Also include the strongest objection and your recommendation.
4. Run `oracle submit <id> G1 --brief <file>`. It checks the documents and prints the next steps.
5. Use the `oracle:desk` skill to publish the desk page.
6. Show the brief to the person. Use the `oracle:notify` skill if the output names a Slack channel.
7. Stop. The person selects **Approve** on the desk page, or types `/oracle:approve <id> G1`.
8. When the person returns, use the `oracle:desk` skill to read the decision. If the person asks for changes, correct the documents and submit again.
