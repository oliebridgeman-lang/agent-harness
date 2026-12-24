# Recovery review setup

## Snapshot

Review `codex/assurance-recovery` at `df03ef57e3849da370fa8fa542c246d3194d2bab`.
Its base is `06f7ca81ecbc1abc9a761e1f4204ebc4ea264d33`.
The recovery code at `7f7f432` is also the dependency of the separate 6.5 topic.
The final commit adds review notes. No merge is approved.

## Recreate

Keep this setup note open outside the checkout before switching revisions. The pinned revision is the implementation under review. The documentation head contains this note and the README link, and may be a later commit. Run checks on the pinned implementation in a clean checkout.

Use a fresh full-history clone. The following commands use a disposable directory name.

```sh
git clone --branch codex/assurance-recovery https://github.com/oliebridgeman-lang/agent-harness.git recovery-review
cd recovery-review
git switch --detach df03ef57e3849da370fa8fa542c246d3194d2bab
git rev-parse --is-shallow-repository
git rev-parse HEAD
git merge-base --is-ancestor 06f7ca81ecbc1abc9a761e1f4204ebc4ea264d33 HEAD
git status --short
```

Expect `false`, the pinned SHA, ancestor exit 0 and a clean status.
Use Python 3.10 or newer and Git. Windows evidence used Python 3.13.15,
Git 2.55.0.windows.3, Git Bash and Node 24.19.0. Node is needed for wider checks.
Read `AGENTS.md`, `skills/harness/references/orchestration-store.md` and
`skills/harness/references/queue-recovery.md` before reviewing the helper.

## Inputs and execution

The helper, tests and reference documents are committed. The test creates its own
temporary store, checkpoint, evidence and fake forge. No authenticated `gh`,
real repository state, credentials or live forge are needed. Keep any manually
created fixture store isolated and disposable. Do not point it at a real store.
The handover is on the separate `codex/assurance-review-2026-12-23` branch in
`REVIEW-HANDOVER.md`.
Keep notes and reports outside the clean review clone.

From the clone root, run the complete focused suites offline.

```sh
python -m unittest scripts.tests.test_recovery scripts.tests.test_orch -v
```

For broader validation, run `python scripts/check.py` and
`python -m unittest discover -s scripts/tests -v` in the same isolated environment.
Use the native runner described in `docs/portability.md` for a separate full receipt.

## Evidence and remaining work

Retain the exact SHA, tool versions, commands, exit codes, counts and skips.
Focused probes passed before transfer. Repeat the complete suites and arrange
independent review. Check missing or altered evidence, changed verdicts and
reviewer policy, unrelated reviews, explicit re-recording and supersession.
Authenticated claims must survive evidence gaps. Unverified scoped claims must
hold until explicitly recorded with verified evidence. Preserve original events.
Use only the fake forge for these checks. Hold any failed or blocked claim.
Full-suite validation and owner sign-off remain outstanding.
