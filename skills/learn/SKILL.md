---
name: learn
description: Phase 7, Post-delivery. Produce the post-delivery review for gate G7 and turn repeated corrections into rules, tests, or hooks.
---

In these instructions, `oracle` means `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/oracle.py"`.

Initiative: $ARGUMENTS

1. Copy the template `pdr.md`. Give it to an `oracle:product-lead` agent. Compare the result with the success measure in the PRD.
2. If there was an incident, use `oracle:incident`.
3. Read the review comments of the person and the failed evidence for this initiative.
4. Find each correction that occurred two or more times. Propose ONE control for each, and prefer the first possible item:
   - a type, a test, or a property
   - a linter rule or a hook
   - an instruction in an agent or a rule file
5. Identify rules that had no effect, and propose to remove them.
6. Show the proposed changes to the person. Do not apply them without approval.

## Finish

1. Run the `oracle:run-panel` workflow with `{"gate": "G7", "dir": "<output of: oracle path <id>>", "models": <models from: oracle policy>}`. If workflows are not available, start one `oracle:approver` agent for each advisor that `oracle policy G7` prints.
2. Correct the documents, or record why you did not accept an objection. Do not hide a disagreement.
3. Write a decision brief of one page or less to a temporary file. Include the decision, the options, and the cost of an error. Also include the strongest objection and your recommendation.
4. Run `oracle submit <id> G7 --brief <file>`. It checks the documents and prints the next steps.
5. Use the `oracle:desk` skill to publish the desk page.
6. Show the brief to the person. Use the `oracle:notify` skill if the output names a Slack channel.
7. Stop. The person selects **Approve** on the desk page, or types `/oracle:approve <id> G7`.
8. When the person returns, use the `oracle:desk` skill to read the decision. If the person asks for changes, correct the documents and submit again.
