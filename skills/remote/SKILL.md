---
name: remote
description: Start or continue oracle work from Slack, a phone, or a cloud session, when the PC of the person is not available.
---

In these instructions, `oracle` means `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/oracle.py"`.

Request: $ARGUMENTS

## Restore the process files

1. Run `oracle doctor` in the code repository. If the process files are here and the desk page is not newer, go to the next section.
2. Find the artifact with the title `Oracle desk`, or the older title `SDLC desk`, in the list of artifacts of the person. If there is none, or more than one, ask for the link.
3. Read that artifact and save its full page source to a file. The tool `read_file` with `paths` saves it. If the tool returns the source in parts or saves it, use the saved file. Do not retype the content.
4. Run `oracle pull <file>`. It checks each file, and it stops if two machines changed the same file.
5. If this is a new machine, run `oracle desk --url <url> --slug <slug>`.
6. Read the decisions with the `oracle:desk` skill.

## Continue

1. Run `oracle doctor` again. Report each `FAIL` that affects this request.
   - If `check` or `test` fails because a tool is missing, do not write code here. Continue with documents, status, and reviews.
   - If a verifier is missing, do not deliver F1, F2, or F3 tickets here.
2. Run `oracle status` and continue from the first gate or ticket that is not complete. For new work, use `oracle:start`.
3. In Slack, use a direct message with Claude. A shared channel uses a different account, and it cannot open the private desk page.
4. Before you stop, push each ticket branch and publish the desk page. A cloud sandbox does not keep local files.
