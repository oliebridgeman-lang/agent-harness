# Engineering assurance handover · 23 December 2026

## Current review status

**24 December · Paused for owner review.** [The authoritative roadmap](https://github.com/oliebridgeman-lang/agent-harness/blob/main/.scratch/issues/ASSURANCE.md) landed in main at `4df1703`. Only 23 ticket documents changed. No feature merge or branch deletion was approved. The owner reviews the branch inventory in chat. Start new work from current main with one branch per feature. Retire only the completed scope in the owner-approved merge after demonstrating improvement, passing required tests and independent review, and preserving evidence in harness documentation.

Luna independent checks, Sol review and coordinator review leave these features on hold. These results supersede the historical snapshots below.

- AH-6.5 `3388870` with guide `b87b96d` passed independent guard (6) and publication (26) tests. The implementer reported 14 receipt and 18 orchestration passes. Full discovery remains outstanding. Demonstrate that a protected host isolates credentials and trusted pins from the caller and enforces the protected queue before live use.
- AH-6.6 `61a87f3` with guide `cc47ee5` passed 14 focused Windows tests. Full discovery at `cc47ee5` **failed** with 522 run, 13 failures, 2 errors and 28 skips. Isolate Git submodule exit 66 in acceptance tests and reproduce the upstream review failures separately. Recheck both individual cases and the entire suite.
- AH-6.8 `52b34af` with guide `a2fb92e` passed 31 focused tests. Full Windows discovery **failed** with 526 run, 71 failures, 35 errors and 31 skips. Investigate Git and Bash fixture access in disposable environments. Host disclosure approval and durable v2 ledger storage remain required.

The roadmap validator passed for 53 skills and the maintenance index. A separate discovery attempt on the ticket branch showed failures and lost its final counts. No feature receives credit from that attempt. Linux and macOS remain unverified. Keep fake transports, separate reports per revision and host, and no paid trials.

## Reproduce in a fresh checkout

Use the [current ticket branch](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/engineering-assurance-2026-12-22/.scratch/issues/ASSURANCE.md) to check dependencies and outstanding work. Each branch has its own `REVIEW-SETUP.md`. Keep that guide open when checking out an earlier revision. The guide itself was added after the implementation snapshots below.

| Topic | Implementation snapshot | Setup and remaining checks |
|---|---|---|
| [AH-6.5](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/engineering-assurance-2026-12-22/.scratch/issues/tickets/6/6.5.md) | [`509d355`](https://github.com/oliebridgeman-lang/agent-harness/commit/509d355) | [codex/assurance-6-5](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/assurance-6-5/REVIEW-SETUP.md) |
| [AH-6.6](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/engineering-assurance-2026-12-22/.scratch/issues/tickets/6/6.6.md) | [`e1d2e38`](https://github.com/oliebridgeman-lang/agent-harness/commit/e1d2e38) | [codex/assurance-6-6](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/assurance-6-6/REVIEW-SETUP.md) |
| [AH-6.8](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/engineering-assurance-2026-12-22/.scratch/issues/tickets/6/6.8.md) | [`c195d80`](https://github.com/oliebridgeman-lang/agent-harness/commit/c195d80) | [codex/assurance-6-8](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/assurance-6-8/REVIEW-SETUP.md) |
| [AH-6.2](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/engineering-assurance-2026-12-22/.scratch/issues/tickets/6/6.2.md) · [AH-6.3](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/engineering-assurance-2026-12-22/.scratch/issues/tickets/6/6.3.md) | [`df03ef5`](https://github.com/oliebridgeman-lang/agent-harness/commit/df03ef5) | [codex/assurance-recovery](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/assurance-recovery/REVIEW-SETUP.md) |
| [AH-6.9](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/engineering-assurance-2026-12-22/.scratch/issues/tickets/6/6.9.md) | [`9fbb8a4`](https://github.com/oliebridgeman-lang/agent-harness/commit/9fbb8a4) | [codex/assurance-ac6](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/assurance-ac6/REVIEW-SETUP.md) |
| [AH-6.4](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/engineering-assurance-2026-12-22/.scratch/issues/tickets/6/6.4.md) · [AH-6.7](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/engineering-assurance-2026-12-22/.scratch/issues/tickets/6/6.7.md) | [`a57f963`](https://github.com/oliebridgeman-lang/agent-harness/commit/a57f963) | [codex/assurance-6-7](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/assurance-6-7/REVIEW-SETUP.md) |

Clone with full history. All reference commits are ancestors of the appropriate topic. The earlier workstation’s worktrees, temporary fixtures, trusted policy inputs, acceptance declarations, operation journals and local receipts do not travel with Git. Recreate test inputs from the committed fixtures. Never copy production credentials or treat a previous machine’s acceptance state as current.

Record the exact commit, tools, test IDs, exit codes, failed attempts and skips outside the checkout. Save separate reports for different hosts and capabilities. If a test needs a Git shell that the sandbox blocks, record that failure and use an approved native test environment. Keep real merges, live providers, paid benchmarks and machine setting changes off. Create a separate follow-up branch from the topic for fixes after review.

## New review branches

Links show each topic’s changes. The merge guard builds on reviewed recovery code at `7f7f432`. Its comparison excludes that dependency. All other topics start at `06f7ca8`. The numbers below describe focused tests on the corresponding implementation before the branch notes were added. No final full-suite pass is claimed.

| Branch | Commit | Scope and remaining work |
|---|---|---|
| [codex/assurance-ac6](https://github.com/oliebridgeman-lang/agent-harness/compare/06f7ca8...9fbb8a4) | `9fbb8a4` | AH-6.9. Native expected failures now block. Delegated usage and retries count toward cost per accepted task. The explicit legacy migration treats unavailable costs as unknown. 22 focused tests and independent review passed. |
| [codex/assurance-recovery](https://github.com/oliebridgeman-lang/agent-harness/compare/06f7ca8...df03ef5) | `df03ef5` | AH-6.2/3. Preserve authentic claims across missing evidence, changed verdicts and changes to trusted reviewers. Final focused probes passed. Repeat the complete recovery suite. |
| [codex/assurance-6-5](https://github.com/oliebridgeman-lang/agent-harness/compare/7f7f432...509d355) | `509d355` | **Incomplete.** Merge guard, evidence and authority checks, request journal, partial fake forge tests. Sandbox Git failed with 128. Native rerun showed a failure before interruption. Diagnose this first. Finish negative mutations, receipt and journal coverage, integration with the ledger and documentation. Verify protected queue semantics and keep unsafe stack cases on hold. |
| [codex/assurance-6-6](https://github.com/oliebridgeman-lang/agent-harness/compare/06f7ca8...e1d2e38) | `e1d2e38` | Regression proof with pinned assertions and feature mutations. Original focused run had ten passes and one skipped integration case. Restricted full discovery had 71 failures and 35 errors. Investigate rather than assume they are all environmental. The revised policy pins `06f7ca8` with identical orchestration source. Rerun on this branch before relying on it. |
| [codex/assurance-6-7](https://github.com/oliebridgeman-lang/agent-harness/compare/06f7ca8...a57f963) | `a57f963` | AH-6.4/7. Host setup and separate evidence guidance. Four blocked Windows checks remain. Some native controls passed on retry only, including a Git submodule exit 66. Preserve both attempts. No OS settings changed. |
| [codex/assurance-6-8](https://github.com/oliebridgeman-lang/agent-harness/compare/06f7ca8...c195d80) | `c195d80` | Bounded review after deterministic preflight, exact evidence permissions, call accounting, durable checkpoint interface. Fixes cover stale replies, missing case IDs and empty-diff repairs. 28 focused tests passed before transfer. Repeat here and obtain independent re-review. |

AH-6.1 required no new branch. Ten focused tests and 17 independent CLI cases passed on `06f7ca8`. The audited path observed no model calls. The host still supplies trusted pins, current inputs and isolation.

## Restart with the owner’s constraints

1. Check out one branch at a time in a clean worktree. Keep the topics separate for the owner. Do not merge, enable Actions, contact a live provider or publish a release. Ask before changing machine settings. No live automatic merge test.
2. Use Luna extra high agents for investigation, implementation and validation with separate Luna extra high reviewers. Wait for completion signals. Use Sol medium for final review, then coordinator sign-off per ticket. This round stopped before final Sol review.
3. Start with AH-6.5 in a disposable offline environment. Run `python -m unittest discover -s scripts/tests -p "test_pr*.py" -v`. Require no write on dry run, missing permission, stale head/base, unverifiable checks or unresolved prior request. Only a permitted simulated request may submit once.
4. Independently review AH-6.6 and the AH-6.8 corrections. Run `python -m unittest scripts.tests.test_regression_proof` or `python -m unittest scripts.tests.test_escalation scripts.tests.test_preflight scripts.tests.test_preflight_trust` on the relevant topic. Require zero extra calls for deterministic outcomes, and at most one for a policy-authorised unresolved question. Use simulated transports only.
5. Run `python scripts/check.py`, `python -m unittest discover -s scripts/tests -v` and the [native runner](docs/portability.md) on the exact revision under review. Keep reports separate. The four blocked Windows controls need case-sensitive storage or symlink permissions. Linux and macOS remain unverified. Do not treat a skipped check as a pass.
6. Record results against the [matching ticket](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/engineering-assurance-2026-12-22/.scratch/issues/ASSURANCE.md) after review. Keep the six topics separate. The earlier 480 passes, four blocked and 24 unsupported belong to `9d78fee` only.

## Agent checkpoints

Each worker and reviewer keeps a separate note outside the checkout. Save it at these milestones and send its location to the coordinator. Keep raw logs, credentials and private paths local.

| Save when | Record |
|---|---|
| Starting or resuming | Ticket, role, branch, base and current commit, prior changes and first unresolved criterion. |
| After a coherent edit | What changed, which files remain uncommitted and where the recoverable patch or copy lives. Include untracked files. |
| Before a long run | Exact command, working directory, environment, start time, report location and how to recognise an interrupted run. |
| After a result, blocker or finding | Exit, counts, first failure, skips, evidence location and next safe action. Preserve earlier failures on retry. |
| Before handoff or a credit limit | Last confirmed commit, outstanding edits, missing approvals and the first safe command to resume. Mark unfinished checks unverified. |

The coordinator saves a sanitised status summary at handoff. After each authorised push, verify and record the remote commit. A local note alone cannot be recovered from another computer. On restart, compare the recorded and actual branch heads. Reconcile uncertain actions before retrying. Keep branches separate. Checkpoints do not confer approval.

### Copyable checkpoint

```text
UTC time / ticket / agent role
Branch / base SHA / candidate SHA / last verified remote SHA
Changed and untracked paths / local recovery location
Command / environment / result / evidence location
Remaining criteria / blocker / approval needed
First safe resume action
```

## Earlier published work

The [original handover](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/assurance-handover/.scratch/issues/ASSURANCE-HANDOVER.md) covers planning, integration and nine earlier topics. Under `codex/assurance-`, these are preflight (local checks), ledger (review history and reservations), windows (path identity), runner (receipts), compat (locks and environment), fixtures (offline PRs), native (audit and transport), release-tests (offline publisher) and scoring (offline corpus). The [planning branch](https://github.com/oliebridgeman-lang/agent-harness/tree/codex/engineering-assurance-2026-12-22) contains the reconciled roadmap and acceptance criteria.
