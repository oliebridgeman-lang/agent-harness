# Portability conventions

## Shared and local boundaries

Shared assets describe reusable behavior. Project repositories provide their own domain terminology, build commands, code standards, environment configuration, and permission rules.

For example, a shared review skill can describe a review process; a project's instructions identify its test command and coding conventions. Do not hard-code those project details into the shared skill.

Local scratch files can live in ignored `local/` or `work/` directories. Credentials belong in the environment or an appropriate credential store. Git ignore rules are convenience filters, not a secret scanner.

## Distribution

The Skills CLI handles agent-specific installation paths. Install only selected skills from this repository, using the commands in [installation.md](installation.md). It copies each discovered skill directory to its installed location; maintenance directories remain in the source repository. The harness's top-level scripts are maintenance tools and are not distributed through skill installation. Runtime scripts required by a skill belong inside that skill directory.

If a future tool needs a custom adapter:

- Make its target tool, destination, and scope explicit.
- Prefer project-local installation for the first integration.
- Support inspecting proposed changes before writing and preserve existing destination files.
- Track what was installed so updates and removal affect only harness-managed files.
- Keep tool-specific paths and configuration in the adapter, leaving skill content portable.
- Package only `skills/<name>/`. Exclude `registry/`, `reviews/`, and the harness's own `AGENTS.md` from project installations.
- Verify the target tool's current discovery and instruction rules before implementing an adapter.

Work on customized skills in this source repository. Installed copies are updated through the CLI and should not be treated as the source of truth.

## Version selection

Use `main` for personally selected current skills and immutable release tags for reproducible project installations. Commit the CLI-generated `skills-lock.json` and installed project skill files with the consuming project. Follow [versioning.md](versioning.md) for release and update decisions.

Personal and work clones may use different selections. Shared assets should not depend on employer-private content; work-only instructions should remain in an approved work repository.

## Running the Python assurance checks

From the repository root, use the same command on Windows, macOS and Linux.
Use the host's Python 3 executable (`python` or `python3`). The runner detects
the host and runs `scripts/check.py` and the normal `scripts/tests` discovery.
Each discovered module runs in its own Python process so a fixture cannot
change the environment of later modules. Test IDs and assertions remain those
of `unittest` discovery.

```text
python scripts/run_tests.py --report <new-receipt.json>
python scripts/run_tests.py --module test_acceptance --timeout 1800
python scripts/run_tests.py --verify-report <new-receipt.json>
```

Choose a separate receipt outside the checkout for each OS and revision. The
runner refuses to overwrite a file. A full claim requires a clean checkout,
Git, Node, the lockfile, successful validation and complete test discovery.
The receipt records the revision, cleanliness, tool versions, lockfile digest,
commands, exit status, module counts and individual test outcomes. It omits
raw subprocess output and environment values. Run a failing test directly with
`python -m unittest discover -s scripts/tests -p test_acceptance.py -v` for
diagnostics. Receipts are local evidence and have no signature.

`--module` runs a bounded smoke check by module name. It never establishes a
full claim. `--timeout` limits each command or module process. Verification
checks a full receipt against the current clean checkout, tool versions and
discovered IDs without rerunning the tests. A failed, blocked, stale, targeted
or incomplete receipt cannot verify. The timeout stops the direct process.
It does not establish containment of descendant processes.

Outcomes are `passed`, `failed`, `blocked` and `unsupported`. A known
platform-specific skip records the unavailable capability and does not
establish support for that check. Other skips, missing imports, missing tests,
fixture problems and missing tools block the claim. Unexpected failures remain
failures. A passing full Python receipt covers the checks applicable on that
host only. Unverified hosts have no support claim. The separate pinned Skills
CLI installation and integration checks still require `npm ci --ignore-scripts`
and `npm run test:skills` in the approved temporary environment.

### Run on each host

Use a clean checkout of the same revision on each host. Put Python 3.10 or
newer, Git, Node 22.20 or newer, and npm on `PATH`. Check their versions with
`python --version` or `python3 --version`, `git --version`,
`node --version`, and `npm --version`. Keep each report outside the
checkout and retain its exit status.

