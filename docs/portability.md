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

## Operating system support

This table covers the main skill scripts whose behaviour or test evidence differs by operating system. "Run" means a run is recorded on this fork. "Not run" means none is recorded. "Unknown" means the behaviour has not been established. GitHub Actions has not run on this fork.

| Script | Linux | macOS | Windows |
|---|---|---|---|
| `acceptance.mjs` ([acceptance record](../skills/harness/references/acceptance-record.md)) | Not run on this fork. | Run: `scripts/tests/test_acceptance.py` passes. | Unknown |
| `run_lane.py` ([isolated lanes](../skills/harness/references/isolated-lanes.md)) | Not run on this fork. The only supported system. | Returns `unsupported`. Only the refusal tests run. | Not run. The code returns `unsupported`. |
| `audit.py` adapter ([audit registration](../skills/harness/references/audit-registration.md)) | Not run on this fork. The code kills the process group. | The code kills the process group. The test that proves it is Linux-only and is skipped. | Not run. The code kills only the direct process. |
| control-cli ([PTY recipe](../skills/control-cli/SKILL.md)) | Not run on this fork. | Run: `scripts/tests/test_control_cli.py` passes outside the Claude Code sandbox. Inside it, the test fails with `out of pty devices` ([agent bounds](../skills/harness/references/agent-bounds.md)). | Unknown. The test is skipped. |
| Statechart ([skill](../skills/statechart/SKILL.md)) | Not run on this fork. The [README](../README.md) test instructions name Linux. | Run, per the fork notes in the [README](../README.md). | Launch command documented. Not run. |
