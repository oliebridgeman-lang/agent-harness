# Acceptance record reference

The acceptance checker captures an owner's project gates before a full independent review starts. It requires Node 22.20+, Git, and the declared tools. It has no third-party dependencies.

## Commands

The existing Markdown command remains a structural check. Acceptance commands use a committed JSON manifest.

```sh
node <Harness-package>/scripts/check-plan.mjs <plan.md>
node <Harness-package>/scripts/check-plan.mjs acceptance declare acceptance.json
node <Harness-package>/scripts/check-plan.mjs acceptance run acceptance.json
node <Harness-package>/scripts/check-plan.mjs acceptance check acceptance.json
```

`declare` validates the manifest and snapshots its actual clean committed head. It does not assert readiness. Declaration precedes implementation or measurement. Git history proves commit ancestry, not when a person first experimented.

`run` executes every declared gate and returns a readiness report. `check` validates the latest run without executing gates. Both resolve the actual current Git head. A report has `ready`, `head`, `problems`, `runId`, `repoRoot`, and `store` fields. Declaration reports also include the canonical `repoRoot`.

An exit code of `0` means declaration succeeded or readiness passed. An exit code of `1` means readiness failed. Invalid arguments, unreadable inputs, invalid declarations, and an occupied owner lock exit with code `2`. Errors have no stack trace.

## Manifest

One committed manifest contains every scoped outcome, scenario, gate, and accumulated finding. `repoRoot` explicitly identifies the actual Git repository root. Relative `repoRoot` paths resolve against the manifest's directory. The manifest must be a tracked file within that root. Unknown fields, duplicate JSON keys, duplicate IDs, and dangling references fail validation.

This example declares an owner check and the adjacent identity case.

```json
{
	"version": 1,
	"repoRoot": ".",
	"outcomes": [
		{"id": "identities", "description": "Retain both owner identities", "scenarioIds": ["owner", "adjacent"]}
	],
	"scenarios": [
		{"id": "owner", "setup": "Open an owner's retained item", "pass": "The item retains its owner", "verification": {"gateIds": ["focus"]}},
		{"id": "adjacent", "setup": "Open an adjacent item with a different identity", "pass": "The second item retains its own identity", "verification": {"gateIds": ["edge"]}}
	],
	"gates": [
		{"id": "focus", "argv": ["node", "checks/owner.mjs"], "timeoutMs": 30000, "predicate": {"exitCode": 0}, "artifacts": []},
		{"id": "edge", "argv": ["node", "checks/adjacent.mjs"], "timeoutMs": 30000, "predicate": {"exitCode": 0, "jsonEquals": {"retained": true}}, "artifacts": []}
	],
	"findings": []
}
```

IDs use lowercase letters, digits, and hyphens. Outcomes require a description and at least one `scenarioIds` reference. Every scenario requires concrete `setup` and `pass` prose. Its `verification` contains either a nonempty `gateIds` array or `nonapplicable`.

A nonapplicability reason has at least four words that explain why the scenario needs no executable check. Reasons that claim missing or unavailable tools, unfinished work, or inconclusive results fail validation. Reviewers still judge applicability and scenario completeness.

Every declared gate is required, even when no scenario references it. Gates contain an `argv` command array, `timeoutMs`, `predicate`, and `artifacts`. `cwd` optionally names a directory within the repository. Symlinks resolve to their actual directory. The executable name is nonempty. Remaining arguments preserve their exact strings, including repeated and empty values. Commands use no implicit shell. A project can explicitly name a shell in `argv`.

`timeoutMs` is an integer from `1` through `3600000`. A command timeout, nonzero exit, unavailable tool, output above the runner's 8 MiB capture limit, or missing artifact fails readiness. `predicate.exitCode` must be `0`. Optional `predicate.jsonEquals` compares each named top-level stdout JSON property against a literal value. Objects and arrays compare by value. Extra stdout properties are allowed.

When a gate times out or exceeds the output limit, the runner force-kills only the direct process. Processes that the gate started can survive, and the killed gate cannot run its own cleanup. This was observed on macOS. The same is expected on Linux and Windows but has not been run there. A gate that starts a server or browser must stop it on every exit path and enforce its own deadline, shorter than `timeoutMs`. If a gate exits `0` while a background process still holds its output, the runner waits until that process exits or `timeoutMs` is reached. Reaching `timeoutMs` fails the gate.

`artifacts` lists files the gate must create. Give the command and its declaration the same output path, such as `{run}/checkout-screen.png`. Each run gets a new directory. Each output must be absent immediately before its gate and must be a regular file there when the command returns. The runner captures outputs before the post-measurement probe. It reserves its own receipt and log filenames.

Pass existing fixtures and reference files as command arguments. For a gate that used to write evidence to a fixed or project-ignored path, change its output argument and artifact declaration to use `{run}/<file>`, commit the updated manifest, and declare it again. Rerun any existing gate with artifacts once after upgrading the runner. The runner also exposes `HARNESS_ACCEPTANCE_RUN_DIR` and `HARNESS_ACCEPTANCE_REPO_ROOT` to each command. Untracked source files and tracked changes fail readiness.

