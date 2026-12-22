---
name: release
description: Phase 6, Release. Produce the PRR checklist, runbook, and release notes for gate G6.
---

In these instructions, `oracle` means `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/oracle.py"`.

Initiative: $ARGUMENTS

1. Copy the templates `prr-checklist.md`, `runbook.md`, and `release-notes.md`.
2. Give the documents to an `oracle:release-lead` agent.
3. Start a different `oracle:incident-lead` agent. Ask it to follow the runbook as a person who did not build the feature. Correct each unclear step.
4. List the assumptions of all proofs. Give each assumption a production monitor, or state that it has none.

## Finish

1. Run the `oracle:run-panel` workflow with `{"gate": "G6", "dir": "<output of: oracle path <id>>", "models": <models from: oracle policy>}`. If workflows are not available, start one `oracle:approver` agent for each advisor that `oracle policy G6` prints.
2. Correct the documents, or record why you did not accept an objection. Do not hide a disagreement.
3. Write a decision brief of one page or less to a temporary file. Include the decision, the options, and the cost of an error. Also include the strongest objection and your recommendation.
4. Run `oracle submit <id> G6 --brief <file>`. It checks the documents and prints the next steps.
5. Use the `oracle:desk` skill to publish the desk page.
6. Show the brief to the person. Use the `oracle:notify` skill if the output names a Slack channel.
7. Stop. The person selects **Approve** on the desk page, or types `/oracle:approve <id> G6`.
8. When the person returns, use the `oracle:desk` skill to read the decision. If the person asks for changes, correct the documents and submit again.

The person deploys. Do not deploy, even after approval.
