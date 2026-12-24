# Remote branch decisions

Snapshot at main `69d9cebf0c8a`. The captured inventory contains 65 heads. Exact ancestry and tip subjects were checked against the isolated Git inventory and the retirement record. These are proposals only. The only approved consolidation is the roadmap under `.scratch/issues`. No branch deletion is approved. See the [captured tips](BRANCH-RETIREMENT.md) before comparing later updates.

44 non-main heads are ancestors of captured main. Before any proposed deletion, recheck current tips, protection, open PRs and external consumers. Keep main, six active feature heads and the current review. The remaining 13 require preservation and review of unique code and documentation before any consolidation. The integration head is contained in several review heads.

| Branch name | Purpose | Keep / consolidate / delete choice | Reasoning |
|---|---|---|---|
| `codex/assurance-6-5` | Guarded landing and fake-forge verification | Keep | Active landing review; retain host-trust hold and guarded submission evidence. |
| `codex/assurance-6-6` | Discriminating regression proof and controls | Keep | Active proof review; retain corrected assertions and setup. |
| `codex/assurance-6-7` | Native suite and Windows path evidence | Keep | Active portability review; native receipts and path controls remain separate. |
| `codex/assurance-6-8` | Bounded diagnostic disclosure and escalation | Keep | Active escalation review; Windows discovery and disclosure approval remain open. |
| `codex/assurance-ac6` | Expected-failure scoring correction | Keep | Active scoring review; retain expected-failure and unknown-usage controls. |
| `codex/assurance-compat` | Portable locks and environment compatibility | Consolidate (proposed) | Preserve native locking and environment controls in the relevant feature evidence. |
| `codex/assurance-fixtures` | Portable fake-forge test fixtures | Consolidate (proposed) | Preserve offline forge fixtures and their no-network checks. |
| `codex/assurance-handover` | Assurance handover and restart evidence | Consolidate (proposed) | Preserve restart instructions and receipts in permanent documentation first. |
| `codex/assurance-integration` | Combined assurance baseline | Consolidate (proposed) | Combined baseline is contained by review heads. Preserve its setup and evidence before retiring the ref. |
| `codex/assurance-ledger` | Independent verdict ledger controls | Consolidate (proposed) | Preserve ledger provenance tests and migration evidence. |
| `codex/assurance-native` | Native audit and hook portability | Consolidate (proposed) | Preserve native audit and hook test evidence. |
| `codex/assurance-preflight` | Trusted deterministic preflight | Consolidate (proposed) | Preserve pinned preflight and zero-model-call evidence. |
| `codex/assurance-recovery` | Verdict and queue recovery controls | Keep | Active recovery review; retain verdict provenance and reservations. |
| `codex/assurance-release-tests` | Offline release publisher tests | Consolidate (proposed) | Preserve offline publisher controls and missing-fake sentinel. |
| `codex/assurance-review-2026-12-23` | Independent review records and setup | Keep | Active independent review and verification records. |
| `codex/assurance-runner` | Shared native test runner | Consolidate (proposed) | Preserve shared-runner receipts and capability classifications. |
| `codex/assurance-scoring` | Offline regression scoring baseline | Consolidate (proposed) | Preserve scoring controls and measured-cost limitations. |
| `codex/assurance-windows` | Windows checkout identity checks | Consolidate (proposed) | Preserve path identity controls and native evidence. |
| `codex/engineering-assurance-2026-12-22` | Engineering assurance ticket queue | Consolidate (proposed) | Verify the roadmap on main and retain any separate documentation before considering retirement. |
| `codex/grouped-issues-2026-12-07` | Grouped historical issue snapshot | Delete (proposed) | Exact tip is retained by captured main; recheck protections, PRs and consumers before retirement. |
| `codex/upstream-investigation-2026-12-21` | Separate upstream research decisions | Consolidate (proposed) | Preserve the eight pinned historical research decisions separately before retiring the ref. |
| `docs/restore-invocation-header` | Restore invocation-header cost wording | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
| `feat/audit-score-ceiling` | Handle saturated audit-score evaluations | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
| `feat/skill-source-updates` | Update registered skill sources | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
| `gate0/0.1-pin-baseline` | Pin baseline and run identity | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
| `gate0/0.2-architecture-intent` | Map architecture and intent | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
| `gate0/0.3-engineering-history` | Review engineering history | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
| `gate0/0.4-code-enforcement` | Inspect code enforcement | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
| `gate0/0.5-standards-harness-md` | Review standards and harness guidance | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
| `gate0/0.6-reconcile-44` | Reconcile 44 roadmap items | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
| `gate0/close-0.7-benchmark` | Close the baseline benchmark round | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
| `gate1/G1-A-impl-fixture-portability` | Make worktree audit fixtures portable | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
| `gate1/G1-A-impl-portable-bash-guards` | Test portable adoption guards | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
| `gate1/G1-A-impl-run-lane-platform-split` | Separate native runner tests | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
| `gate1/G1-B-impl-model-invocation-fork` | Clean up invocation metadata | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
| `gate1/G1-B-impl-routing-dangling-name-rule` | Correct skill routing name checks | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
| `gate1/G1-D-impl-content-lint` | Refine content lint checks | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
| `gate1/G1-D-impl-gate-test-pins` | Pin gate test expectations | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
| `gate1/G1-D-impl-workflow-guard-test` | Test workflow gate guards | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
| `gate1/G1-E-impl-gate-scope` | Clarify gate scope | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
| `gate1/G1-E-impl-host-notes` | Document host behavior | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
| `gate1/G1-F-impl-skill-enforcement-guide` | Document skill enforcement | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
| `gate1/final-acceptance-worktree-guidance` | Clarify acceptance worktree guidance | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
| `gate1/final-allow-system-homes` | Allow system home paths in lint | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
| `gate1/final-harness-missing-skill-source` | Correct Harness skill source pointer | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
| `gate1/final-header-removal-guard` | Guard header removal conventions | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
| `gate1/final-review-doc-fixes` | Apply final review documentation fixes | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
| `gate1/final-routing-remedy-order` | Clarify routing failure remedies | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
| `gate1/reconcile-remaining-tickets` | Reconcile remaining tickets | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
| `gate1/scratch-cleanup-closed-tickets` | Clean up closed ticket records | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
| `gate2/acceptance-dirty-error-names-path` | Identify dirty paths in acceptance errors | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
| `gate2/document-timeout-and-cost` | Document gate timeout and cost | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
| `gate2/end-of-work-cleanup` | Document end-of-work cleanup | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
| `gate2/keep-delegate-receipts` | Retain delegate acceptance receipts | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
| `gate2/ticket-updates` | Update Gate 2 ticket evidence | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
| `gate3/close-tickets` | Close Gate 3 tickets | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
| `gate3/final-wording` | Clarify final acceptance wording | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
| `gate3/hold-abandoned-units` | Hold abandoned orchestration units | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
| `gate3/lightweight-protection` | Record lightweight protection guidance | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
| `gate3/safer-delegate-clone` | Document safer delegate cloning | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
| `gate3/ticket-updates` | Update Gate 3 ticket decisions | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
| `investigation/decision-assisted-sdlc-execution` | Investigate decision-assisted SDLC execution | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
| `main` | Default branch and captured baseline | Keep | Default branch and ancestry reference. |
| `safety/agent-worktree-layout` | Document agent worktree layout | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
| `safety/destructive-command-guard` | Document destructive-command safeguards | Delete (proposed) | Main retains this branch’s exact commit. Recheck protections, PRs and consumers before retirement. |
