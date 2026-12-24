# Engineering assurance queue

[Branch guide](ASSURANCE-BRANCHES.md) · [Current review handover](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/assurance-review-2026-12-23/REVIEW-HANDOVER.md) · [Agent checkpoints](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/assurance-review-2026-12-23/REVIEW-HANDOVER.md#agent-checkpoints)

24 December 2026 · Review in progress · [Historical roadmap](ROADMAP.md) · [Issue index](README.md)

**Authority.** AH-6.1 through AH-6.11 are the sole current roadmap. The 44 earlier decisions and eight upstream research records are historical evidence only. They do not reopen work or authorise implementation. No feature has final owner approval.

**Goal.** Increase independently verified correctness while reducing total tokens and cost per independently verified successful engineering outcome. Include failed attempts, retries and delegation in the numerator. Count each independently accepted outcome once in the denominator. Report unknown usage or cost as unknown and withhold the corresponding savings claim.

## Work in order

P0 covers deterministic preflight, verdicts, recovery, path identity and landing authority. P1 adds discriminating proof, portability, bounded escalation and cost measurement. P2 defers skills and review comparisons until valid inputs and approval. P3 conditionally evaluates Jev only for measured residual ranking ties. Priorities reflect consequence. Dependencies determine start order.

| ID | Priority | Work | State | Needs |
|---|---|---|---|---|
| [AH-6.1](tickets/6/6.1.md) | P0 | Run deterministic checks before asking a model | In review | – |
| [AH-6.2](tickets/6/6.2.md) | P0 | Protect independent verdicts from late worker reports | In review | – |
| [AH-6.3](tickets/6/6.3.md) | P0 | Hold unknown queue states before reassignment | In review | – |
| [AH-6.4](tickets/6/6.4.md) | P0 | Recognise the same Windows checkout across path aliases | In progress | – |
| [AH-6.5](tickets/6/6.5.md) | P0 | Require current evidence before automatic landing | HOLD for host trust and final review | 6.1, 6.2 |
| [AH-6.6](tickets/6/6.6.md) | P1 | Require a discriminating test for a claimed fix | Focused validation passed, final review pending | 6.1 |
| [AH-6.7](tickets/6/6.7.md) | P1 | Run a shared test suite on Windows, macOS and Linux | In progress | 6.4 for path checks |
| [AH-6.8](tickets/6/6.8.md) | P1 | Send only unresolved evidence to an agent | Focused review passed, full Windows discovery failed, host disclosure approval required | 6.1 |
| [AH-6.9](tickets/6/6.9.md) | P1 | Build a scored regression corpus and cost baseline | Offline fix in review | – |
| [AH-6.10](tickets/6/6.10.md) | P2 | Compare scoped skills and selective review | Deferred until inputs and trial triggers pass | 6.8, 6.9 |
| [AH-6.11](tickets/6/6.11.md) | P3 | Evaluate Jev only for residual diagnostic ranking | Deferred | 6.9, 6.10 |

Start with 6.1–6.4 and the offline part of 6.9. Their review snapshots are evidence to inspect, not approvals. Keep 6.5 on hold until the host can establish trusted reviewer and action authority and enforce the tested integration result. Models cannot authorise landing or satisfy independent review. No production Jev adoption is authorised. Other tickets retain their dependencies and acceptance criteria. Deferred tickets also require their own triggers and approval.

## Decision layers

1. Deterministic inspection reads the diff, scope, policy, environment and available evidence.
2. Deterministic verification runs trusted checks and binds their results to the candidate.
3. Deterministic decisions apply permissions, required evidence and stop rules. These first three layers must be callable before any model invocation through a CLI, CI job or host integration.
4. Optional learned ranking may order residual diagnostics only after evaluation. It cannot change required checks, permissions, ownership or acceptance.
5. Agentic reasoning handles a bounded unresolved question within the existing authority and budget.
6. Deterministic acceptance reruns required checks and decides the outcome from current evidence. A model cannot grant authority or override a failed or missing check.

## Feature lifecycle

Keep this roadmap on main as the single authority. Use one clean feature branch from current main for each feature. Existing review branches below are historical snapshots and do not authorise merging them. Split each feature into independently testable subtasks using its existing acceptance criteria. For each subtask, demonstrate the improvement with before and after behavior and record the commands and results. Retirement requires all required tests to pass, independent review and owner approval. Hold unverified or failing work. In the same approved merge, remove only the corresponding completed active .scratch ticket or scope, preserve permanent evidence and rationale in harness documentation, and update the roadmap and links. Preserve historical records. No feature is approved by this planning record.

## Subtask sequence

The AC IDs below refer to the criteria in each ticket. Each group needs its own evidence and review before owner approval. This map creates no additional backlog.

| Ticket | Independently testable groups, in order |
|---|---|
| 6.1 | AC1–2 selection and coverage · AC3 trust and missing prerequisites · AC4–5 decisions and zero-call replay |
| 6.2 | AC1–2 verdict ordering and supersession · AC3–4 provenance and identity · AC5 interruption recovery |
| 6.3 | AC1 unknown states · AC2–3 eligibility and gates · AC4 reservations and repeatability |
| 6.4 | AC1–2 filesystem identity and aliases · AC3–4 distinct checkouts and safe failure |
| 6.5 | AC1–2 guarded evidence · AC3 host enforcement and race hold · AC4 reconciliation · AC5 no model authority |
| 6.6 | AC1–2 discriminating proof · AC3 mutation control · AC4–5 repeatability and independent review |
| 6.7 | AC1–2 native runs · AC3–5 negative controls and baseline · AC6–7 fixture isolation and shared IDs |
| 6.8 | AC1–2 bounded escalation · AC3–4 disclosure and budget · AC5 recheck and measurement |
| 6.9 | AC1–2 fixtures and trial trigger · AC3–4 scoring and cost · AC5–6 trial rules and expected-failure control |
| 6.10 | AC1–2 matched comparison · AC3 scoring controls · AC4–5 held-out quality and cost decision |
| 6.11 | AC1 trigger · AC2–4 matched ranking and invariant controls · AC5–6 held-out decision and rollback |

## Separate review branches · 24 December 2026

Historical review snapshots only. Branches and results below do not authorise integration or owner sign-off. Use the feature lifecycle above for future work.

The [handover](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/assurance-review-2026-12-23/REVIEW-HANDOVER.md) records the review snapshots below. The merge guard already contains the recovery changes at `7f7f432`. The other branches start at `06f7ca8`. Keep them separate for owner review. No ticket has final sign-off.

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

## Acceptance criterion count

The numbered checkbox criteria in tickets/6 total 57 at this revision. At `8ffb19e` they totalled 54. AH-6.7 AC6–7 and AH-6.9 AC6 were added subsequently. Counts are criteria, not tickets or approved features. Compare with `git show 8ffb19e:<path>` for the original text.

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

The [44-row snapshot](https://github.com/oliebridgeman-lang/agent-harness/blob/69d9cebf0c8a07da43e85e85c8d4a04f90cd831b/.scratch/issues/ROADMAP.md) remains the historical source for AH-0 through AH-5. AH-6.1–6.11 alone govern current work. These historical decisions and research records do not reactivate work. No old file has been deleted. The [eight research records](https://github.com/oliebridgeman-lang/agent-harness/blob/378cbc6de7a6dab55a5c7557bc57bfa53f41877a/.scratch/issues/ROADMAP.md) are linked at their own revision. They were based on upstream, so their separate issue index is not merged over this one.

### Main backlog

The 44 historical IDs below link to retained ticket files where available. Removed ticket files link to the historical status matrix, which preserves their decisions and reopen triggers. The eight upstream research records follow separately. These historical dispositions describe past decisions and do not grant implementation sign-off.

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

### Limits of historical decisions

- AH-2.8 retains U10 as a direct-process-only timeout limitation. The historical process-group fix was rejected for cancellation regressions. Reopen on a recorded leftover-process incident. AH-6.7 gathers platform evidence and does not establish descendant containment. AH-4.7 stays closed.
- AH-2.9 recorded false eligibility for a stale record and a directory in use. Its cleanup-decision trigger remains in the historical matrix. AH-5.4 established no tenant or read-confinement guarantee. Those boundaries remain with the host and operator. AH-6.5 addresses publication only.
- AH-4.8 reopens on accessible primary evidence naming a testable practice. AH-4.9 requires verified sources and a design-quality fixture. AH-4.3 completed research with adoption deferred and source content unconfirmed.
- AH-5.1 observed local monitor behavior while fork Actions were disabled. Reopen on a missed detection or invisible failure. AH-5.2 removed the flag from the 46 then-flagged skills. New upstream skills require an explicit decision. AH-5.5 remains closed until a repeated project-local gap.
- AH-3.4 retains optional unticketed receipt wording without a template mandate. AH-3.7 and AH-4.10 closed for lack of relevant evidence. Their historical triggers remain in the matrix.
- AH-0.7 paused after practice cases saturated without a Harness arm. AH-6.9 AC2 still needs a real comparator failure. AH-4.11 measured host-specific first-call listing cost only, with mid-session cost unknown. It established no productivity benefit.

## Evidence behind prioritisation

The assessed [fork](https://github.com/oliebridgeman-lang/agent-harness/tree/69d9cebf0c8a07da43e85e85c8d4a04f90cd831b) included upstream `030f557`. In temporary Windows fixtures, the orchestration suite passed 16 tests per revision and the fork passed seven selected acceptance tests with consistent path spelling. A simulated forge exposed the late-verdict and unknown-state cases. A controlled case-only alias failed on both revisions. The fork already holds abandoned and zombie-reconciled units, unlike upstream. Preserve that fix.

The [previous baseline](tickets/0/0.7.md) saturated its practice cases and did not run a Harness arm. The [Claude listing probes](../../docs/skill-enforcement.md) recorded additional first-call tokens for the full catalog. Neither shows a net productivity effect. Evidence for that question belongs in 6.9 and 6.10.

The queue records decisions and evidence. It grants no authority to enable Actions, change host settings, start live trials, adopt Jev or publish releases.
