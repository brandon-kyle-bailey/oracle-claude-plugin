---
name: plan
description: Phase 4, Planning. Produce tickets, micro-specs, the test matrix, and locked formal specs for gate G4.
---

In these instructions, `oracle` means `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/oracle.py"`.

Initiative: $ARGUMENTS

1. Copy the templates `tickets.json` and `test-matrix.md`.
2. Give the tickets to an `oracle:planner` agent. Include the link and the branch name of each tracker ticket. In Linear, the branch name is the field `gitBranchName`.
3. Give the test matrix to an `oracle:qa-lead` agent.
4. For each property at F1 or higher, give the spec to an `oracle:spec-author` agent.
5. Run the `oracle:run-spec-check` workflow with `{"dir": "<output of: oracle path <id>>", "specs": ["specs/..."], "models": <models from: oracle policy>}`. If workflows are not available, start `oracle:spec-critic` with only the spec paths. Compare its statements with `properties.json`.
6. Run `oracle tickets <id>`. It validates the tickets and writes `micro-specs.md`.
7. In the decision brief, put each property beside the independent translation of its spec.

## Finish

1. Run the `oracle:run-panel` workflow with `{"gate": "G4", "dir": "<output of: oracle path <id>>", "models": <models from: oracle policy>}`. If workflows are not available, start one `oracle:approver` agent for each advisor that `oracle policy G4` prints.
2. Correct the documents, or record why you did not accept an objection. Do not hide a disagreement.
3. Write a decision brief of one page or less to a temporary file. Include the decision, the options, and the cost of an error. Also include the strongest objection and your recommendation.
4. Run `oracle submit <id> G4 --brief <file>`. It checks the documents and prints the next steps.
5. Use the `oracle:desk` skill to publish the desk page.
6. Show the brief to the person. Use the `oracle:notify` skill if the output names a Slack channel.
7. Stop. The person selects **Approve** on the desk page, or types `/oracle:approve <id> G4`.
8. When the person returns, use the `oracle:desk` skill to read the decision. If the person asks for changes, correct the documents and submit again.

## After approval

1. In repo mode, commit `.oracle` on a branch and ask the person to merge it. Tickets start from the default branch.
2. Create a ticket in the tracker only for work that has no ticket. Put the new link in `source`, and the branch name from the tracker in `branch`. This changes the plan file, so do it before you submit G4 if the person agrees.
3. Do not rewrite a ticket that a different person wrote, and do not change its status in this phase. You can propose a comment.