For private environment state and owned process deadlines, use the opt-in [isolated lane launcher](isolated-lanes.md) as a gate command and capture its lifecycle receipt as an artifact.

## Environment and project rules

A gate's optional `environment` contains `probeArgv` and a nonempty `required` JSON object. The probe must exit with code `0` and emit a JSON object. Every required property compares literally. The probe runs before the gate. A contradictory setup prevents the gate from starting.

Measurement gates set `measurement` to `true` and require an environment probe. The runner probes before and after each measurement. Both observations must match. Every command, including each probe, requires the same clean actual head before and after execution.

Acceptance checks the parent repository and its initialized submodules recursively. A tracked edit or untracked source file in a submodule fails readiness even when the parent normally hides submodule changes.

A failure reading `actual worktree is dirty` can come from a delegate worktree left inside the repository, such as under `.claude/worktrees/` on some hosts. Do not make the check pass by adding an ignore or exclude entry. That also hides later delegate worktrees from the check. First preserve the delegate's work: commit or merge it. A copy in a temporary folder does not preserve it. If you cannot, report it to the owner and leave the worktree in place. Remove a preserved worktree per [worktree cleanup](../playbooks/worktree-cleanup.md).

The optional `projectRules` object has no default rules. A project can provide either or both of these inputs.

```json
{
	"changedFileLimit": {"base": "origin/main", "maximum": 5},
	"canonicalSource": {"gateIds": ["measurement"], "properties": {"source": "https://example.invalid/canonical", "mode": "production"}}
}
```

The changed-file rule resolves `base` to a commit at declaration. Each run computes its merge base with actual HEAD and counts NUL-delimited changed paths. The example's `5` is a project choice. A changed base reference invalidates evidence and requires a fresh declaration and run.

The canonical rule adds required environment properties for its named measurement gates. Those gates need `measurement` and an environment probe. Contradictions between canonical properties and `environment.required` fail declaration. No URL, revision, execution mode, or size limit is universal Harness policy.

Project probes report the measurement source. Harness captures their execution and values. It cannot authenticate that a project probe describes the real system. Independent review must verify consequential source claims.

## Finding history

Each review finding extends the same `findings` array. A finding contains these fields.

| Field | Meaning |
| --- | --- |
| `id` | Stable finding ID. |
| `class` | Shared defect class. |
| `premise` | Current proposed explanation. |
| `focusedScenarioId` | Current executable focused check. |
| `affectedScenarioIds` | Every known affected case, checked at current HEAD. |
| `coverageReason` | Why the affected inventory covers the class. |
| `failedAttempts` | Append-only records with `head`, `premise`, `gateId`, and `reproRunId`. |
| `investigations` | Append-only records with `premise`, `gateId`, `evidenceScenarioIds`, and `conclusion`. |

A `reproRunId` refers to a retained run from this repository and manifest. The failed attempt's head must match that run. The named gate must have executed and failed. Its command identity, declaration binding, stdout, stderr, and captured artifacts are rechecked. A prose claim or missing-tool failure does not establish historical repro evidence.

The next declaration compares the full prior declaration chain. It rejects removed findings, changed defect classes, removed affected cases, rewritten failed attempts, and removed or rewritten investigations. Changing the top-level premise preserves the premises stored in old attempts.

Two distinct failed heads under the same recorded premise and gate require Attack the Premise evidence before readiness can pass. The count spans all findings in the consolidated manifest. Repeated references to one failed head count once. An investigation names that premise and gate, executable evidence scenarios, and a conclusion. All its evidence scenarios and each finding's focused and affected cases require passing current-head gates.

The checker requires the evidence and preserves its history. Reviewers judge whether the defect inventory, investigation, and conclusion are adequate.

## Store and freshness

The default store is under the actual worktree's Git metadata directory. `--store <directory>` selects an explicit external directory. Source-tree stores fail, including ignored directories and symlinks into the source tree. Each store has a namespace derived from the real repository root and manifest path. One owner writes a namespace at a time.

Filesystem identity resolves valid path aliases. Separate worktrees retain separate namespaces, including when they share an explicit store. On case-sensitive volumes, directories differing only by case remain distinct.

The checker can reuse an older namespace when the supplied spelling identifies its original root and manifest. If it cannot establish that binding, use the original spelling to locate the old record or declare and run again. Preserve old records. If both old and current namespaces exist for the same spelling, the checker stops so their histories can be reconciled.

The store contains immutable full declaration snapshots, per-run evidence directories, and pointers to the active declaration and latest run. Declaration snapshot IDs are SHA-256 digests. Receipts and captured evidence have SHA-256 digests. Declared artifact files are copied into the run; current readiness also rechecks their original bytes. Historical repro checks use the retained copies.

