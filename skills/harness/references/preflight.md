# Preflight reference

`preflight.py` requires Python 3.10 or later. It selects and runs declared local checks before an agent is started. It produces a scope-specific report. A PASS grants no review, merge or execution authority. This report is separate from the [acceptance record](acceptance-record.md) and its owner readiness report.

## Trust boundary

The host supplies the policy, its expected SHA-256, the current snapshot and explicit check permissions. Obtain the policy pin and snapshot pin from a trusted source outside the candidate change. Computing a pin from an untrusted file does not establish trust. The host must independently collect the repository identity, base, head, worktree content, environment, dependency digests and complete change list. If the host cannot establish any of these facts, hold the action.

The policy pins check commands and check files. The runner never reads a command from the snapshot, searches `PATH`, loads package scripts or uses a shell. It supports direct repository Python scripts only. Both `@python` and an absolute path to the current interpreter run in isolated mode with bytecode writes disabled. An absolute path also requires `toolSha256`. The interpreter must reside outside the repository. The child environment contains only `SystemRoot` when present.

Module invocations, package commands and other executables hold. A pinned executable alone cannot establish which project checks a package command will run. Review the pinned script and pin every file that defines its check behavior, including any configuration or helper code it uses. A script that delegates its result to unpinned code or configuration cannot establish trusted coverage. The runner verifies declared files and the direct entry point. It cannot discover arbitrary dependencies or prove what a Python script does.

The host must approve the actual check behavior and provide any needed process, filesystem and network isolation. Checks can execute project code, read configuration or start other processes. The runner cannot sandbox them or guarantee they have no side effects. A timeout or output limit stops the direct process only. Use a host sandbox when checks are not trusted to stay within scope. No model or network transport is provided.

## Command

```sh
python <Harness-package>/scripts/preflight.py \
  --policy <trusted-policy.json> --policy-sha256 <trusted-policy-digest> \
  --snapshot <trusted-snapshot.json> --snapshot-sha256 <trusted-snapshot-digest> \
  --repo <checkout> --allow-check unit
```

The command writes JSON to standard output. Exit codes are `0` for PASS, `1` for FAIL, `2` for HOLD and `3` for REVIEW. Invalid arguments also exit with code `2`. The report includes bounded output excerpts. Keep it local and treat all output as untrusted, potentially private data.

## Policy

This example declares one check and maps a directory to it. Use actual project commands and pin their check files where applicable. The `full` array must include every declared check or be empty when no full suite is approved.

```json
{
  "version": 1,
  "scope": "project checks",
  "checks": [
    {
      "id": "unit",
      "argv": ["@python", "checks/unit.py"],
      "timeoutMs": 30000,
      "failCodes": [1],
      "platforms": ["linux", "darwin", "win32"],
      "requires": ["lock"]
    }
  ],
  "paths": [{"path": "src/", "checkIds": ["unit"]}],
  "shared": ["package-lock.json"],
  "full": ["unit"],
  "questions": [],
  "files": {"checks/unit.py": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"}
}
```

Checks run in declaration order. A path ending in `/` matches a directory prefix. Other paths match exactly. Overlapping mappings contribute all their checks. Shared or unmapped paths, additions, deletions and type changes select the full suite. A rename counts as a deletion and an addition. An empty change list or unavailable full suite cannot pass.

Each check declares its supported platforms and required dependency evidence names. A missing permission, tool, dependency, platform or pinned file holds execution. `failCodes` identifies the exit codes that mean an observed check failure. Other nonzero codes, timeouts and output limits hold the check. Select codes for each tool explicitly.

`files` maps repository-relative paths to SHA-256 digests of check code or configuration that must remain fixed. The first argument after either supported interpreter form must be a `.py` path in `files`. Updating a pinned file requires a new trusted policy. `questions` can contain records with `id`, `paths` and `question`. A question matches an exact path, a directory prefix or `*`. Green checks with a matching question return REVIEW.

## Snapshot and report

The host supplies a snapshot in this shape. The values below are illustrative. Revisions contain 40 or 64 lowercase hexadecimal characters. Tree, environment and dependency identities are SHA-256 digests.

```json
{
  "version": 1,
  "repository": "owner/project",
  "head": "1111111111111111111111111111111111111111",
  "base": "2222222222222222222222222222222222222222",
  "tree": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "environment": "cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc",
  "dependencies": {"lock": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"},
  "changes": [{"status": "M", "path": "src/item.py"}]
}
```

Paths use repository-relative `/` separators. Change statuses are `M`, `A`, `D`, `T` or `R`. A rename uses `{"status":"R","from":"old/path","to":"new/path"}`. The host must include uncommitted and untracked inputs in the tree identity and change list when they affect the checks. The environment identity must cover relevant tool and execution settings. Dependency identities must describe the actual dependencies used.

The report includes `status`, `scope`, `binding`, `paths`, `selectionReasons`, ordered `checkIds`, `checks`, `questions` and `reasons`. Each executed check records its ID, status, exit code, and stdout and stderr digests, byte counts and excerpts. A check failure takes precedence over a later hold. A blocking result retains any matching semantic questions. Only PASS covers the declared checks. Reports contain no timestamps or run IDs.

## Python interface

`preflight(policy_raw, policy_sha256, snapshot, allowed_checks, repo_root, *, runner=...)` returns the same report as the command. `policy_raw` is bytes, `snapshot` is a parsed object and `allowed_checks` is a list of check IDs. Tests can inject a runner accepting `(argv, cwd, timeout_ms)` and returning `CommandResult(exit_code, stdout, stderr, error)` with byte streams.

`binding_matches(report, policy_raw, policy_sha256, snapshot, allowed_checks, repo_root)` compares a report to freshly collected inputs without running checks. The binding includes the normalized changes, policy digest, repository and checkout identity, environment, dependencies, permissions and resolved tool identities. Reordering or duplicating identical changes has no effect. A changed head, base, tree, policy, environment or required dependency invalidates the binding.

`preflight` and `binding_matches` also accept `full_suite=True`. This selects the approved full suite even when the change list is empty. The binding includes the selection mode. An absent full suite holds. The command supports the same selection with `--full-suite`.

The binding is an input comparison. It does not authenticate a report, prove that the host collected truthful inputs, or authorize an action. A consumer must establish report provenance and recheck current evidence at its own action boundary. The host must also detect checkout changes during a run and discard the report when the snapshot no longer describes the checkout.

The [bounded review adapter](escalation.md) runs preflight itself and can ask one separately authorised question.
