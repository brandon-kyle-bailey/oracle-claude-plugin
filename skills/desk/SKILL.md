---
name: desk
description: Publish the desk page, or read a decision from it. The desk is the private artifact where the person approves gates.
---

In these instructions, `oracle` means `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/oracle.py"`.

The desk page is one private artifact for all repositories. The engine renders it to `~/Documents/oracle/desk.html`.

## Publish

1. Run `oracle desk`. It prints the file, the URL, and the capabilities.
2. Publish that file with the Artifact tool, or with `publish_files` as `index.html`. Give the file path. Do not read the file or write its content yourself.
   - If the output has a URL, publish to the same artifact. If the tool reports a conflict, a different machine published a newer page. Use the restore steps in the `oracle:remote` skill, then start again.
   - If there is no URL, make a new private artifact with the title `Oracle desk`. Declare the printed capabilities exactly. Then run `oracle desk --url <url> --slug <slug>`. Use the values that the tool returned.
3. Run the command in `after_publish` exactly as `oracle desk` printed it. It contains the ID of the page that you published. If it reports that files changed, publish again.
4. Give the person the link. Do not share the page with other persons, because it contains all process files.

## Read a decision

1. Read the collection `decisions` in the database of the desk page. Use the action `read_db` of the Artifact tool, or `db_list` with the slug of the desk page. Do not save the answer to a file.
2. A hook examines the answer and records each valid decision. Read its message.
3. If the hook gives no message, ask the person to type `/oracle:approve <id> <gate>`. Do not record the decision yourself.
4. Run `oracle status` and continue.