Declarations bind a Git ancestor containing the exact manifest bytes. Receipts bind that declaration, manifest digest, actual HEAD, exact commands, captured outputs, artifact paths, and observed environment. A rebase or amend requires a new run. Changed declaration or evidence bytes invalidate readiness.

The runner publishes the latest-run pointer before any commands. A failed or interrupted new run cannot reuse an earlier pass. A complete run publishes its receipt and digest last. Before reporting readiness, the checker rereads the active declaration and latest-run pointers. If either changed while it checked the evidence, it reports the overlap and asks the caller to retry. An interrupted writer may leave `owner.lock`. Removal requires confirmation that its recorded process has stopped. After clearing the stopped owner's lock, retry the interrupted declaration. The runner verifies any existing snapshot before publishing its pointer.

The store is owner-controlled evidence, not adversarial attestation. Deleting the whole store loses its history. Preserve the store and use one owner for the acceptance record.

Passing preflight permits a full independent review to start. It never replaces the independent verdict, applicable live proof, or current-head CI required for merge.

## Behavioral fix proof

For a behavioral claim, add an optional gate that runs `scripts/regression_proof.py` from the trusted Harness package. The gate runs one pinned assertion set against the negative control and the fixed source, twice each. It requires the named assertion to fail with the exact reviewed reason on the control and every case to pass on the fix. Adjacent cases must also pass on the control. It records the actual commands, commit IDs, case outcomes and captured output in the receipt. It does not run the full suite on both revisions.

The [late-verdict policy](../../../scripts/fixtures/regression_proof/late_verdict.json) and [assertions](../../../scripts/fixtures/regression_proof/late_verdict.py) are a worked example. After an independent reviewer has approved the policy and assertion digest, run from the repository root, using an output path outside the checkout:

```sh
python scripts/regression_proof.py run --policy scripts/fixtures/regression_proof/late_verdict.json --policy-sha256 6cf1cf45bbda1cee7af79a2f3d01f0d5193327bf598e83a61f32a129d82f6e11 --receipt <external-receipt.json>
```

The policy hash is an input to the trusted runner. Obtain it from the independent review record, not from an unreviewed proposed policy. The hash covers text with CRLF converted to LF. Changing the policy, its assertion, the expected failure or the required case inventory requires independent review and a new run. The assertion hash uses the same line-ending rule. The fixed source must match both the pinned commit and the current checkout, and the fixed commit must be an ancestor of the current head. The base and fixed commits must be available locally.

An acceptance manifest can declare this gate and reference it from the claimed scenario's `verification.gateIds`.

```json
{
  "id": "late-verdict-proof",
  "argv": ["python", "scripts/regression_proof.py", "run", "--policy", "scripts/fixtures/regression_proof/late_verdict.json", "--policy-sha256", "6cf1cf45bbda1cee7af79a2f3d01f0d5193327bf598e83a61f32a129d82f6e11", "--receipt", "{run}/late-verdict-proof.json"],
  "timeoutMs": 120000,
  "predicate": {"exitCode": 0, "jsonEquals": {"decision": "PASS"}},
  "artifacts": ["{run}/late-verdict-proof.json"]
}
```

Use the project's approved Python executable and the actual trusted package path when they differ. `PASS` exits 0, an observed invalid proof exits 1, and missing or inconclusive evidence exits 2. The acceptance runner treats either nonzero result as not ready. Keep receipts in the external acceptance store because commands and output may contain local paths or sensitive data.

For a new feature, use `mode: "feature"` and pin a distinct `mutant` commit that breaks the declared behavior. Pin the base and fixed commits as well. The same focus must fail for the reviewed reason on both base and mutant, with adjacent cases passing, and all cases must pass on the fix. A missing API or lifecycle error alone supplies no proof. Review the assertion to ensure it tests the declared behavior on the base. Failures must originate in the named test method.

For `surface: "cli"`, the focus must call `subject.run_cli([...])` exactly once. The policy must include `cli` with `arguments` and distinct `fixed` and `negative` objects, plus a `base` object for feature mode. Each object contains the reviewed `exitCode`, `stdout` and `stderr`. The runner compares actual observations with those values even if the assertion ignores the return. A required `ui` surface holds because this runner has no UI driver. Use a separately approved actual-surface gate for that proof. The example uses `surface: "unit"`.

The helper executes the pinned Python source as a single module in a temporary directory. It is intended for trusted, self-contained code and assertions. It does not supply project dependencies, authenticate reviewers or sandbox the code. Missing tools, skipped cases, inconsistent repeats and unavailable commits hold. The temporary fixture can use `REGRESSION_STATE_DIR` to detect alternating behavior. Two consistent attempts provide limited evidence and cannot rule out intermittent failure.

To recheck a retained receipt, use `check` with the same policy and `--receipt-sha256 <trusted-receipt-sha256>`. The receipt hash covers its exact bytes and must come from the trusted acceptance record. The helper verifies the hash and repeats the proof. Changing an artifact or expectation invalidates the old result. This local receipt is owner-controlled evidence and does not establish independent review or permission to land.