In PowerShell on Windows, run the following from the repository root.

```powershell
$reportDir = Join-Path ([IO.Path]::GetTempPath()) ("harness-assurance-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $reportDir | Out-Null
$report = Join-Path $reportDir "windows.json"
python scripts/run_tests.py --report $report > $null
$runExit = $LASTEXITCODE
python scripts/run_tests.py --verify-report $report
Write-Output "Run exit: $runExit"
```

On Linux and macOS, run the following in a shell from the repository root.

```sh
report_dir="$(mktemp -d "${TMPDIR:-/tmp}/harness-assurance.XXXXXXXX")"
report="$report_dir/$(uname -s).json"
python3 scripts/run_tests.py --report "$report" > /dev/null
run_exit=$?
python3 scripts/run_tests.py --verify-report "$report"
printf 'Run exit: %s\n' "$run_exit"
```

The runner also prints the report if you omit the output redirection. Report
verification returns a nonzero exit when the full claim is unavailable.
Keep reports separate by OS, revision, and test volume. Do not combine
targeted reports into a verified full receipt.

For the separate Skills CLI check, run `npm ci --ignore-scripts` and
`npm run test:skills` when project-local dependency installation is
authorized. The installation can require network access. Run it in an
approved environment with the pinned lockfile.

### Check filesystem capabilities

The tests create disposable fixtures under Python's temporary directory.
Check the selected location with
`python -c "import tempfile; print(tempfile.gettempdir())"` or use
`python3` on Linux and macOS. To test another existing volume, set
`TMPDIR` for the test process to a writable directory on that volume.
On Windows, `fsutil file queryCaseSensitiveInfo <directory>` reports the
directory's case-sensitive attribute when available. Check the fixture
directory's behavior through the tests as well.

The alias test requires a case-insensitive directory. The distinct-worktree
test requires a case-sensitive directory. File and directory symlinks require
the host's existing symlink permissions. Junctions and hardlinks have separate
capabilities. Record each skip as blocked when its capability is unavailable.
The current runner treats either complementary case test's skip as blocked,
so a single temporary directory cannot establish both results.

To inspect the path tests on any host, run
`python -m unittest discover -s scripts/tests -p test_acceptance.py -v`
or use `python3` on Linux and macOS. A zero unittest exit can include skips.
On Windows, Git's submodule helper can fail with `0xC0000022` in a
restricted environment. Record that failure separately and, if authorized,
repeat the local fixture in a native terminal. The runner stops only the
direct process on timeout, so use an isolated environment for process-lifetime
checks.

## Operating system support

This table covers the main skill scripts whose behaviour or test evidence differs by operating system. "Run" means a run is recorded on this fork. "Not run" means none is recorded. "Unknown" means the behaviour has not been established. GitHub Actions has not run on this fork.

| Script | Linux | macOS | Windows |
|---|---|---|---|
| `acceptance.mjs` ([acceptance record](../skills/harness/references/acceptance-record.md)) | Not run on this fork. | An earlier run passed. The current revision is unverified. | At `4c3b96c7`, 40 passed and four skipped. The host lacked a case-sensitive volume and symlink privileges. Two POSIX-specific cases did not run. |
| `run_lane.py` ([isolated lanes](../skills/harness/references/isolated-lanes.md)) | Not run on this fork. The only supported system. | Returns `unsupported`. Only the refusal tests run. | Not run. The code returns `unsupported`. |
| `audit.py` adapter ([audit registration](../skills/harness/references/audit-registration.md)) | Not run on this fork. The code kills the process group. | The code kills the process group. The test that proves it is Linux-only and is skipped. | Not run. The code kills only the direct process. |
| control-cli ([PTY recipe](../skills/control-cli/SKILL.md)) | Not run on this fork. | Run: `scripts/tests/test_control_cli.py` passes outside the Claude Code sandbox. Inside it, the test fails with `out of pty devices`. | Unknown. The test is skipped. |
| Statechart ([skill](../skills/statechart/SKILL.md)) | Not run on this fork. The [README](../README.md) test instructions name Linux. | Run, per the fork notes in the [README](../README.md). | Launch command documented. Not run. |
