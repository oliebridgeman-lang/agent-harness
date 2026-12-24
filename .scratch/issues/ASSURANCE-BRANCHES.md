# Engineering assurance branches

These are historical review snapshots. The [current roadmap](ASSURANCE.md) governs future work, with one clean feature branch from current main, independent subtask evidence and owner approval. No snapshot is approved for landing.

## Separate review branches · 24 December 2026

The [review handover](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/assurance-review-2026-12-23/REVIEW-HANDOVER.md) records these branches for review. The merge guard already contains the recovery changes at `7f7f432`. The other branches start at `06f7ca8`. Keep them separate for owner review. No ticket has final sign-off.

| Implementation | Tickets | Reproduction | Remaining work |
|---|---|---|---|
| [codex/assurance-6-5](https://github.com/oliebridgeman-lang/agent-harness/tree/codex/assurance-6-5) | [AH-6.5](tickets/6/6.5.md) | [Setup and verification](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/assurance-6-5/REVIEW-SETUP.md) | Guarded publication at b87b96d. Focused fake-forge tests passed; final review and broader validation remain open. |
| [codex/assurance-6-6](https://github.com/oliebridgeman-lang/agent-harness/tree/codex/assurance-6-6) | [AH-6.6](tickets/6/6.6.md) | [Setup and verification](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/assurance-6-6/REVIEW-SETUP.md) | Proof correction at 61a87f3, setup cc47ee5. Focused Windows verification passed; full discovery and final review remain open. |
| [codex/assurance-6-8](https://github.com/oliebridgeman-lang/agent-harness/tree/codex/assurance-6-8) | [AH-6.8](tickets/6/6.8.md) | [Setup and verification](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/assurance-6-8/REVIEW-SETUP.md) | Correction 52b34af passed independent focused review. Full Windows discovery failed and needs native fixture verification; host disclosure approval remains required. |
| [codex/assurance-recovery](https://github.com/oliebridgeman-lang/agent-harness/tree/codex/assurance-recovery) | [AH-6.2](tickets/6/6.2.md), [AH-6.3](tickets/6/6.3.md) | [Setup and verification](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/assurance-recovery/REVIEW-SETUP.md) | Rerun orchestration and recovery together. Check review provenance, reviewer policy changes and scope reservations. |
| [codex/assurance-ac6](https://github.com/oliebridgeman-lang/agent-harness/tree/codex/assurance-ac6) | [AH-6.9](tickets/6/6.9.md) | [Setup and verification](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/assurance-ac6/REVIEW-SETUP.md) | Repeat the scoring controls and verify that unknown delegated usage cannot create a savings claim. |
| [codex/assurance-6-7](https://github.com/oliebridgeman-lang/agent-harness/tree/codex/assurance-6-7) | [AH-6.4](tickets/6/6.4.md), [AH-6.7](tickets/6/6.7.md) | [Setup and verification](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/assurance-6-7/REVIEW-SETUP.md) | Run the filesystem controls where supported. Keep each host’s evidence separate and retain the four Windows holds until exercised. |

## Earlier baseline · 22 December 2026

Start with the [11 engineering tickets](ASSURANCE.md) for priority, dependencies and acceptance criteria. The [handover](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/assurance-handover/.scratch/issues/ASSURANCE-HANDOVER.md) records the evidence, limitations and commands to resume. These are repository tickets, so their IDs refer to Markdown files in this fork.

[Integration](https://github.com/oliebridgeman-lang/agent-harness/tree/codex/assurance-integration) contains the earlier baseline. The six new review branches remain separate.

| Branch | Ticket | Why it exists | Next action |
|---|---|---|---|
| [codex/engineering-assurance-2026-12-22](https://github.com/oliebridgeman-lang/agent-harness/tree/codex/engineering-assurance-2026-12-22) | [All 11](ASSURANCE.md) | Reconcile the existing roadmap with the upstream assessment so overlapping proposals do not become duplicate work. | Use the ticket queue to select work. Use the current review branches above. |
| [codex/assurance-preflight](https://github.com/oliebridgeman-lang/agent-harness/tree/codex/assurance-preflight) | [AH-6.1](tickets/6/6.1.md) | Select trusted checks before calling a model. A candidate must not replace the check that judges it. | Run the preflight and trust modules with the compatibility fixes. Verify pins and zero model calls. |
| [codex/assurance-ledger](https://github.com/oliebridgeman-lang/agent-harness/tree/codex/assurance-ledger) | [AH-6.2](tickets/6/6.2.md), [AH-6.3](tickets/6/6.3.md) | Keep independent verdicts when a late worker reports success. Retain reservations when a checkpoint changes an owner or scope. | Replay both arrival orders, repository casing and stopped-owner controls. Hold unresolved conflicts. |
| [codex/assurance-windows](https://github.com/oliebridgeman-lang/agent-harness/tree/codex/assurance-windows) | [AH-6.4](tickets/6/6.4.md) | Recognise alternate spellings of a checkout without sharing receipts between distinct Git paths or worktrees. | Run the same acceptance cases on case-sensitive Linux. Check the cost of large shared stores. |
| [codex/assurance-runner](https://github.com/oliebridgeman-lang/agent-harness/tree/codex/assurance-runner) | [AH-6.7](tickets/6/6.7.md) | Give Windows, macOS and Linux one test collection with separate, revision-bound evidence. | Resolve the four blocked Windows checks where capabilities permit. Collect native receipts on Linux and macOS. |
| [codex/assurance-compat](https://github.com/oliebridgeman-lang/agent-harness/tree/codex/assurance-compat) | [AH-6.7](tickets/6/6.7.md), [AH-6.1](tickets/6/6.1.md) | Keep the parent Git environment intact across tests and use native locks where POSIX locking is unavailable. | Repeat the Git probe in the same process, exercise lock contention and check symlinks with suitable privileges. |
| [codex/assurance-fixtures](https://github.com/oliebridgeman-lang/agent-harness/tree/codex/assurance-fixtures) | [AH-6.7](tickets/6/6.7.md) | Run PR publication and receipt tests without a live forge or a POSIX-only launcher. | Replay both PR modules on each host and confirm that the fake forge receives the expected requests. |
| [codex/assurance-native](https://github.com/oliebridgeman-lang/agent-harness/tree/codex/assurance-native) | [AH-6.7](tickets/6/6.7.md) | Keep audit queue paths portable and exercise the real adoption hook through the host’s Bash. | Check legacy receipt preservation, canonical refresh and reconnect behavior with the release-test helper. |
| [codex/assurance-release-tests](https://github.com/oliebridgeman-lang/agent-harness/tree/codex/assurance-release-tests) | [AH-6.7](tickets/6/6.7.md) | Test the publisher offline on Windows and POSIX. A missing fake must stop the test before it reaches a real forge. | Run the release module including the missing-fake sentinel. Never publish a release as a test. |
| [codex/assurance-scoring](https://github.com/oliebridgeman-lang/agent-harness/tree/codex/assurance-scoring) | [AH-6.9](tickets/6/6.9.md) | Count retries, failures and missing measurements so a cheap false pass cannot win a comparison. | Review the AC6 correction on the new scoring branch. Hold live trials until a genuine comparator failure is captured. |
| [codex/assurance-integration](https://github.com/oliebridgeman-lang/agent-harness/tree/codex/assurance-integration) | [AH-6.1](tickets/6/6.1.md), [AH-6.2](tickets/6/6.2.md), [AH-6.3](tickets/6/6.3.md), [AH-6.4](tickets/6/6.4.md), [AH-6.7](tickets/6/6.7.md), [AH-6.9](tickets/6/6.9.md) | Combine the nine topic snapshots so tests exercise their dependencies together. | Review the new topics separately. Rerun on the candidate head before requesting a landing decision. |
| [codex/assurance-handover](https://github.com/oliebridgeman-lang/agent-harness/tree/codex/assurance-handover) | [All 11](ASSURANCE.md) | Preserve the implementation snapshot, evidence limits and restart instructions for another maintainer. | Read the handover, check newer receipts and resume from the stated revision. Keep ticket sign-off separate from publication. |

## Work that has no implementation branch yet

- [AH-6.10](tickets/6/6.10.md) is deferred until a valid comparator, real discriminating failure, cost baseline and frozen trial plan exist. [AH-6.11](tickets/6/6.11.md) keeps Jev deferred until measured residual ties and costs justify a separately authorised comparison.

## Before landing

A branch on the remote is a review snapshot. Test results belong to the recorded commit. Documentation changes also advance the branch head, so refresh evidence on the actual merge candidate. Keep the Windows, Linux and macOS results separate. Independent Luna review, final Sol review and coordinator sign-off have distinct roles. The coordinator decides whether each ticket meets its criteria and whether the candidate may land.
