# AH-6.5 review setup

Incomplete. Read `AGENTS.md` first. The ticket in the pinned snapshot may be
outdated. Read [AH-6.5 on the ticket branch](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/engineering-assurance-2026-12-22/.scratch/issues/tickets/6/6.5.md)
and its [current queue](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/engineering-assurance-2026-12-22/.scratch/issues/ASSURANCE.md).
Start with the native failure and finish the offline landing guard.

## Recreate

- Branch `codex/assurance-6-5`, checkpoint `509d35553fa10258375b708b791d0eb1bbb9af12`.
- Base `7f7f432b945cdc12a44d0e3d9b234e429734f609` contains recovery work.
- Reference host uses Windows, Python 3.13.15, Git 2.55.0.windows.3,
  Git Bash and Node 24.19.0. Python scripts use the standard library.
- Local receipts, host policy, authority pins, credentials and installed
  dependencies are absent from Git. Tests create disposable fixtures.
  No npm installation is needed.

This guide and the README link were added after the implementation checkpoint.
Keep this guide open outside the new clone before switching to the checkpoint.
From a terminal, clone with full history, then enter the clone and detach at
the implementation revision.

```sh
git clone --branch codex/assurance-6-5 https://github.com/oliebridgeman-lang/agent-harness.git agent-harness-6-5
cd agent-harness-6-5
git switch --detach 509d35553fa10258375b708b791d0eb1bbb9af12
git rev-parse HEAD
git rev-parse --is-shallow-repository
git merge-base --is-ancestor 7f7f432b945cdc12a44d0e3d9b234e429734f609 HEAD
git status --short --branch
python --version
git --version
node --version
```

Expect the checkpoint above, `false` for shallow, and ancestor exit code 0.
Check `bash --version` in Git Bash. For fixes, create a separate branch with
`git switch -c review-6-5` from the detached checkpoint.

## Offline work and verification

Use a disposable, network-disconnected host without credentials. From the
repository root, run the fake-forge tests and then the full checks.

```sh
python -m unittest discover -s scripts/tests -p "test_pr*.py" -v
python -m unittest discover -s scripts/tests -p "test_pr_publish.py" -v
python scripts/check.py
python -m unittest discover -s scripts/tests -v
```

Sandbox Git exited 128 and the native run failed before interruption.
Capture the first traceback and test ID. Check Git Bash and temporary storage.
Re-run the named test using its actual name, for example
`python -m unittest discover -s scripts/tests -p "test_pr_publish.py" -k test_standalone_merge_uses_same_guarded_api -v`.
Discovery adds `scripts/tests` to the import path for `pr_landing_fixture`.
Separate fixture failures from guard defects.

For full host evidence on the exact clean revision, follow
[the native runner](docs/portability.md#running-the-python-assurance-checks).
Use a new receipt outside the checkout and record failures and skips separately.

Complete negative mutations, receipt and journal tests, ledger integration and
documentation. Verify dry run and every missing, stale or invalid input cause
zero writes. Check changed head/base, unmerged predecessors and protected queue
requirements. Permit one fake submission only with valid authority. Replay
pending, timed-out and uncertain requests without resubmission. Hold unsafe
native stacks when atomic enforcement is unavailable.

Close after all acceptance criteria pass, the full discovery result is
recorded, and an independent reviewer checks the evidence and limitations.
Keep failures and skips explicit. No merges, live operations, credentials,
repository or machine settings changes, or live merge tests.
