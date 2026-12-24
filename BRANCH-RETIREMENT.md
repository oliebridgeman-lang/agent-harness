# Fork branch inventory

Snapshot 24 December 2026, 11:00 UTC. Read-only owner review of [oliebridgeman-lang/agent-harness](https://github.com/oliebridgeman-lang/agent-harness). The table records the snapshot before subsequent review pushes and the ticket update to main. Only rows marked Candidate are proposed for retirement.

## Findings

65 remote heads were observed. 45 are ancestors of or equal to origin/main, including main itself. Of the other 20, 19 have commits reachable from no other remote head and one, the historical integration head, is contained in several review branches. No two remote heads have identical tips.

44 merged non-main heads are proposed retirement candidates only after the owner checks branch protection, external consumers, and any open or newly opened PRs. Keep main and all 20 unmerged heads for now. Historical documentation can be unique even when code is already represented. Preserve it until the owner explicitly approves consolidation.

Exact ancestry uses the captured remote main 69d9cebf0c8a07da43e85e85c8d4a04f90cd831b. Ahead and behind count commits relative to main. Unique counts commits reachable from that head and no other captured remote head. These are commit-identity comparisons, so cherry-picked equivalent changes can still count as unique. No patch-equivalence or permission to delete is implied.

## Remote heads

| Branch | Exact SHA | Main ancestry | Ahead / behind | Unique commits | Recommendation and dependency |
|---|---|---|---:|---:|---|
| `codex/assurance-6-5` | `69862c57baae3b201ea73b2bc9f327f67004379b` | outside main | 44 / 0 | 2 | Keep. AH-6.5 guarded publication review; local correction is ahead. |
| `codex/assurance-6-6` | `cc47ee52f697203b9f398750d1bac497ed2bcaa3` | outside main | 42 / 0 | 4 | Keep. AH-6.6 proof review, setup and negative controls. |
| `codex/assurance-6-7` | `a0eb06630245151c57ee5d48dadcd764e1d7a382` | outside main | 41 / 0 | 3 | Keep. AH-6.4/6.7 filesystem and native verification review. |
| `codex/assurance-6-8` | `52b34af42587c68437b3a844e9ef4ccd64f6a2fb` | outside main | 41 / 0 | 3 | Keep. AH-6.8 disclosure review; full Windows discovery has failures. |
| `codex/assurance-ac6` | `1af3dd79f9abaff7de269e640c8c0917b8d555e7` | outside main | 42 / 0 | 4 | Keep. AH-6.9 scoring correction and review. |
| `codex/assurance-compat` | `fed9cd803bd9c9a7562464eae9f7dd460ce31f76` | outside main | 6 / 0 | 2 | Keep. Historical assurance topic or evidence. Retain unique commits until reviewed or explicitly preserved elsewhere. |
| `codex/assurance-fixtures` | `336bf3f7c2356ee7bb23fe111026ee96b34e3358` | outside main | 5 / 0 | 2 | Keep. Historical assurance topic or evidence. Retain unique commits until reviewed or explicitly preserved elsewhere. |
| `codex/assurance-handover` | `7fe900efeebf8e0e1c335d66c22081c73d9edebf` | outside main | 40 / 0 | 4 | Keep. Handover and restart evidence; retain until superseded. |
| `codex/assurance-integration` | `06f7ca81ecbc1abc9a761e1f4204ebc4ea264d33` | outside main | 38 / 0 | 0 | Keep. Historical combined baseline. Retain until separate reviews and landing decision. Remote is 06f7ca8; local integration is ahead. |
| `codex/assurance-ledger` | `03f8854efeb6d35fb872330b8d5f26f52aa20c7c` | outside main | 7 / 0 | 2 | Keep. Historical assurance topic or evidence. Retain unique commits until reviewed or explicitly preserved elsewhere. |
| `codex/assurance-native` | `778ac34eb106f0657509306a315eba68ca2bc186` | outside main | 28 / 0 | 2 | Keep. Historical assurance topic or evidence. Retain unique commits until reviewed or explicitly preserved elsewhere. |
| `codex/assurance-preflight` | `9c055254613b1fe0959d6e46d33bae9e7a436fc9` | outside main | 6 / 0 | 2 | Keep. Historical assurance topic or evidence. Retain unique commits until reviewed or explicitly preserved elsewhere. |
| `codex/assurance-recovery` | `fcbf442fc11a3d2b0cddf5961410d44acd84ee68` | outside main | 44 / 0 | 2 | Keep. AH-6.2/6.3 recovery review. |
| `codex/assurance-release-tests` | `4c0a71f037164f4aba1820426a9ee5fc72c5ebcb` | outside main | 27 / 0 | 2 | Keep. Historical assurance topic or evidence. Retain unique commits until reviewed or explicitly preserved elsewhere. |
| `codex/assurance-review-2026-12-23` | `7341550f57a567def436bbe105d65e82f38f0544` | outside main | 44 / 0 | 6 | Keep. Independent review records and setup links; active evidence. |
| `codex/assurance-runner` | `f24200f50c28684b641bfbf71e65fa6b5076ffa6` | outside main | 5 / 0 | 2 | Keep. Historical assurance topic or evidence. Retain unique commits until reviewed or explicitly preserved elsewhere. |
| `codex/assurance-scoring` | `27b057f241e70bc1cc8c3f4d67548ba937a94466` | outside main | 6 / 0 | 2 | Keep. Historical assurance topic or evidence. Retain unique commits until reviewed or explicitly preserved elsewhere. |
| `codex/assurance-windows` | `d54763e8a8f459bb13cb81492f19e4419f223aba` | outside main | 7 / 0 | 2 | Keep. Historical assurance topic or evidence. Retain unique commits until reviewed or explicitly preserved elsewhere. |
| `codex/engineering-assurance-2026-12-22` | `508da913485a38ceb91cbcf68e88e2335056d265` | outside main | 5 / 0 | 3 | Keep. Ticket queue and branch dependency map; active coordinator record. |
| `codex/grouped-issues-2026-12-07` | `6f5b37018d77b317cc84bb6f2177d8621279f7bc` | ancestor | 0 / 210 | 0 | Candidate after owner checks. All commits retained by main. |
| `codex/upstream-investigation-2026-12-21` | `378cbc6de7a6dab55a5c7557bc57bfa53f41877a` | outside main | 1 / 211 | 1 | Keep. Separate upstream investigation backlog, no other remote tip retains it. |
| `docs/restore-invocation-header` | `165449ef289738d16ab820372d0de903a5fe3868` | ancestor | 0 / 6 | 0 | Candidate after owner checks. All commits retained by main. |
| `feat/audit-score-ceiling` | `e5cbde904305ac340f7460b9162665454d59dd61` | ancestor | 0 / 1 | 0 | Candidate after owner checks. All commits retained by main. |
| `feat/skill-source-updates` | `67fc3426bc8efb708af899788f988a4cd5580e82` | ancestor | 0 / 4 | 0 | Candidate after owner checks. All commits retained by main. |
| `gate0/0.1-pin-baseline` | `64abcb4ae88b1f4c6ee9da2ad1716ca240242db6` | ancestor | 0 / 202 | 0 | Candidate after owner checks. All commits retained by main. |
| `gate0/0.2-architecture-intent` | `84122bae787cb067bbf195622d313d9f870e5251` | ancestor | 0 / 195 | 0 | Candidate after owner checks. All commits retained by main. |
| `gate0/0.3-engineering-history` | `1526122dd7fc2a4f5478e28cc85ee8b05deb0a77` | ancestor | 0 / 194 | 0 | Candidate after owner checks. All commits retained by main. |
| `gate0/0.4-code-enforcement` | `dc23d8f49bf1ac7dcf405d19b404d6f51711c023` | ancestor | 0 / 193 | 0 | Candidate after owner checks. All commits retained by main. |
| `gate0/0.5-standards-harness-md` | `9d538e7f09a0a16bcb33084e8d66cfd888b4213a` | ancestor | 0 / 170 | 0 | Candidate after owner checks. All commits retained by main. |
| `gate0/0.6-reconcile-44` | `84fa6151636a38f5688180658f76a47ad2fdb0ab` | ancestor | 0 / 163 | 0 | Candidate after owner checks. All commits retained by main. |
| `gate0/close-0.7-benchmark` | `bfcac4b0a3bf8021b3f5dbd7321c79cbf9dbd7a5` | ancestor | 0 / 17 | 0 | Candidate after owner checks. All commits retained by main. |
| `gate1/G1-A-impl-fixture-portability` | `e1dea19d05d2d2ac22e61970fef443ee48f1402a` | ancestor | 0 / 158 | 0 | Candidate after owner checks. All commits retained by main. |
| `gate1/G1-A-impl-portable-bash-guards` | `ac083f3129864555c3e86ba3eb88aa785d13b70f` | ancestor | 0 / 155 | 0 | Candidate after owner checks. All commits retained by main. |
| `gate1/G1-A-impl-run-lane-platform-split` | `0024b981e63fcda2cb5ce18505495486d61490d9` | ancestor | 0 / 153 | 0 | Candidate after owner checks. All commits retained by main. |
| `gate1/G1-B-impl-model-invocation-fork` | `7a6ec6891ccb72f2c663b7fbddd8c1727715afa3` | ancestor | 0 / 110 | 0 | Candidate after owner checks. All commits retained by main. |
| `gate1/G1-B-impl-routing-dangling-name-rule` | `290207d75382184391157cd71f7257cd5b22e216` | ancestor | 0 / 145 | 0 | Candidate after owner checks. All commits retained by main. |
| `gate1/G1-D-impl-content-lint` | `ec30c1359c6aaa56e8637ed80c487454c80b73aa` | ancestor | 0 / 139 | 0 | Candidate after owner checks. All commits retained by main. |
| `gate1/G1-D-impl-gate-test-pins` | `c9f6d1a0e279c4bb912209533daeb095536a12fd` | ancestor | 0 / 133 | 0 | Candidate after owner checks. All commits retained by main. |
| `gate1/G1-D-impl-workflow-guard-test` | `5c16e1a47364ba9442da14b40c6796786d2a3735` | ancestor | 0 / 122 | 0 | Candidate after owner checks. All commits retained by main. |
| `gate1/G1-E-impl-gate-scope` | `3deed9f1b211270405bd2afd43235b39a0ce3703` | ancestor | 0 / 136 | 0 | Candidate after owner checks. All commits retained by main. |
| `gate1/G1-E-impl-host-notes` | `2f2d8adc6e6ae955cbe099eb5431fdc7e65dcdc8` | ancestor | 0 / 136 | 0 | Candidate after owner checks. All commits retained by main. |
| `gate1/G1-F-impl-skill-enforcement-guide` | `eb14aba90d8e116f6cde7c866be7fd5a9df935ae` | ancestor | 0 / 106 | 0 | Candidate after owner checks. All commits retained by main. |
| `gate1/final-acceptance-worktree-guidance` | `45a9749848cb9f37476bf7531800ad1481c168aa` | ancestor | 0 / 90 | 0 | Candidate after owner checks. All commits retained by main. |
| `gate1/final-allow-system-homes` | `b3c98e6ccda63c5aa3b9e748a06a4f7490bd1d92` | ancestor | 0 / 92 | 0 | Candidate after owner checks. All commits retained by main. |
| `gate1/final-harness-missing-skill-source` | `ca1597b03c8dc6caf9a57e81953077316fa3087e` | ancestor | 0 / 99 | 0 | Candidate after owner checks. All commits retained by main. |
| `gate1/final-header-removal-guard` | `624e94e759eb47242d1fc13ed78ebab5ef76104f` | ancestor | 0 / 96 | 0 | Candidate after owner checks. All commits retained by main. |
| `gate1/final-review-doc-fixes` | `b51a502a3d28f76d0f972e0577f9a343fa1e6cb6` | ancestor | 0 / 101 | 0 | Candidate after owner checks. All commits retained by main. |
| `gate1/final-routing-remedy-order` | `053be228adce2a27bebd3a9201280898cdc36413` | ancestor | 0 / 85 | 0 | Candidate after owner checks. All commits retained by main. |
| `gate1/reconcile-remaining-tickets` | `ced4bf34a9540f05db9f87227c8921b653cce47e` | ancestor | 0 / 69 | 0 | Candidate after owner checks. All commits retained by main. |
| `gate1/scratch-cleanup-closed-tickets` | `2d42ce3e1440d70bb9e1c3cf620d8c48eb416870` | ancestor | 0 / 155 | 0 | Candidate after owner checks. All commits retained by main. |
| `gate2/acceptance-dirty-error-names-path` | `67b723a621370da4a9387a0402fe909cf5b3fbef` | ancestor | 0 / 48 | 0 | Candidate after owner checks. All commits retained by main. |
| `gate2/document-timeout-and-cost` | `2ce6e4410c5d5b9553775b5040c81af422a510eb` | ancestor | 0 / 55 | 0 | Candidate after owner checks. All commits retained by main. |
| `gate2/end-of-work-cleanup` | `b3c6a9dcb346ee736511eda9f77664f5db9f8237` | ancestor | 0 / 63 | 0 | Candidate after owner checks. All commits retained by main. |
| `gate2/keep-delegate-receipts` | `d4337fec518136bc572f8bfee1f1cd7ccc927882` | ancestor | 0 / 37 | 0 | Candidate after owner checks. All commits retained by main. |
| `gate2/ticket-updates` | `044be783ae155cf99e1f2211c5594900b57fec90` | ancestor | 0 / 45 | 0 | Candidate after owner checks. All commits retained by main. |
| `gate3/close-tickets` | `5fd3c25df0901bed283c24e23ce02a605984fd4c` | ancestor | 0 / 9 | 0 | Candidate after owner checks. All commits retained by main. |
| `gate3/final-wording` | `f2424bef13ee5a67600dda438c2fa40245704842` | ancestor | 0 / 14 | 0 | Candidate after owner checks. All commits retained by main. |
| `gate3/hold-abandoned-units` | `c7f3bde8df2e7dddbbb41b94eafa3f86542fdf08` | ancestor | 0 / 31 | 0 | Candidate after owner checks. All commits retained by main. |
| `gate3/lightweight-protection` | `e4a058176f19e2038c361b320193815adbe7db6c` | ancestor | 0 / 20 | 0 | Candidate after owner checks. All commits retained by main. |
| `gate3/safer-delegate-clone` | `59c8750d1698b0cc2d668930346362ec7a183d8a` | ancestor | 0 / 34 | 0 | Candidate after owner checks. All commits retained by main. |
| `gate3/ticket-updates` | `4a96222763af6dd28d17b8c541a396fca0953667` | ancestor | 0 / 24 | 0 | Candidate after owner checks. All commits retained by main. |
| `investigation/decision-assisted-sdlc-execution` | `0c36c9d9ef6e328efc58b405c06f352aa34663bf` | ancestor | 0 / 5 | 0 | Candidate after owner checks. All commits retained by main. |
| `main` | `69d9cebf0c8a07da43e85e85c8d4a04f90cd831b` | equal | 0 / 0 | 0 | Keep. Default branch and base. |
| `safety/agent-worktree-layout` | `90e39e15659084326001ef3649f89832fd981db3` | ancestor | 0 / 39 | 0 | Candidate after owner checks. All commits retained by main. |
| `safety/destructive-command-guard` | `79372ebb411acf1144567b8b9dca4250b77cb17b` | ancestor | 0 / 59 | 0 | Candidate after owner checks. All commits retained by main. |
