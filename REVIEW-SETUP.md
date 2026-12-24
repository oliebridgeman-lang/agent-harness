# AH-6.8 review setup

## Checkout

Keep this setup note open outside the checkout before switching revisions. The pinned revision is the implementation under review. The documentation head contains this note and the README link, and may be a later commit. Run checks on the pinned implementation in a clean checkout.

Review `codex/assurance-6-8` at `52b34af42587c68437b3a844e9ef4ccd64f6a2fb`, based on `06f7ca81ecbc1abc9a761e1f4204ebc4ea264d33`.
Keep this topic separate from other assurance branches. The integration branch
was at the base when handed over. No merge or live provider call is approved.

Clone with full history, then pin the reviewed revision.

```sh
git clone --branch codex/assurance-6-8 https://github.com/oliebridgeman-lang/agent-harness.git ah-6-8-review
cd ah-6-8-review
git checkout --detach 52b34af42587c68437b3a844e9ef4ccd64f6a2fb
git rev-parse --is-shallow-repository
git rev-parse HEAD
git merge-base --is-ancestor 06f7ca81ecbc1abc9a761e1f4204ebc4ea264d33 HEAD
git diff --stat 06f7ca81ecbc1abc9a761e1f4204ebc4ea264d33 HEAD
git status --short
```

Expect false for shallow history, the pinned SHA, ancestor exit 0 and a clean status.

The previous environment used Windows, Python 3.13.15, Git
2.55.0.windows.3, Git Bash and Node 24.19.0. Python 3.10+ is supported.
Record the actual platform and tool versions for your review.

## Inputs and offline use

The checked-in adapter, preflight runner, references and tests are in
`skills/harness/scripts/`, `skills/harness/references/` and `scripts/tests/`.
`test_escalation.py` builds synthetic policy, snapshot, sharing policy and a
temporary check, using a counting fake transport and in-memory checkpoints.
`test_preflight.py` and `test_preflight_trust.py` cover local check boundaries.
These fixtures are not production trust anchors.

The host supplies `HostInputs` with policy and snapshot bytes and independent
SHA-256 pins, the current checkout path and a tuple of permitted check IDs.
The snapshot records repository, head, base, tree, environment, dependencies
and changes. The host must observe these freshly at each boundary, including
relevant untracked inputs. For review it also supplies separately pinned
sharing bytes with exact goal, question, case IDs, checks, snippets and limits.
Production transport, isolation, durable checkpoint storage and serialization
across processes are host responsibilities. Restore the trusted ledger and
prior usage; keep unknown measurements unknown. Never derive trust from the
candidate file's own hash.

Use the synthetic tests below in a disposable offline checkout. The CLI has
no provider transport. For host integration, use `Session.run` with an offline
counting transport and a checkpoint callback as shown in the tests.

## Verify and review

From the repository root, run the focused checks on this revision.

```sh
python -B -m unittest scripts.tests.test_escalation scripts.tests.test_preflight scripts.tests.test_preflight_trust -v
python -B scripts/check.py
python -B -m unittest discover -s scripts/tests -v
```

Keep the full-suite result separate from the focused result. On Windows, independent focused verification passed 31 tests in 39.538s. The validator passed 53 skills and the maintenance index. The counting fake received zero calls for bad pins, denied checks, invented cases, missing evidence and tested sensitive strings. One permitted packet was 604 UTF-8 bytes with two distinct diagnostics. Restored replay was denied.

Full Windows discovery ran 526 tests in 969.019s and failed with 71 failures, 35 errors and 31 skips. Many local Git clone and push helpers failed against sandbox temporary paths with exit 128, and Git Bash fixtures exited 3221225794. Repeat in an approved offline environment with native Git fixture access before treating the full suite as passing. Investigate any failures that remain. Linux and macOS verification and final review remain open.

Restore the trusted version 2 ledger and previous usage across sessions. The host must review all approved disclosure fields and enforce transport timeouts, reply limits and no retries. Pattern checks provide limited protection against accidental disclosure. Production host isolation remains unverified.

Check zero transport calls for local answers, failed checks, missing permission
or evidence and stale inputs. Require exactly one bounded call for a permitted
unresolved question, durable pending and final checkpoints, and no retry after
an uncertain outcome. Verify proposals never execute, changed inputs withhold
results, and post-repair runs the full suite even for an empty diff. Keep live
comparisons and provider access paused pending owner review.
