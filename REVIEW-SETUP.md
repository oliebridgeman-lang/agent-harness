# AH-6.5 review setup

Read `AGENTS.md` and the current [AH-6.5 ticket](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/engineering-assurance-2026-12-22/.scratch/issues/tickets/6/6.5.md).
The [queue](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/engineering-assurance-2026-12-22/.scratch/issues/ASSURANCE.md) gives the shared acceptance rules.

## Recreate the implementation

Keep this guide open outside the disposable clone.
After the coordinator publishes the topic, clone its full history and check out the implementation revision below.

```sh
git clone --branch codex/assurance-6-5 https://github.com/oliebridgeman-lang/agent-harness.git agent-harness-6-5
cd agent-harness-6-5
git switch --detach 338887056f51dcddffb0436601a1ec2ef298ea24
git rev-parse HEAD
git rev-parse --is-shallow-repository
git merge-base --is-ancestor 69862c57baae3b201ea73b2bc9f327f67004379b HEAD
git status --short --branch
python --version
git --version
node --version
```

Expect the pinned SHA, `false` for shallow, ancestor exit 0 and a clean checkout.
Use a separate branch in the disposable clone if fixes are needed.
The reference environment is Windows with Python 3.13, Git for Windows and Node 24.
No npm installation is needed for these focused checks.

## Offline verification

Use a disposable host without credentials or network access.
The tests create local Git repositories and use a fake GitHub transport.

```sh
python -m unittest discover -s scripts/tests -p test_landing_guard.py -v
python -m unittest discover -s scripts/tests -p test_pr_publish.py -v
python -m unittest discover -s scripts/tests -p test_pr_receipt.py -v
python -m unittest discover -s scripts/tests -p test_orch.py -v
python scripts/check.py
```

If Git fails to start with `0xC0000022`, use the approved local test environment that can run Git for Windows.
Local Git pushes intermittently returned exit 128 during fixture preparation on the reference host.
The fixture now seeds disposable objects and refs directly, and still exercises publication pushes.
The test helper reports Git stderr on failure.
Capture the failing test ID and stderr if a failure recurs.

The publication tests check dry-run eligibility, a single authorized fake request, evidence denials, head and base changes, native stacks, and journal replay.
They consume the real ledger decision against fake forge responses.
The acceptance checker is a pinned stand-in in the public-command fixture.
The test does not establish live GitHub API behavior or actual repository protection.

## Review the trust boundary

Read [the publication contract](skills/harness/references/pr-publication.md).
The trusted host must protect the launcher, installed code, pins, evidence and persistent journal.
It must verify the target branch's merge-group checks, lack of bypass for the acting identity and native-stack exclusion before issuing authority.
Without those guarantees, automatic landing remains on hold.
The helper cannot prevent another client from merging.

No live API, merge, settings or credential tests are part of this review.
For full host evidence on the exact clean revision, follow [the native runner](docs/portability.md#running-the-python-assurance-checks).
Use a new receipt outside the checkout and record failures and skips separately.
Windows, macOS and Linux full-suite evidence and independent review remain separate requirements.
