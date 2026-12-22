---
name: init
description: Register the current code repository. Use once for each repository.
---

In these instructions, `oracle` means `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/oracle.py"`.

The process files go in `~/Documents/oracle`. The code repository is not changed.

1. Run `oracle rules`. It installs STE100 as a global rule in `~/.claude/rules/ste100.md`. If a different version is there, do not replace it without the approval of the person.
2. Run `oracle init` in the code repository. It prints the directory of the process files.
3. If `~/.claude/settings.json` does not have `~/Documents/oracle` and `~/.oracle` in `permissions.additionalDirectories`, ask the person to add them.
4. Examine the code repository: manifests, CI files, task runners, `CLAUDE.md`, and contributor documents. Find the real commands to format, lint, type-check, build, and test.
5. Complete the scripts `check`, `test`, and `prove` in the printed directory. Each script runs in the root of a clean checkout. Prefer the commands that CI uses.
6. Run `oracle run check` and `oracle run test`. If one fails, tell the person before you continue.
7. Run `oracle submit --setup`, then use the `oracle:desk` skill. The person approves the scripts and the gate policy.
8. Do not add or change files in the `.claude` directory of the code repository.

If the person wants the team to use the gates, use `oracle init --in-repo`. It puts the files in `.oracle/`. Then offer `${CLAUDE_PLUGIN_ROOT}/templates/ci/github.yml` for CI.
