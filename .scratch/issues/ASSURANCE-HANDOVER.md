# Engineering assurance handover

**22 December 2026 · Review snapshot · Hold merge**

Use the [branch guide](ASSURANCE-BRANCHES.md) for purpose, rationale and next actions. The revisions below identify the implementation snapshots before the shared documentation update. Validate the actual candidate head before landing.

Start with [the integration commit](https://github.com/oliebridgeman-lang/agent-harness/commit/9d78fee007a5c5dc2a9bc052b6c84e31a011eaeb) on `codex/assurance-integration`. It includes all nine topic branches. The handover branch adds documentation only. Test the integration revision to compare like for like. The [assurance queue](ASSURANCE.md) carries the dependency order and links to the acceptance criteria.

The fork's main branch remains at `69d9ceb`. Planning started from `7496af8` on `codex/engineering-assurance-2026-12-22`. No implementation ticket has final sign-off. No hosted workflows, releases or live model trials were enabled.

## Current decision

**Sol approved the handover and held the merge.** The first corrective task is [AH-6.9 AC6](tickets/6/6.9.md). The native corpus runner can turn an expected assertion failure into a passing case. Add the three regression controls in the ticket and fix the classification. Keep full platform support and unattended process containment unverified.

On Windows at `9d78fee`, the repository validator and all five declared gates passed. The acceptance run and check agreed on run `eca0f083-7de4-4e0c-ad4f-aee268767c1e`. All three selected native corpus tests passed without skips. Standard discovery exited 0 with 508 tests and 28 skips.

The shared runner reported **480 passed, zero failed, four blocked and 24 unsupported**. Its exit 1 and refusal to verify a full claim reflect incomplete coverage. The blocked cases need a case-sensitive volume or symlink privileges. [AH-6.7](tickets/6/6.7.md) records the capability breakdown and receipt digest. Collect new evidence for any later candidate.

| Branch under `codex/assurance-` | Reviewed snapshot | Scope and strongest focused evidence |
|---|---|---|
| preflight | `7932c57` | AH-6.1. Trusted policy, selection, holds and zero-call controls. An absolute Python command cannot substitute an unpinned script. |
| ledger | `ab8bb8d` | AH-6.2 and 6.3. Late reports cannot replace independent verdicts. Mixed-case forge identities reconcile. Former owners and pending external work retain scope reservations. |
| compat | `23acc38` | AH-6.7. Windows lock contention and release, offline forge and Git environment probes. With these changes, 71 combined preflight, trust, orchestration and recovery tests passed at `4c3b96c7`, followed by a working Git query in the same process. |
| windows | `3e88f9e` | AH-6.4. Four independent Windows controls passed for case aliases, linked worktrees, legacy namespaces and distinct hardlinked manifests. Case-sensitive Linux still required. |
| runner | `bae9c79` | AH-6.7. One Python suite and revision-bound native receipts. A failed full report was correctly refused. |
| fixtures | `11e88fc` | AH-6.7. Offline PR publication and receipt tests passed 34/34. |
| native | `a37cc70` | AH-6.7. Canonical queue keys with legacy evidence preserved. Transport 7/7 and runner 9/9 passed. Audit had 17 passes and one Linux-only skip. |
| release-tests | `890a833` | AH-6.7. Release fixtures passed 12/12 with Git Bash, including refusal when the fake forge cannot load. |
| scoring | `f13f5fa` | AH-6.9 offline only. 15 scorer tests passed. Three native corpus controls passed on integrated `95a5481`. Missing measurements and failed native cases no longer silently qualify. |

## Earlier run and remaining limitations

On Windows with Python 3.13.15, Node 24.19.0 and Git 2.55.0.windows.3, all five declared gates passed at `4c3b96c7`. The wider native runner collected **499 IDs** and reported **457 passed, 13 failed, five blocked and 24 unsupported**. The full standard discovery run reported one failure, 17 errors and 29 skips, including subtest errors. The failing groups were audit path separators, the network restoration hook and Bash release fixtures. Their fixes passed the focused checks above. See [AH-6.7](tickets/6/6.7.md) for the original baseline and required evidence.

- The current Windows host lacks symlink privilege and a case-sensitive volume. A blocked receipt can be the correct outcome even after all executable assertions pass. Keep blocked and unsupported IDs separate.
- An isolated Windows process probe observed surviving children after normal exit, overflow, timeout and cancellation. The fixture stopped its children. Do not claim unattended descendant containment.
- Legacy receipt discovery scans a shared store. One Windows probe on `7f537ca` took about 11 seconds with 1,000 namespaces. Check large shared stores before scaling that pattern.
- [Preflight](../../skills/harness/references/preflight.md) supports approved, pinned direct Python entry points. The host must trust and pin check-defining dependencies and provide isolation.
- [Scoring](../../docs/assurance-scoring.md) uses synthetic data. There is no measured production saving. A real comparator failure is still needed before the proposed live comparison.

## Resume in order

1. Start a correction branch from integration for AH-6.9. The commands below reproduce the earlier implementation snapshot in a separate clean checkout. Use the new candidate SHA for verification after edits. Keep credentials out of the test process and store receipts outside the checkout.

```powershell
git switch --detach 9d78fee007a5c5dc2a9bc052b6c84e31a011eaeb
git status --short
python scripts/check.py
python -m unittest discover -s scripts/tests -v
$report = Join-Path $env:TEMP "harness-windows-9d78fee-$([guid]::NewGuid()).json"
python scripts/run_tests.py --timeout 2400 --report $report
python scripts/run_tests.py --verify-report $report
python scripts/assurance_corpus.py --native
```

2. Inspect each exit code. Run the [declared gates](../../evaluations/assurance/acceptance.json) in the checkout holding their original declaration. A fresh clone does not include local receipt history. Record a new declaration explicitly if needed and label it separately. The declared preflight gate omits the separate trust module, which full discovery includes.

```text
node skills/harness/scripts/check-plan.mjs acceptance run evaluations/assurance/acceptance.json
node skills/harness/scripts/check-plan.mjs acceptance check evaluations/assurance/acceptance.json
python -m unittest scripts.tests.test_preflight_trust
```

3. Run the [same suite](../../docs/portability.md) on actual Linux and macOS hosts. Keep receipts separate. Follow AH-6.7 for the repeated Linux reference run, pinned temporary Skills CLI checks and baseline comparisons. Keep incomplete platform claims open. Leave hosted Actions disabled.
4. Use Luna extra high for investigation, fixes and validation with separate Luna extra high reviewers. Request a Sol medium recheck after the expected-failure fix. The coordinator verifies evidence and decides ticket status and any merge. Recheck the target branch and refresh evidence after changes.
5. Leave AH-6.5, 6.6 and 6.8 dependent on their inputs. AH-6.10 remains conditional. Jev in AH-6.11 remains deferred. No paid comparison is authorised.
