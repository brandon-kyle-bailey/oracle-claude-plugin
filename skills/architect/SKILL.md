---
name: architect
description: Phase 3, Architecture. Produce the RFC, ADRs, API contracts, and critical properties for gate G3.
---

In these instructions, `oracle` means `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/oracle.py"`.

Initiative: $ARGUMENTS

1. Copy the templates: `rfc.md`, `adr.md` (use `--to adr/0001-<name>.md`), `api-contract.md`, and `properties.json`.
2. Give the work to an `oracle:architect` agent. For T2, the RFC must be two pages or less.
3. Use the native format for an API contract if one exists, for example OpenAPI or Protocol Buffers.
4. Use `oracle na <id> 'adr/*.md' --reason "..."` or `oracle na <id> 'api-contract.*' --reason "..."` if a document does not apply.
5. Show the person the list of properties in STE. This list decides what the proofs will mean.

## Finish

1. Run the `oracle:run-panel` workflow with `{"gate": "G3", "dir": "<output of: oracle path <id>>", "models": <models from: oracle policy>}`. If workflows are not available, start one `oracle:approver` agent for each advisor that `oracle policy G3` prints.
2. Correct the documents, or record why you did not accept an objection. Do not hide a disagreement.
3. Write a decision brief of one page or less to a temporary file. Include the decision, the options, and the cost of an error. Also include the strongest objection and your recommendation.
4. Run `oracle submit <id> G3 --brief <file>`. It checks the documents and prints the next steps.
5. Use the `oracle:desk` skill to publish the desk page.
6. Show the brief to the person. Use the `oracle:notify` skill if the output names a Slack channel.
7. Stop. The person selects **Approve** on the desk page, or types `/oracle:approve <id> G3`.
8. When the person returns, use the `oracle:desk` skill to read the decision. If the person asks for changes, correct the documents and submit again.
