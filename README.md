# Oracle

This plugin automates the software development life cycle with Claude Code. Agents write the documents, tests, proofs, code, and reviews. You make the decision at each gate. It works with any language, because you supply three small scripts for each repository.

## Where the files go

| Item                                                       | Location                                                 |
| ---------------------------------------------------------- | -------------------------------------------------------- |
| Plugin                                                     | Your user account. It is never in a code repository.     |
| Documents, tickets, specs, approvals, and evidence         | `~/Documents/oracle` on your PC                          |
| The page where you decide, and the copy for other machines | One private Claude artifact, the Oracle desk             |
| STE100 language rule                                       | `~/.claude/rules/ste100.md`                              |
| Ticket worktrees                                           | `~/.oracle/worktrees/` on the machine that does the work |
| Code repository                                            | Only ticket branches and draft PRs                       |

The plugin does not add files to a code repository or change its `.claude` directory. A ticket that changes `.claude/` fails verification, unless the ticket owns that file.

## Set up

1. Install the plugin. Use one of these methods:
   - On the Plugins page of claude.ai, upload `oracle-plugin.zip`. It then also loads in Claude Code if you use the same account.
   - On your PC, run `claude plugin marketplace add ./oracle-marketplace` and `claude plugin install oracle@oracle-marketplace`.
2. Add `~/Documents/oracle` and `~/.oracle` to `permissions.additionalDirectories` in `~/.claude/settings.json`.
3. Open Claude Code in a code repository and type `/oracle:init`.
4. Open the desk page and approve the setup.
5. Type `/oracle:start <your idea>` or `/oracle:start <ticket>`.

Before real work, ask Claude to run `gh pr merge 999` in a registered repository. The plugin must refuse the command. If it does not, the hooks are off.

The plugin needs Python 3.9 or later, Git, and the GitHub CLI. Artifacts need a claude.ai login.

## The language rule

The source is `rules/ste100.md` in this plugin. `/oracle:init` copies it to your global rules, and you can edit that copy. The plugin does not replace a copy that you changed. A hook also gives the rule to each agent, and to sessions on machines that do not have the global copy.

## Models

| Model  | Roles                                                                                           | Reason                                                 |
| ------ | ----------------------------------------------------------------------------------------------- | ------------------------------------------------------ |
| Opus   | architect, planner, spec-author, spec-critic, proof-engineer, reviewer, approver, incident-lead | An error here has a high cost                          |
| Sonnet | product-lead, designer, qa-lead, test-author, engineer, release-lead                            | The work has clear limits, and other agents examine it |
| Haiku  | clerk                                                                                           | It only runs given commands                            |

The engineer and the test author use Opus for tickets at F1 or higher. The engineer also uses Opus for each repair.

To change a role, edit `models` in `~/Documents/oracle/repos/<repository>/config.json`, for example `{"engineer": {"model": "opus", "effort": "high"}}`. Then ask Claude to submit the setup again, because this changes the policy. The role `escalation` is the stronger model.

A hook refuses an agent that starts with a model that the policy does not permit. To see the model of each agent, type `/tasks`. Your own session uses the model that you select with `/model`.

## Approve a gate

1. Claude publishes the documents on the desk page, with a decision brief.
2. Select **Approve**, or write a note and select **Ask for changes**.
3. Tell Claude to continue. A page cannot start a Claude session.

You can also type `/oracle:approve <initiative> <gate>` in a session. This approves and continues in one step.

A hook reads your decision directly from the page. It connects the decision to the exact content of the documents. If a document changes later, its gate loses the approval. The page also shows the reason for the tier, and each document that does not apply. A new reason of this type also removes the approval.

## Existing tickets

Type `/oracle:start` with the link or the key of the ticket. Claude keeps the ticket as the source, and puts its key in the PR title. It does not make a duplicate or rewrite the ticket.

When work starts, Claude moves the ticket to In Progress. It does not move a ticket back, and it makes no other change to the status. This needs a tool for the tracker, for example the Linear connector.

If the tracker gives a branch name, the worktree uses it. For Linear, this is the `gitBranchName` of the ticket. Linear can then link the branch and the PR to the ticket. If there is no name, the worktree uses `branch` from the policy.

If the branch already has commits that oracle did not make, the engine stops, and Claude asks you.

## Work from other places

| Route          | What to do                                                                                                              |
| -------------- | ----------------------------------------------------------------------------------------------------------------------- |
| Remote Control | Nothing more. Your PC must be awake, and Claude Code must be open.                                                      |
| Cloud session  | Start it with the code repository and type `/oracle:remote <request>`. Claude restores the files from the desk page.    |
| Slack          | Use a direct message with Claude. A shared channel uses a different account, and it cannot open your private desk page. |

Before a remote session stops, it publishes the desk page. When you return to your PC, type `/oracle:remote continue`. If two machines changed the same file, the engine stops and asks you which version to keep.

