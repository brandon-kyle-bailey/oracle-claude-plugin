---
name: define
description: Phase 2, Definition. Produce the PRD and design spec for gate G2.
---

In these instructions, `oracle` means `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/oracle.py"`.

Initiative: $ARGUMENTS

1. Copy the templates `prd.md` and `design-spec.md` with `oracle doc`.
2. Give the PRD to an `oracle:product-lead` agent.
3. Then give the design spec to an `oracle:designer` agent. If no interface changes, record it with `oracle na`.
4. Ask the person only the questions that the evidence cannot answer.

## Finish

1. Run the `oracle:run-panel` workflow with `{"gate": "G2", "dir": "<output of: oracle path <id>>", "models": <models from: oracle policy>}`. If workflows are not available, start one `oracle:approver` agent for each advisor that `oracle policy G2` prints.
2. Correct the documents, or record why you did not accept an objection. Do not hide a disagreement.
3. Write a decision brief of one page or less to a temporary file. Include the decision, the options, and the cost of an error. Also include the strongest objection and your recommendation.
4. Run `oracle submit <id> G2 --brief <file>`. It checks the documents and prints the next steps.
5. Use the `oracle:desk` skill to publish the desk page.
6. Show the brief to the person. Use the `oracle:notify` skill if the output names a Slack channel.
7. Stop. The person selects **Approve** on the desk page, or types `/oracle:approve <id> G2`.
8. When the person returns, use the `oracle:desk` skill to read the decision. If the person asks for changes, correct the documents and submit again.
