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

## Operating system support

This table covers the main skill scripts whose behaviour or test evidence differs by operating system. "Run" means a run is recorded on this fork. "Not run" means none is recorded. "Unknown" means the behaviour has not been established. GitHub Actions has not run on this fork.

| Script | Linux | macOS | Windows |
|---|---|---|---|
| `acceptance.mjs` ([acceptance record](../skills/harness/references/acceptance-record.md)) | Not run on this fork. | An earlier run passed. The current revision is unverified. | At `4c3b96c7`, 40 passed and four skipped. The host lacked a case-sensitive volume and symlink privileges. Two POSIX-specific cases did not run. |
| `run_lane.py` ([isolated lanes](../skills/harness/references/isolated-lanes.md)) | Not run on this fork. The only supported system. | Returns `unsupported`. Only the refusal tests run. | Not run. The code returns `unsupported`. |
| `audit.py` adapter ([audit registration](../skills/harness/references/audit-registration.md)) | Not run on this fork. The code kills the process group. | The code kills the process group. The test that proves it is Linux-only and is skipped. | Not run. The code kills only the direct process. |
| control-cli ([PTY recipe](../skills/control-cli/SKILL.md)) | Not run on this fork. | Run: `scripts/tests/test_control_cli.py` passes outside the Claude Code sandbox. Inside it, the test fails with `out of pty devices`. | Unknown. The test is skipped. |
| Statechart ([skill](../skills/statechart/SKILL.md)) | Not run on this fork. The [README](../README.md) test instructions name Linux. | Run, per the fork notes in the [README](../README.md). | Launch command documented. Not run. |
