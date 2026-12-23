# Engineering assurance handover · 23 December 2026

**Paused for owner review. No implementation is approved for merge.** The fork’s [integration branch](https://github.com/oliebridgeman-lang/agent-harness/tree/codex/assurance-integration) remains at `06f7ca8` and main at `69d9ceb`. These are separate snapshots. Start from the relevant remote topic, never from a locally combined checkout.

The goal is fewer paid model calls per independently verified engineering outcome. Count direct and delegated calls, retries, failed attempts and measured costs. Keep inspection, checks and policy decisions callable before the agent starts. Recheck the result deterministically. Jev and live comparisons remain deferred.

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
6. Update the [ticket queue](.scratch/issues/ASSURANCE.md) after evidence review. Its statuses and the [earlier branch guide](.scratch/issues/ASSURANCE-BRANCHES.md) reflect the 22 December baseline. This document supersedes that guide for the six new branches. The earlier 480 passes, four blocked and 24 unsupported belong to `9d78fee` only.

## Earlier published work

The [original handover](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/assurance-handover/.scratch/issues/ASSURANCE-HANDOVER.md) covers planning, integration and nine earlier topics. Under `codex/assurance-`, these are preflight (local checks), ledger (review history and reservations), windows (path identity), runner (receipts), compat (locks and environment), fixtures (offline PRs), native (audit and transport), release-tests (offline publisher) and scoring (offline corpus). The [planning branch](https://github.com/oliebridgeman-lang/agent-harness/tree/codex/engineering-assurance-2026-12-22) contains the reconciled roadmap and acceptance criteria.
