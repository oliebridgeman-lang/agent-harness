# Engineering assurance queue

[Branch guide](ASSURANCE-BRANCHES.md) · [Current review handover](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/assurance-review-2026-12-23/REVIEW-HANDOVER.md) · [Agent checkpoints](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/assurance-review-2026-12-23/REVIEW-HANDOVER.md#agent-checkpoints)

24 December 2026 · Review in progress · [Historical roadmap](ROADMAP.md) · [Issue index](README.md)

**Goal.** Increase independently verified correctness while reducing tokens per accepted change. First let code answer questions it can settle. When the answer is incomplete, preserve the uncertainty and route only the missing decision to the right person or tool.

## Work in order

P0 addresses false completion, unsafe recovery, incorrect refusal and the entry point that runs before a model. P1 adds proof, reproducibility and cost measurement. P2 needs a valid comparator. P3 has no implementation commitment. Priorities reflect consequence. Dependencies determine start order.

| ID | Priority | Work | State | Needs |
|---|---|---|---|---|
| [AH-6.1](tickets/6/6.1.md) | P0 | Run deterministic checks before asking a model | In review | – |
| [AH-6.2](tickets/6/6.2.md) | P0 | Protect independent verdicts from late worker reports | In review | – |
| [AH-6.3](tickets/6/6.3.md) | P0 | Hold unknown queue states before reassignment | In review | – |
| [AH-6.4](tickets/6/6.4.md) | P0 | Recognise the same Windows checkout across path aliases | In progress | – |
| [AH-6.5](tickets/6/6.5.md) | P0 | Require current evidence before automatic landing | Focused validation passed, final review pending | 6.1, 6.2 |
| [AH-6.6](tickets/6/6.6.md) | P1 | Require a discriminating test for a claimed fix | Focused validation passed, final review pending | 6.1 |
| [AH-6.7](tickets/6/6.7.md) | P0 | Run a shared test suite on Windows, macOS and Linux | In progress | 6.4 for path checks |
| [AH-6.8](tickets/6/6.8.md) | P1 | Send only unresolved evidence to an agent | Focused review passed, full validation pending | 6.1 |
| [AH-6.9](tickets/6/6.9.md) | P1 | Build a scored regression corpus and cost baseline | Offline fix in review | – |
| [AH-6.10](tickets/6/6.10.md) | P2 | Compare scoped skills and selective review | Deferred until inputs and trial triggers pass | 6.8, 6.9 |
| [AH-6.11](tickets/6/6.11.md) | P3 | Evaluate Jev only for residual diagnostic ranking | Deferred | 6.9, 6.10 |

The first implementation snapshot combines 6.1, 6.2, 6.3, 6.4, 6.7 and the offline part of 6.9. Reconcile the current validation evidence before sign-off. A waiting ticket becomes ready when its named inputs have passing evidence. Conditional and deferred tickets also require their own triggers.

## Separate review branches · 24 December 2026

Use the [current handover](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/assurance-review-2026-12-23/REVIEW-HANDOVER.md) and choose one branch below. The merge guard already contains the recovery changes at `7f7f432`. The other branches start at `06f7ca8`. Keep them separate for owner review. No ticket has final sign-off.

| Implementation | Tickets | Reproduction | Remaining work |
|---|---|---|---|
| [codex/assurance-6-5](https://github.com/oliebridgeman-lang/agent-harness/tree/codex/assurance-6-5) | [AH-6.5](tickets/6/6.5.md) | [Setup and verification](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/assurance-6-5/REVIEW-SETUP.md) | Guarded publication at b87b96d. Focused fake-forge tests passed; final review and broader validation remain open. |
| [codex/assurance-6-6](https://github.com/oliebridgeman-lang/agent-harness/tree/codex/assurance-6-6) | [AH-6.6](tickets/6/6.6.md) | [Setup and verification](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/assurance-6-6/REVIEW-SETUP.md) | Proof correction at 61a87f3, setup cc47ee5. Focused Windows verification passed; full discovery and final review remain open. |
| [codex/assurance-6-8](https://github.com/oliebridgeman-lang/agent-harness/tree/codex/assurance-6-8) | [AH-6.8](tickets/6/6.8.md) | [Setup and verification](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/assurance-6-8/REVIEW-SETUP.md) | Correction 52b34af passed independent focused review. Full Windows discovery failed and needs native fixture verification; host disclosure approval remains required. |
| [codex/assurance-recovery](https://github.com/oliebridgeman-lang/agent-harness/tree/codex/assurance-recovery) | [AH-6.2](tickets/6/6.2.md), [AH-6.3](tickets/6/6.3.md) | [Setup and verification](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/assurance-recovery/REVIEW-SETUP.md) | Rerun orchestration and recovery together. Check review provenance, reviewer policy changes and scope reservations. |
| [codex/assurance-ac6](https://github.com/oliebridgeman-lang/agent-harness/tree/codex/assurance-ac6) | [AH-6.9](tickets/6/6.9.md) | [Setup and verification](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/assurance-ac6/REVIEW-SETUP.md) | Repeat the scoring controls and verify that unknown delegated usage cannot create a savings claim. |
| [codex/assurance-6-7](https://github.com/oliebridgeman-lang/agent-harness/tree/codex/assurance-6-7) | [AH-6.4](tickets/6/6.4.md), [AH-6.7](tickets/6/6.7.md) | [Setup and verification](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/assurance-6-7/REVIEW-SETUP.md) | Run the filesystem controls where supported. Keep each host’s evidence separate and retain the four Windows holds until exercised. |

## Earlier validation · 22 December 2026

**Handover approved. Merge on hold.** At `9d78fee` all five declared gates passed. Windows discovery ran 508 tests, with 480 passes and 28 skips. The native runner classified four skips as blocked and 24 as unsupported. There were no failed IDs. The full receipt correctly refused to verify. See [AH-6.7](tickets/6/6.7.md) for the capabilities needed.

Sol found an expected-failure scoring bug in the earlier snapshot. [AH-6.9 AC6](tickets/6/6.9.md) now has a correction on [codex/assurance-ac6](https://github.com/oliebridgeman-lang/agent-harness/tree/codex/assurance-ac6). Full validation and final review of the current changes are pending.

## First integration evidence

At `4c3b96c7` on Windows, all five declared gates exited zero. The gates cover selected checks. Full discovery found additional portability failures in audit paths, the network-restoration hook and release shell fixtures. See [the Windows record](tickets/6/6.7.md) for counts. Recheck the current candidate before landing.

Independent review reproduced a path to a false pass through an unpinned script, a verdict hidden by a repository case change and a lost reservation after a checkpoint refresh. The corrected preflight, trust, orchestration and recovery modules passed 71 tests together. Git still read the checkout after the run. Preflight currently accepts pinned direct Python scripts only. The host must establish trust in their dependencies.

The [offline scorer](https://github.com/oliebridgeman-lang/agent-harness/blob/9d78fee007a5c5dc2a9bc052b6c84e31a011eaeb/docs/assurance-scoring.md) uses synthetic measurements. Its results support testing the decision rules. No live comparison or adoption of Jev is scheduled.

## Decide before spending tokens

| Question | First operation without a model | Stop or escalate |
|---|---|---|
| Which workflow applies? | Read explicit user choice, host capabilities, changed paths, symbols and the project's approved check map. | Honour an explicit supported choice. For unknown coverage use the approved full checks or hold. Ask for intent only if the ambiguity changes scope. |
| What changed and what might break? | Use Git diff, references, compiler or language-server queries and dependency tests where available. | Return exact matches with locations. Ask an agent only about an unresolved semantic dependency. |
| Is the implementation correct? | Run declared type, lint, unit, integration and user-surface checks as applicable. Compare the faulty revision and a control. | Report a known failure directly. For repair, supply a reproducer. For missing requirements, seek independent judgement. |
| Can a worker be replaced? | Read owner state, scope reservations, receipts, open gates and current PR identity. | Hold on conflict or uncertainty. No model grants ownership. |
| Can work land? | Bind current evidence, trusted reviewer provenance, integration result, target rules and authority. | Deny on failure or missing proof. A model cannot grant an exception. |
| What deserves an agent call? | Deduplicate evidence and remove known outcomes. Check the budget and data permissions. | Send one bounded question if allowed. Never expand authority through a fallback. |

A chat host may have already invoked a model. Count that cost. A genuine zero-call path needs a CLI, CI job or host integration that can run before the model. An instruction inside a skill cannot provide that guarantee.

## Shared acceptance rules

- Use the same pinned inputs and trusted policy for replay. Record the revision, fixture, command, check IDs, observed result, expected result and call counts. Compare normalised evidence while retaining raw output privately. Never commit credentials, transcripts or client data.
- Every implementation needs a positive control, a negative control that catches the missing safeguard and a blocked or malformed case. Show the new check catching the old behavior or a deliberate mutation. A skipped test is unverified. Preserve existing passing coverage.
- Use PASS for the declared checks only, FAIL for an observed violation, HOLD for missing authority or evidence and REVIEW for a remaining judgment. Preserve all reasons. Only a complete PASS can advance to a separate authorisation decision. A known failure still blocks progress when other evidence is missing. Map existing CLI results without conflating exit codes from different tools.
- The same evidence must produce the same control decision offline. Test with model and network transports disabled or replaced by counting stubs. A failing or absent model never weakens a requirement. Switching off the optional model path restores the deterministic baseline.
- Acceptance of an experiment means the comparison and decision are reproducible. It may conclude reject, defer or inconclusive. Count failures and retries in the numerator, unique independently accepted tasks in the denominator. Avoid savings claims without directly observed usage and a fixed quality floor.
- Keep the [repository checks](../../AGENTS.md) and the ticket-specific tests. Update affected contracts with implementation. Do not use a successful planning review as evidence that these controls are implemented.

## How to stop early

Run cheap local checks before expensive ones. Given the same observations, use the following order to pick one primary result and keep the other reasons in the record.

1. A denied or unknown permission stops the affected action immediately. Return HOLD. Do not execute an untrusted command to discover whether it works.
2. An observed violation returns FAIL. Report the reproducer without a model call. A separately requested repair may use the agent.
3. Missing, stale or inconclusive required evidence returns HOLD. Name the smallest missing prerequisite. A model answer cannot supply a missing test result.
4. A policy-required judgement that cannot be computed returns REVIEW. Send only the unresolved question if permitted. Route authority and product decisions to the accountable human.
5. Otherwise return PASS for the named scope. An empty or incomplete scope cannot pass. Recheck permission at every consequential action.

Example: a failing type check ends an assurance-only request with the file, diagnostic and command. A request to repair that failure can then use a coding agent. The checker must run again after the repair.

## Reconciliation

The [44-row snapshot](https://github.com/oliebridgeman-lang/agent-harness/blob/69d9cebf0c8a07da43e85e85c8d4a04f90cd831b/.scratch/issues/ROADMAP.md) remains the historical source for AH-0 through AH-5. The current queue below supersedes duplicate work requests. No old file has been deleted. The [eight research records](https://github.com/oliebridgeman-lang/agent-harness/blob/378cbc6de7a6dab55a5c7557bc57bfa53f41877a/.scratch/issues/ROADMAP.md) are linked at their own revision. They were based on upstream, so their separate issue index is not merged over this one.

### Main backlog

The 44 historical IDs below link to retained ticket files where available. Removed ticket files link to the historical status matrix, which preserves their decisions and reopen triggers. The eight upstream research records follow separately. These dispositions describe scope and dependencies and do not grant implementation sign-off.

| Prior ID | Decision | Scope retained or reason to stop |
|---|---|---|
| [0.7](tickets/0/0.7.md) | Split | Build offline grading in 6.9 now. Preserve the real-failure trigger for model trials. |
| [1.1](tickets/1/1.1.md) | Defer | Reopen only for a reproduced lost decision or stale handoff. No memory service. |
| [2.1](tickets/2/2.1.md) | Consolidate | 6.1 handles explicit rules. 6.8 bounds escalation. 6.10 measures natural routing alongside outcomes. Drop the standalone routing-rate study. |
| [2.8](tickets/2/2.8.md) | Split | 6.4 covers the new path defect. 6.7 covers Windows locks, platform evidence and timeout behavior. No shell survey. |
| [3.1](tickets/3/3.1.md) | Narrow | In 6.10 use intent, evidence, correctness and efficiency as review questions. Additional reviewers need a demonstrated miss. |
| [3.3](tickets/3/3.3.md) | Split | 6.1–6.7 test software invariants without waiting for a model baseline. 6.9 grades model efficacy. Minor lint extensions stay deferred. |
| [4.11](tickets/4/4.11.md) | Consolidate | 6.8 bounds the input. 6.9 and 6.10 measure whole-task cost. No separate token study. |
| [5.6](tickets/5/5.6.md) | Consolidate | Reuse 6.9 on material changes. Drop blanket practice scoring for every edit. |
| [2.4](ROADMAP.md#44-item-status-matrix), [2.5](ROADMAP.md#44-item-status-matrix) | Narrow follow-up | 6.2 and 6.3 address specific failures only. Keep the store and scheduler design. |
| [2.7](ROADMAP.md#44-item-status-matrix), [5.4](ROADMAP.md#44-item-status-matrix) | Keep closed | Reuse existing tools and host boundaries. 6.5 covers the missing decision at publication. No generic broker. |
| [0.1](ROADMAP.md#44-item-status-matrix), [0.2](ROADMAP.md#44-item-status-matrix), [0.3](ROADMAP.md#44-item-status-matrix), [0.4](ROADMAP.md#44-item-status-matrix), [0.5](ROADMAP.md#44-item-status-matrix), [0.6](ROADMAP.md#44-item-status-matrix) | Complete | Retain pinned history. Refresh inputs when evaluating a candidate. |
| [1.2](ROADMAP.md#44-item-status-matrix), [1.3](ROADMAP.md#44-item-status-matrix), [1.4](ROADMAP.md#44-item-status-matrix), [2.2](ROADMAP.md#44-item-status-matrix), [2.3](ROADMAP.md#44-item-status-matrix), [2.6](ROADMAP.md#44-item-status-matrix), [2.9](ROADMAP.md#44-item-status-matrix) | Keep closed | Existing host guidance, stores and cleanup rules cover the recorded scope. No parallel plugin or orchestration framework. |
| [3.2](ROADMAP.md#44-item-status-matrix), [3.4](ROADMAP.md#44-item-status-matrix), [3.5](ROADMAP.md#44-item-status-matrix), [3.6](ROADMAP.md#44-item-status-matrix), [3.7](ROADMAP.md#44-item-status-matrix) | Keep closed | Current playbooks and targeted experiments cover workflow and review. No universal tiers, extra traces or default fan-out. |
| [4.1](ROADMAP.md#44-item-status-matrix), [4.2](ROADMAP.md#44-item-status-matrix), [4.3](ROADMAP.md#44-item-status-matrix), [4.4](ROADMAP.md#44-item-status-matrix), [4.5](ROADMAP.md#44-item-status-matrix), [4.6](ROADMAP.md#44-item-status-matrix), [4.7](ROADMAP.md#44-item-status-matrix), [4.8](ROADMAP.md#44-item-status-matrix), [4.9](ROADMAP.md#44-item-status-matrix), [4.10](ROADMAP.md#44-item-status-matrix) | Keep closed | External references need a local reproducer before further investigation. |
| [5.1](ROADMAP.md#44-item-status-matrix), [5.2](ROADMAP.md#44-item-status-matrix), [5.3](ROADMAP.md#44-item-status-matrix), [5.5](ROADMAP.md#44-item-status-matrix) | Keep closed | Retain the registry, monitoring and project-local guidance. Test exposure in 6.10 before changing defaults. |

### Upstream capability research

| Prior ticket | Decision | Rationale |
|---|---|---|
| [AH-UP-1.0 · Dependency governance](https://github.com/oliebridgeman-lang/agent-harness/blob/378cbc6de7a6dab55a5c7557bc57bfa53f41877a/.scratch/issues/tickets/upstream/anthropics/1.0.md) | Narrow | Use the existing registry. For a real dependency record its gap, revision, owner, permissions, licence and rollback. No federation service. |
| [AH-UP-1.1 · Claude Code Playground](https://github.com/oliebridgeman-lang/agent-harness/blob/378cbc6de7a6dab55a5c7557bc57bfa53f41877a/.scratch/issues/tickets/upstream/anthropics/1.1.md) | Reference | Unsupported examples are useful only for a concrete host failure. |
| [AH-UP-1.2 · Agent Skills](https://github.com/oliebridgeman-lang/agent-harness/blob/378cbc6de7a6dab55a5c7557bc57bfa53f41877a/.scratch/issues/tickets/upstream/anthropics/1.2.md) | Reference | Use the published specification for packaging and 6.10 for observed host behavior. |
| [AH-UP-1.3 · Official plugins](https://github.com/oliebridgeman-lang/agent-harness/blob/378cbc6de7a6dab55a5c7557bc57bfa53f41877a/.scratch/issues/tickets/upstream/anthropics/1.3.md) | Defer | Compare one candidate only after a demonstrated residual review gap. No catalog inventory. |
| [AH-UP-1.4 · Quickstarts](https://github.com/oliebridgeman-lang/agent-harness/blob/378cbc6de7a6dab55a5c7557bc57bfa53f41877a/.scratch/issues/tickets/upstream/anthropics/1.4.md) | Absorb | 6.6 takes the failing proof and control idea. No runtime import or reviewer crew. |
| [AH-UP-1.5 · Launch Your Agent](https://github.com/oliebridgeman-lang/agent-harness/blob/378cbc6de7a6dab55a5c7557bc57bfa53f41877a/.scratch/issues/tickets/upstream/anthropics/1.5.md) | Defer | No managed execution requirement has been established. |
| [AH-UP-1.6 · Knowledge Work Plugins](https://github.com/oliebridgeman-lang/agent-harness/blob/378cbc6de7a6dab55a5c7557bc57bfa53f41877a/.scratch/issues/tickets/upstream/anthropics/1.6.md) | Defer | No missing domain integration is established. Keep connectors local to a project. |
| [AH-UP-1.7 · Prompt tutorial](https://github.com/oliebridgeman-lang/agent-harness/blob/378cbc6de7a6dab55a5c7557bc57bfa53f41877a/.scratch/issues/tickets/upstream/anthropics/1.7.md) | Retire | The [maintainer notice](https://github.com/anthropics/prompt-eng-interactive-tutorial/blob/277b2b93f2c19c7da0523486c7cf62b60862d946/README.md) says the material targets retired models. |

## Evidence behind prioritisation

The assessed [fork](https://github.com/oliebridgeman-lang/agent-harness/tree/69d9cebf0c8a07da43e85e85c8d4a04f90cd831b) included upstream `030f557`. In temporary Windows fixtures, the orchestration suite passed 16 tests per revision and the fork passed seven selected acceptance tests with consistent path spelling. A simulated forge exposed the late-verdict and unknown-state cases. A controlled case-only alias failed on both revisions. The fork already holds abandoned and zombie-reconciled units, unlike upstream. Preserve that fix.

The [previous baseline](tickets/0/0.7.md) saturated its practice cases and did not run a Harness arm. The [Claude listing probes](../../docs/skill-enforcement.md) recorded additional first-call tokens for the full catalog. Neither shows a net productivity effect. Evidence for that question belongs in 6.9 and 6.10.

The queue records decisions and evidence. It grants no authority to enable Actions, change host settings, start live trials, adopt Jev or publish releases.
