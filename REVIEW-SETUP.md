# AH-6.6 review setup

Read `AGENTS.md` first. The ticket in the pinned snapshot may be outdated.
Read [AH-6.6 on the ticket branch](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/engineering-assurance-2026-12-22/.scratch/issues/tickets/6/6.6.md)
and its [current queue](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/engineering-assurance-2026-12-22/.scratch/issues/ASSURANCE.md).
Review the behavioral proof and resolve native discovery results.

## Recreate

- Branch `codex/assurance-6-6`, checkpoint `61a87f3c0461cefd67c2a5eac157aa544f6252d2`.
- Base `06f7ca81ecbc1abc9a761e1f4204ebc4ea264d33`. The pinned late-verdict
  fixture also needs historical revision `4bf5d42880bbe2ea2a85f14b20c8d2049af81069`.
- Reference host uses Windows, Python 3.13.15, Git 2.55.0.windows.3,
  Git Bash and Node 24.19.0. Python scripts use the standard library.
- Local receipts, credentials and installed dependencies are absent from Git.
  Tests create disposable repositories and stores. Node runs the actual
  acceptance checker in the integration test.

This guide and the README link were added after the implementation checkpoint.
Keep this guide open outside the new clone before switching to the checkpoint.
Clone with full history, then enter the clone and detach at the implementation
revision.

```sh
git clone --branch codex/assurance-6-6 https://github.com/oliebridgeman-lang/agent-harness.git agent-harness-6-6
cd agent-harness-6-6
git switch --detach 61a87f3c0461cefd67c2a5eac157aa544f6252d2
git rev-parse HEAD
git rev-parse --is-shallow-repository
git cat-file -e 4bf5d42880bbe2ea2a85f14b20c8d2049af81069^{commit}
git merge-base --is-ancestor 06f7ca81ecbc1abc9a761e1f4204ebc4ea264d33 HEAD
git status --short --branch
python --version
git --version
node --version
```

Expect the checkpoint above, `false` for shallow, and both Git checks to exit 0.
Check `bash --version` in Git Bash. For fixes, create a separate branch with
`git switch -c review-6-6` from the detached checkpoint.

## Offline work and verification

Use a disposable, network-disconnected host without credentials. Run from the
repository root with local Git history and temporary fixtures.

```sh
python -m unittest scripts.tests.test_regression_proof -v
python -m unittest discover -s scripts/tests -p "test_regression_proof.py" -v
python scripts/check.py
python -m unittest discover -s scripts/tests -v
```

The earlier focused run had ten passes and one skipped integration case.
Restricted discovery reported 71 failures and 35 errors. Reproduce natively,
classify tracebacks and check Git Bash, Node, temporary storage and both pins.
Re-run a named test with
`python -m unittest scripts.tests.test_regression_proof.ClassName.test_NAME -v`
using the actual class and test. Preserve skips and both attempts.

For full host evidence on the exact clean revision, follow
[the native runner](docs/portability.md#running-the-python-assurance-checks).
Use a new receipt outside the checkout and record failures and skips separately.

Verify the same pinned assertion fails for the expected reason on the base
and passes on the fix. Verify feature claims also fail on the base and mutant,
with adjacent cases passing. Check that setup and teardown failures cannot prove
the named test and CLI outputs and exit codes match the reviewed policy. Verify
wrong failure, zero tests, missing tools, altered evidence and changed expectations.
Check alternating attempts remain recorded as HOLD and required surfaces are exercised.
Review the policy digest and source pins independently before trusting the proof.

Close after all acceptance criteria pass, native discovery and its failures are
accounted for, and independent review confirms the proof. Keep unverified
surfaces explicit. Keep topics separate. No merges, live operations, credentials,
repository or machine settings changes.
