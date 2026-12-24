# Host assurance review setup

## Snapshot

Review `codex/assurance-6-7` at `a57f963e966ea0403cec2d2638c25fe3ce356d30`.
Its base is `06f7ca81ecbc1abc9a761e1f4204ebc4ea264d33`.
This topic changes documentation in `README.md` and `docs/portability.md`.
The runner and tests come from the base. No OS settings were changed.

## Recreate

Keep this setup note open outside the checkout before switching revisions. The pinned revision is the implementation under review. The documentation head contains this note and the README link, and may be a later commit. Run checks on the pinned implementation in a clean checkout.

Use a fresh full-history clone.

```sh
git clone --branch codex/assurance-6-7 https://github.com/oliebridgeman-lang/agent-harness.git host-review
cd host-review
git switch --detach a57f963e966ea0403cec2d2638c25fe3ce356d30
git rev-parse --is-shallow-repository
git rev-parse HEAD
git merge-base --is-ancestor 06f7ca81ecbc1abc9a761e1f4204ebc4ea264d33 HEAD
git status --short
```

Expect `false`, the pinned SHA, ancestor exit 0 and a clean status.
Read `AGENTS.md`, `docs/portability.md` and `scripts/run_tests.py`.
Windows evidence used Python 3.13.15, Git 2.55.0.windows.3, Git Bash and
Node 24.19.0. The documented runner requires Python 3.10+, Git and Node 22.20+.
The scripts and lockfile are committed. Receipts and disposable fixtures are local.
The separate handover is `REVIEW-HANDOVER.md` on
`codex/assurance-review-2026-12-23`. The documentation head may be later than the reviewed implementation.
Keep reports and notes outside the clean clone.

## Run on Windows

From the clone root, use an isolated environment without live forge access.
The runner writes a new report and refuses to overwrite an existing one.

```powershell
$reportDir = Join-Path ([IO.Path]::GetTempPath()) ("host-review-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $reportDir | Out-Null
$report = Join-Path $reportDir "windows.json"
python scripts/run_tests.py --report $report > $null
$runExit = $LASTEXITCODE
python scripts/run_tests.py --verify-report $report
$verifyExit = $LASTEXITCODE
Write-Output "Run: $runExit; verify: $verifyExit"
```

Also record `python scripts/check.py` and
`python -m unittest discover -s scripts/tests -v` with their exits.
Preserve each report with its SHA, tool versions, lockfile digest and counts.
The earlier `9d78fee` run had 480 passed, zero failed, four blocked and
24 unsupported. Both runner and verification exited 1. Repeat on this SHA.

## Four blocked Windows checks

```text
test_acceptance.AcceptanceTests.test_case_distinct_worktrees_do_not_share_evidence
test_acceptance.AcceptanceTests.test_valid_symlink_working_directory
test_review_upstream.EvidenceTests.test_symlink_local_evidence_is_rejected_not_followed
test_worktree_audit.WorktreeAuditTests.test_symlinked_repository_and_receipt_paths_match_and_report_canonical_paths
```

Rerun the first on an existing case-sensitive filesystem and the other three
where symlinks are already permitted. Create a disposable directory on each
eligible volume. Set `TMPDIR` to that directory for the test process, then restore
the previous value. Confirm Python actually uses it with
`python -c "import tempfile; print(tempfile.gettempdir())"`.
From the root, use discovery to import the matching modules. Check that each
command actually runs one test and retain the skip reason.

```sh
python -B -m unittest discover -s scripts/tests -p test_acceptance.py -k test_case_distinct_worktrees_do_not_share_evidence -v
python -B -m unittest discover -s scripts/tests -p test_acceptance.py -k test_valid_symlink_working_directory -v
python -B -m unittest discover -s scripts/tests -p test_review_upstream.py -k test_symlink_local_evidence_is_rejected_not_followed -v
python -B -m unittest discover -s scripts/tests -p test_worktree_audit.py -k test_symlinked_repository_and_receipt_paths_match_and_report_canonical_paths -v
```
Retain each attempt and its skips. Use a fresh report for a full rerun on each host.
Do not change machine settings or combine targeted passes into a full receipt.

## Next steps

Four capabilities remain blocked on the recorded Windows host. A zero unittest
exit can include skips. Investigate failures and preserve the distinction between
blocked and unsupported checks. Linux and macOS are deferred and unverified.
When separately authorized, repeat the same collection on each host and retain
separate receipts. Process timeout stops the direct process only, so use an
isolated fixture for process-lifetime checks. No release or merge is approved.