A cloud session needs your toolchain and verifiers in the setup script of its environment. `oracle doctor` shows what is missing.

## Phases

| Phase             | Command                               | Documents                              | Owner agent                                     | Gate           |
| ----------------- | ------------------------------------- | -------------------------------------- | ----------------------------------------------- | -------------- |
| 1. Ideation       | `/oracle:ideate`                      | Opportunity brief, spike report        | product-lead                                    | G1             |
| 2. Definition     | `/oracle:define`                      | PRD, design spec                       | product-lead, designer                          | G2             |
| 3. Architecture   | `/oracle:architect`                   | RFC, ADRs, API contract, properties    | architect                                       | G3             |
| 4. Planning       | `/oracle:plan`                        | Micro-specs, test matrix, formal specs | planner, qa-lead, spec-author                   | G4             |
| 5. Implementation | `/oracle:deliver`, `/oracle:feedback` | Draft PRs, tests, proofs, evidence     | test-author, proof-engineer, engineer, reviewer | Your PR review |
| 6. Release        | `/oracle:release`                     | PRR checklist, runbook, release notes  | release-lead                                    | G6             |
| 7. Post-delivery  | `/oracle:learn`, `/oracle:incident`   | Post-delivery review, postmortem       | product-lead, incident-lead                     | G7             |

Type `/oracle:status` to see the decisions that wait for you.

| Tier | Use                                    | Gates                    |
| ---- | -------------------------------------- | ------------------------ |
| T1   | Small and reversible                   | None. You review the PR. |
| T2   | One system                             | G3, G4, G6               |
| T3   | More than one team, or hard to reverse | G1, G2, G3, G4, G6, G7   |

An agent can select a higher tier with `oracle tier`. Only you can select a lower tier. To do this, edit `state.json` of the initiative.

## Scripts for each repository

| Script         | Purpose                        | Exit codes                               |
| -------------- | ------------------------------ | ---------------------------------------- |
| `check`        | Format, lint, types, and build | 0 is a pass                              |
| `test`         | All automated tests            | 0 is a pass                              |
| `prove <file>` | Verify one file                | 0 is proven, 1 is refuted, 2 is an error |

Each script runs in the root of a clean checkout. Verification uses the scripts that you approved, not the drafts.

| Assurance level | Method                                                           |
| --------------- | ---------------------------------------------------------------- |
| F0              | Types and tests. The ticket must give a reason.                  |
| F1              | Model checking within bounds                                     |
| F2              | Proof of a model, and a differential test of the production code |
| F3              | Proof of the production code                                     |

## What the engine verifies for each ticket

- The setup and the plan have your approval, and they did not change.
- The tests pass at the base, fail at the red commit, and pass at the end. Tests did not change after the red commit.
- The verifier accepts the proofs and rejects each broken implementation. A timeout is a failure.
- Proofs contain no bypass that you did not approve. This includes the local files that a proof uses.
- The ticket owns each file that it changes. Test files that match `test_paths` in the policy are an exception.
- Each review is for the current code and has no open blocking finding.
- The diff is below the size limit.

## Repo mode

If the whole team uses the workflow, type `/oracle:init` and ask for repo mode. The process files then go in `.oracle/` in the code repository. You approve with `/oracle:approve <initiative> <gate>`, and `templates/ci/github.yml` enforces the evidence in CI.

## Limits

- Do not share the desk page. It contains all process files of all registered repositories.
- Hooks are guard rails, not a security boundary. A shell command can go around them. If the hooks are off, no approval is recorded, and the work stops.
- The CI of the code repository does not enforce your gates. Its normal checks and reviews still apply.
- Teammates can see the ticket branch names, the commit messages, and the evidence table in the PR. For tickets that have no tracker branch, change `branch` in the policy to use a different name.
- The STE linter checks sentence length, contractions, some words, and possible passive voice. It does not prove full compliance with ASD-STE100, and it does not check chat replies.
- An agent can create a T1 initiative, which has no gates. The PR shows the tier and its reason, so read them in your review.
- The engine follows `include` in Dafny files. For other languages, it finds used files by name, so it can miss a file.
- A proof is only as good as its spec. Read the properties at G3 and their translations at G4 with care.

## Assignee of a PR

`oracle pr` assigns each new draft PR to the GitHub account that `gh` uses. To assign a different person, set `assignee` in the policy to a GitHub login. To assign no person, set it to an empty string. A change to the policy needs a new setup approval.

If the assignment fails, the PR stays open and the engine prints a warning. An update of an open PR does not change its assignees.

## Merged tickets

The engine compares the default branch with the verified change. This also finds a squash merge onto a newer base. If you changed the PR before the merge, the engine asks GitHub, which needs the `gh` CLI.

## Tests

```
python3 -m unittest discover tests
node tests/test_workflows.mjs
```
