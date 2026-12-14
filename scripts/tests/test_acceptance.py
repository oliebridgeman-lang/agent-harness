import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
import time
import unittest
import unittest.mock


SCRIPT = Path(__file__).resolve().parents[2] / "skills/harness/scripts/check-plan.mjs"
NODE = shutil.which("node")


@unittest.skipUnless(NODE and shutil.which("git"), "Node and Git are required")
class AcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "project"
        self.root.mkdir()
        self.git("init", "-q")
        self.git("config", "user.name", "Acceptance fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.manifest = {
            "version": 1,
            "repoRoot": ".",
            "outcomes": [{"id": "ownership", "description": "Preserve both owner identities",
                          "scenarioIds": ["owner", "adjacent"]}],
            "scenarios": [self.scenario("owner", "focus"), self.scenario("adjacent", "edge")],
            "gates": [self.gate("focus", "pass"), self.gate("edge", "pass")],
            "findings": [],
        }
        (self.root / "probe.mjs").write_text("""import fs from 'node:fs';
const mode = process.argv[2];
if (mode === 'fail') { console.error('adjacent identity was lost'); process.exit(1); }
if (mode === 'dirty') fs.writeFileSync('tracked.txt', 'changed');
if (mode === 'restore') fs.writeFileSync('tracked.txt', 'original');
if (mode === 'environment') console.log(fs.readFileSync('source.json', 'utf8'));
else if (mode === 'mutate-environment') {
  fs.writeFileSync('proof/source.json', JSON.stringify({source: 'preview'}));
  console.log(JSON.stringify({ok: true}));
} else if (mode === 'proof-environment') console.log(fs.readFileSync('proof/source.json', 'utf8'));
else if (mode === 'wait') setTimeout(() => console.log('{"ok":true}'), 3000);
else console.log(JSON.stringify({ok: true}));
""")
        (self.root / "tracked.txt").write_text("original")
        (self.root / ".gitignore").write_text("proof/\n")
        (self.root / "source.json").write_text('{"source":"canonical"}')
        self.save()
        self.commit("Declare owner outcomes")
        self.transcript = []

    @staticmethod
    def scenario(name, gate):
        return {"id": name, "setup": f"Open {name} identity beside its owner",
                "pass": "Both identities retain their own state", "verification": {"gateIds": [gate]}}

    @staticmethod
    def gate(name, mode):
        return {"id": name, "argv": [NODE, "probe.mjs", mode], "timeoutMs": 5000,
                "predicate": {"exitCode": 0, "jsonEquals": {"ok": True}}, "artifacts": []}

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.root), *args], check=True,
                              capture_output=True, text=True).stdout.strip()

    def save(self):
        (self.root / "acceptance.json").write_text(json.dumps(self.manifest, indent=2) + "\n")

    def commit(self, message="Update fixture"):
        self.git("add", ".")
        self.git("commit", "-qm", message)
        return self.git("rev-parse", "HEAD")

    def cli(self, action, code=0, *extra):
        result = subprocess.run([NODE, str(SCRIPT), "acceptance", action,
                                 str(self.root / "acceptance.json"), *extra],
                                capture_output=True, text=True)
        self.transcript.append(f"$ node check-plan.mjs acceptance {action} acceptance.json\n"
                               f"{result.stdout}{result.stderr}exit {result.returncode}\n")
        self.assertEqual(code, result.returncode, result.stdout + result.stderr)
        return json.loads(result.stdout) if result.stdout else result.stderr

    def declare(self):
        return self.cli("declare")

    def ready(self):
        self.declare()
        report = self.cli("run")
        self.assertTrue(report["ready"])
        self.assertEqual(self.git("rev-parse", "HEAD"), report["head"])
        return report

    def test_retry_declaration_after_snapshot_before_pointer(self):
        declared = self.declare()
        store = Path(declared["store"])
        identity = declared["declarationId"]
        pointer = store / "declaration.json"
        snapshot = store / "declarations" / f"{identity}.json"
        pointer.unlink()
        self.assertEqual(self.declare()["declarationId"], identity)
        self.assertTrue(self.cli("run")["ready"])

        pointer.unlink()
        snapshot.write_bytes(b"corrupt")
        self.assertIn("declaration hash mismatch", self.cli("declare", 2))
        self.assertFalse(pointer.exists())
        self.assertEqual(snapshot.read_bytes(), b"corrupt")

    def test_owner_workflow_red_red_green_before_review(self):
        adjacent = self.manifest["scenarios"].pop()
        self.save()
        self.commit()
        self.assertIn("adjacent", self.cli("declare", 2))
        self.manifest["scenarios"].append(adjacent)
        self.manifest["gates"][1]["measurement"] = True
        self.manifest["gates"][1]["environment"] = {
            "probeArgv": [NODE, "probe.mjs", "environment"], "required": {"source": "canonical"}}
        self.manifest["projectRules"] = {"canonicalSource": {
            "gateIds": ["edge"], "properties": {"source": "canonical"}}}
        (self.root / "source.json").write_text('{"source":"preview"}')
        self.save()
        self.commit()
        self.declare()
        self.assertIn("environment", " ".join(self.cli("run", 1)["problems"]))
        (self.root / "source.json").write_text('{"source":"canonical"}')
        self.commit("Correct canonical measurement setup")
        report = self.cli("run")
        self.assertTrue(report["ready"])
        self.assertTrue(self.cli("check")["ready"])
        self.transcript.append("Full independent review may now start. Its verdict remains required.\n")
        target = os.environ.get("HARNESS_ACCEPTANCE_TRANSCRIPT")
        if target:
            Path(target).write_text("\n".join(self.transcript))

    def test_absent_receipt_and_stale_actual_head(self):
        self.declare()
        self.assertIn("run", " ".join(self.cli("check", 1)["problems"]))
        self.cli("run")
        (self.root / "tracked.txt").write_text("next head")
        self.commit()
        self.assertIn("HEAD", " ".join(self.cli("check", 1)["problems"]))
        self.cli("run")

    def test_failed_and_unavailable_gates_invalidate_prior_pass(self):
        self.ready()
        for mode in ("fail", "unavailable"):
            with self.subTest(mode=mode):
                self.manifest["gates"][1]["argv"] = ([NODE, "probe.mjs", "fail"] if mode == "fail"
                                                    else ["missing-acceptance-tool"])
                self.save()
                self.commit()
                self.declare()
                report = self.cli("run", 1)
                self.assertFalse(report["ready"])
                self.assertFalse(self.cli("check", 1)["ready"])

    def test_dirty_command_cannot_be_repaired_by_later_command(self):
        self.manifest["gates"][0]["argv"][2] = "dirty"
        self.manifest["gates"][1]["argv"][2] = "restore"
        self.save()
        self.commit()
        self.declare()
        self.assertIn("dirty", " ".join(self.cli("run", 1)["problems"]))

    def add_nested_submodules(self, name="child"):
        leaf = Path(self.temp.name) / "leaf"
        middle = Path(self.temp.name) / "middle"
        for repo in (leaf, middle):
            self.git("clone", str(self.root), str(repo))
        for repo, source in ((middle, leaf), (self.root, middle)):
            self.git("-C", str(repo), "-c", "protocol.file.allow=always", "submodule", "add", str(source), name)
            self.git("-C", str(repo), "config", "-f", ".gitmodules", f"submodule.{name}.ignore", "all")
            self.git("-C", str(repo), "add", ".gitmodules")
            self.git("-C", str(repo), "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                     "commit", "-qm", "Add submodule")
        self.git("-c", "protocol.file.allow=always", "submodule", "update", "--init", "--recursive")

    def test_ignored_submodule_edits_invalidate_a_passing_run(self):
        self.add_nested_submodules()
        self.ready()
        for path in (self.root / "child/tracked.txt", self.root / "child/child/tracked.txt"):
            with self.subTest(path=path):
                path.write_text("changed")
                problems = " ".join(self.cli("check", 1)["problems"])
                self.assertIn("actual worktree is dirty", problems)
                self.assertIn("the Harness package's references/acceptance-record.md", problems)
                if path.parent.name == "child" and path.parent.parent.name == "child":
                    self.assertIn("inside a submodule: ", problems)
                    self.assertIn("child/child", problems)
                else:
                    self.assertIn("dirty: M child.", problems)
                path.write_text("original")
        self.assertTrue(self.cli("check")["ready"])

    def test_submodule_paths_with_spaces_and_quotes_are_named_in_the_dirty_error(self):
        name = "sp ace's" if os.name == "nt" else "sp ace's \"q\""
        self.add_nested_submodules(name)
        self.ready()
        (self.root / name / name / "tracked.txt").write_text("changed")
        problems = " ".join(self.cli("check", 1)["problems"])
        self.assertIn(f"{name}/{name}", problems)

    @unittest.skipIf(os.name == "nt", "the git shim is a POSIX shell script")
    def test_clean_submodules_stay_ready_when_git_translates_foreach_output(self):
        self.add_nested_submodules()
        real_git = shutil.which("git")
        shim = Path(self.temp.name) / "shim"
        shim.mkdir()
        script = shim / "git"
        script.write_text(f"""#!/bin/sh
for arg in "$@"; do
  if [ "$arg" = foreach ]; then
    "{real_git}" "$@" | sed "s/^Entering /Betrete /"
    exit 0
  fi
done
exec "{real_git}" "$@"
""")
        script.chmod(0o755)
        with unittest.mock.patch.dict(os.environ, {"PATH": f"{shim}{os.pathsep}{os.environ['PATH']}"}):
            self.assertTrue(self.ready()["ready"])
            self.assertTrue(self.cli("check")["ready"])
            (self.root / "child/child/tracked.txt").write_text("changed")
            self.assertIn("child/child", " ".join(self.cli("check", 1)["problems"]))
            (self.root / "child/child/tracked.txt").write_text("original")

    def test_inherited_git_variables_do_not_change_submodule_readiness(self):
        self.add_nested_submodules()
        self.ready()
        git_dir = str(self.root / ".git")
        cases = {
            "git-dir-and-work-tree": {"GIT_DIR": git_dir, "GIT_WORK_TREE": str(self.root)},
            "git-dir": {"GIT_DIR": git_dir},
            "git-index-file": {"GIT_INDEX_FILE": str(self.root / ".git" / "index")},
        }
        leaf = self.root / "child/child/tracked.txt"
        for label, env in cases.items():
            with self.subTest(label=label), unittest.mock.patch.dict(os.environ, env):
                self.assertTrue(self.cli("check")["ready"])
                leaf.write_text("changed")
                try:
                    if "GIT_WORK_TREE" in env:
                        problems = " ".join(self.cli("check", 1)["problems"])
                        self.assertIn("child/child", problems)
                finally:
                    leaf.write_text("original")

    @unittest.skipIf(os.name == "nt", "Windows cannot create a path ending in a space")
    def test_clean_submodule_path_ending_in_a_space_stays_ready(self):
        self.add_nested_submodules("trail ")
        self.assertTrue(self.ready()["ready"])
        self.assertTrue(self.cli("check")["ready"])
        (self.root / "trail " / "trail " / "tracked.txt").write_text("changed")
        self.assertIn("trail /trail ", " ".join(self.cli("check", 1)["problems"]))

    def test_dirty_worktree_error_names_paths_and_remedy(self):
        self.ready()
        for name in ("a.txt", "b.txt", "c.txt", "d.txt", "e.txt"):
            (self.root / name).write_text("stray")
        problems = " ".join(self.cli("check", 1)["problems"])
        self.assertIn("actual worktree is dirty: ?? a.txt, ?? b.txt, ?? c.txt (and 2 more).", problems)
        self.assertNotIn("d.txt", problems)
        self.assertIn("the Harness package's references/acceptance-record.md", problems)
        self.assertIn("Do not add ignore or exclude entries", problems)

    def test_dirty_error_names_nested_untracked_delegate_worktree(self):
        self.ready()
        self.git("worktree", "add", "-q", "-b", "agent-x", ".claude/worktrees/agent-x")
        problems = " ".join(self.cli("check", 1)["problems"])
        self.assertIn("actual worktree is dirty: ?? .claude/worktrees/agent-x/.", problems)
        self.assertIn("preserve its work, then remove it", problems)

    def test_dirty_run_error_reaches_stdout_problems_with_path(self):
        self.ready()
        (self.root / "stray.txt").write_text("stray")
        self.assertIn("actual worktree is dirty: ?? stray.txt.", " ".join(self.cli("run", 1)["problems"]))

    def test_changed_evidence_and_changed_declaration(self):
        report = self.ready()
        receipt = Path(report["store"]) / "runs" / report["runId"] / "receipt.json"
        data = json.loads(receipt.read_text())
        Path(data["gates"][0]["stdout"]["path"]).write_text('{"ok":false}')
        self.assertIn("hash", " ".join(self.cli("check", 1)["problems"]))
        self.cli("run")
        declaration = Path(report["store"]) / "declarations" / (data["declarationId"] + ".json")
        declaration.write_text(declaration.read_text() + " ")
        self.assertIn("hash", " ".join(self.cli("check", 1)["problems"]))

    def test_changed_file_limit_and_base_drift(self):
        base = self.git("rev-parse", "HEAD")
        self.git("branch", "rule-base", base)
        self.manifest["projectRules"] = {"changedFileLimit": {"base": "rule-base", "maximum": 1}}
        self.save()
        self.commit()
        self.ready()
        (self.root / "second\npath.txt").write_text("another path")
        self.commit()
        self.assertIn("changed-file", " ".join(self.cli("run", 1)["problems"]))
        self.git("branch", "-f", "rule-base", "HEAD")
        self.assertIn("base", " ".join(self.cli("check", 1)["problems"]))

    def test_measurement_environment_rechecked_after_gate(self):
        proof = self.root / "proof"
        proof.mkdir()
        (proof / "source.json").write_text('{"source":"canonical"}')
        gate = self.manifest["gates"][1]
        gate["argv"][2] = "mutate-environment"
        gate["measurement"] = True
        gate["environment"] = {"probeArgv": [NODE, "probe.mjs", "proof-environment"],
                               "required": {"source": "canonical"}}
        self.save()
        self.commit()
        self.declare()
        self.assertIn("environment", " ".join(self.cli("run", 1)["problems"]))

    def test_history_survives_premise_change_and_requires_investigation(self):
        gate = self.manifest["gates"][0]
        gate["argv"][2] = "fail"
        self.save()
        head = self.commit()
        self.declare()
        first = self.cli("run", 1)
        finding = {"id": "lost-owner", "class": "owner identity", "premise": "One shared key is safe",
                   "focusedScenarioId": "owner", "affectedScenarioIds": ["adjacent"],
                   "coverageReason": "Both owner and neighboring identity use the shared key",
                   "failedAttempts": [{"head": head, "premise": "One shared key is safe",
                                       "gateId": "focus", "reproRunId": first["runId"]}],
                   "investigations": []}
        self.manifest["findings"].append(finding)
        self.save()
        second_head = self.commit()
        self.declare()
        second = self.cli("run", 1)
        finding["failedAttempts"].append({"head": second_head, "premise": "One shared key is safe",
                                          "gateId": "focus", "reproRunId": second["runId"]})
        finding["premise"] = "Separate keys are needed"
        gate["argv"][2] = "pass"
        self.save()
        self.commit()
        self.declare()
        self.assertIn("Attack the Premise", " ".join(self.cli("run", 1)["problems"]))
        preserved = copy.deepcopy(finding)
        for change in ("finding", "attempt"):
            with self.subTest(change=change):
                self.manifest["findings"] = [] if change == "finding" else [copy.deepcopy(preserved)]
                if change == "attempt":
                    self.manifest["findings"][0]["failedAttempts"].pop(0)
                self.save()
                self.commit()
                self.assertIn("history", self.cli("declare", 2))
        self.manifest["findings"] = [preserved]
        preserved["investigations"].append({"premise": "One shared key is safe", "gateId": "focus",
                                            "evidenceScenarioIds": ["owner", "adjacent"],
                                            "conclusion": "Two separate keys retain both identities"})
        self.save()
        self.commit()
        self.declare()
        self.assertTrue(self.cli("run")["ready"])
        Path(first["store"], "runs", first["runId"], "focus", "command-stdout.txt").unlink()
        self.assertIn("evidence", " ".join(self.cli("check", 1)["problems"]))

    def test_timeout_and_partial_run_do_not_reuse_pass(self):
        report = self.ready()
        gate = self.manifest["gates"][1]
        gate["argv"][2] = "wait"
        gate["timeoutMs"] = 20
        self.save()
        self.commit()
        self.declare()
        failed = self.cli("run", 1)
        self.assertIn("command", " ".join(failed["problems"]))
        Path(failed["store"], "runs", failed["runId"], "receipt.json").unlink()
        self.assertIn("run", " ".join(self.cli("check", 1)["problems"]))

    def test_overlapping_check_rejects_superseded_evidence(self):
        self.manifest["gates"][0]["argv"] = [NODE, "-e", "process.exit(process.env.FAIL_GATE === 'yes' ? 1 : 0)"]
        self.manifest["gates"][0]["predicate"] = {"exitCode": 0}
        self.save()
        self.commit()
        hook = Path(self.temp.name) / "overlap.cjs"
        hook.write_text("""const fs = require('node:fs');
const {spawnSync} = require('node:child_process');
const read = fs.readFileSync;
fs.readFileSync = function(file, ...args) {
    const bytes = read(file, ...args);
    if (file === process.env.PASS_EVIDENCE) {
        fs.readFileSync = read;
        const action = process.env.OVERLAP_ACTION;
        const writer = spawnSync(process.execPath, [process.argv[1], 'acceptance', action, process.argv[4]],
            {env: {...process.env, FAIL_GATE: 'yes'}, encoding: 'utf8'});
        require('node:assert/strict').equal(writer.status, action === 'run' ? 1 : 0, writer.stdout + writer.stderr);
    }
    return bytes;
};
""")
        for action in ("run", "declare"):
            with self.subTest(action=action):
                passed = self.ready()
                evidence = Path(passed["store"], "runs", passed["runId"], "focus", "command-stdout.txt")
                result = subprocess.run([NODE, "--require", str(hook), str(SCRIPT), "acceptance", "check",
                                         str(self.root / "acceptance.json")], capture_output=True, text=True,
                                        env={**os.environ, "PASS_EVIDENCE": str(evidence), "OVERLAP_ACTION": action},
                                        timeout=30)
                self.assertEqual(1, result.returncode, result.stdout + result.stderr)
                report = json.loads(result.stdout)
                self.assertFalse(report["ready"])
                self.assertIn("changed during check", " ".join(report["problems"]))

    def test_explicit_store_is_isolated_and_source_store_rejected(self):
        store = Path(self.temp.name) / "receipts"
        declared = self.cli("declare", 0, "--store", str(store))
        self.assertTrue(self.cli("run", 0, "--store", str(store))["ready"])
        self.assertEqual("", self.git("status", "--porcelain"))
        self.assertTrue(Path(declared["store"]).is_relative_to(store.resolve()))
        self.assertIn("outside", self.cli("declare", 2, "--store", str(self.root / "proof")))

    def test_duplicate_json_keys_and_malformed_input_are_rejected(self):
        for content in ('{"version":1,"version":1}', '{"version":'):
            with self.subTest(content=content):
                (self.root / "acceptance.json").write_text(content)
                result = self.cli("declare", 2)
                self.assertNotIn("Traceback", result)
                self.assertNotIn("at acceptanceCLI", result)
        self.assertIn("duplicate JSON key", self.transcript[0])

    def test_nonapplicability_never_excuses_unavailable_checks(self):
        for reason in ("The required browser tool is unavailable here",
                       "This verification remains unfinished until later",
                       "The check result is inconclusive on this host"):
            with self.subTest(reason=reason):
                self.manifest["scenarios"][1]["verification"] = {"nonapplicable": reason}
                self.save()
                self.commit()
                self.assertIn("nonapplicability", self.cli("declare", 2))
        self.manifest["scenarios"][1]["verification"] = {
            "nonapplicable": "This change only edits documentation and adds no executable behavior"}
        self.save()
        self.commit()
        self.assertTrue(self.ready()["ready"])

    def test_repeated_arguments_and_gate_names_do_not_collide(self):
        gate = self.manifest["gates"][0]
        gate["argv"] = [NODE, "probe.mjs", "pass", "pass"]
        gate["measurement"] = True
        gate["environment"] = {"probeArgv": [NODE, "probe.mjs", "environment", "environment"],
                               "required": {"source": "canonical"}}
        adjacent = self.manifest["gates"][1]
        adjacent["id"] = "focus-before"
        self.manifest["scenarios"][1]["verification"]["gateIds"] = ["focus-before"]
        self.save()
        self.commit()
        report = self.ready()
        self.assertTrue(self.cli("check")["ready"])
        run = Path(report["store"], "runs", report["runId"])
        self.assertEqual('{"source":"canonical"}\n', (run / "focus/before-stdout.txt").read_text())
        self.assertEqual('{"ok":true}\n', (run / "focus-before/command-stdout.txt").read_text())

    def test_empty_command_and_probe_arguments_are_preserved(self):
        gate = self.manifest["gates"][0]
        gate["argv"] = [NODE, "-e", "console.log(JSON.stringify({ok: process.argv[1] === ''}))", ""]
        gate["measurement"] = True
        gate["environment"] = {
            "probeArgv": [NODE, "-e", "console.log(JSON.stringify({source: process.argv[1] === '' ? 'canonical' : 'wrong'}))", ""],
            "required": {"source": "canonical"}}
        self.save()
        self.commit()
        self.assertTrue(self.ready()["ready"])
        self.assertTrue(self.cli("check")["ready"])

    def test_old_ignored_file_cannot_be_declared_as_generated_proof(self):
        proof = self.root / "proof/screen.txt"
        proof.parent.mkdir()
        proof.write_text("old screen")
        self.manifest["gates"][0]["artifacts"] = ["proof/screen.txt"]
        self.save()
        self.commit()
        self.assertIn("{run}", self.cli("declare", 2))
        self.assertEqual(proof.read_text(), "old screen")

    def test_gate_cannot_claim_a_previous_gates_output(self):
        self.manifest["gates"][0]["argv"] = [
            NODE, "-e", "require('fs').writeFileSync(process.argv[1], 'first'); console.log(JSON.stringify({ok:true}))",
            "{run}/first.txt"]
        self.manifest["gates"][1]["artifacts"] = ["{run}/first.txt"]
        self.save()
        self.commit()
        self.declare()
        self.assertIn("already exists", " ".join(self.cli("run", 1)["problems"]))
        self.assertFalse(self.cli("check", 1)["ready"])

    def test_post_measurement_probe_cannot_supply_missing_gate_artifact(self):
        gate = self.manifest["gates"][0]
        gate["artifacts"] = ["{run}/screen.txt"]
        gate["measurement"] = True
        gate["environment"] = {
            "probeArgv": [NODE, "-e", """
const fs = require('fs');
if (fs.existsSync(process.argv[1])) fs.writeFileSync(process.argv[2], 'after the command');
else fs.writeFileSync(process.argv[1], 'first probe');
console.log(JSON.stringify({source:'canonical'}));
""", "{run}/first-probe", "{run}/screen.txt"],
            "required": {"source": "canonical"}}
        self.save()
        self.commit()
        self.declare()
        report = self.cli("run", 1)
        self.assertIn("artifact evidence", " ".join(report["problems"]))
        self.assertEqual(Path(report["store"], "runs", report["runId"], "screen.txt").read_text(),
                         "after the command")

    def test_old_artifact_receipt_needs_one_fresh_run(self):
        gate = self.manifest["gates"][0]
        gate["argv"] = [NODE, "-e", "require('fs').writeFileSync(process.argv[1], 'proof')", "{run}/proof.txt"]
        gate["artifacts"] = ["{run}/proof.txt"]
        gate["predicate"] = {"exitCode": 0}
        self.save()
        self.commit()
        report = self.ready()
        store = Path(report["store"])
        run_dir = store / "runs" / report["runId"]
        receipt = run_dir / "receipt.json"
        data = json.loads(receipt.read_bytes())
        data["version"] = 1
        receipt.write_text(json.dumps(data))
        digest = hashlib.sha256(receipt.read_bytes()).hexdigest()
        (run_dir / "receipt.sha256").write_text(digest)
        (store / "run.json").write_text(json.dumps({"id": report["runId"], "receiptSha256": digest}))
        self.assertIn("rerun", " ".join(self.cli("check", 1)["problems"]))
        self.assertTrue(self.cli("run")["ready"])

    def test_artifact_bytes_and_command_predicate_are_checked(self):
        gate = self.manifest["gates"][0]
        gate["argv"] = [NODE, "-e", "require('fs').writeFileSync(process.argv[1], 'proof'); console.log('{\"ok\":true}')", "{run}/proof.txt"]
        gate["artifacts"] = ["{run}/proof.txt"]
        self.save()
        self.commit()
        report = self.ready()
        Path(report["store"], "runs", report["runId"], "proof.txt").write_text("changed proof")
        self.assertIn("artifact hash", " ".join(self.cli("check", 1)["problems"]))
        gate["predicate"]["jsonEquals"]["ok"] = False
        self.save()
        self.commit()
        self.declare()
        self.assertIn("predicate", " ".join(self.cli("run", 1)["problems"]))

    def test_wrong_environment_skips_measurement(self):
        proof = self.root / "proof"
        proof.mkdir()
        gate = self.manifest["gates"][1]
        gate["argv"] = [NODE, "-e", "require('fs').writeFileSync('proof/measurement-started', 'yes')"]
        gate["measurement"] = True
        gate["environment"] = {"probeArgv": [NODE, "probe.mjs", "environment"],
                               "required": {"source": "canonical"}}
        (self.root / "source.json").write_text('{"source":"preview"}')
        self.save()
        self.commit()
        self.declare()
        self.assertIn("skipped", " ".join(self.cli("run", 1)["problems"]))
        self.assertFalse((proof / "measurement-started").exists())

    def test_canonical_requirement_cannot_override_declared_environment(self):
        gate = self.manifest["gates"][1]
        gate["measurement"] = True
        gate["environment"] = {"probeArgv": [NODE, "probe.mjs", "environment"],
                               "required": {"source": "preview"}}
        self.manifest["projectRules"] = {"canonicalSource": {
            "gateIds": ["edge"], "properties": {"source": "canonical"}}}
        self.save()
        self.commit()
        self.assertIn("contradicts", self.cli("declare", 2))

    def test_valid_symlink_working_directory(self):
        actual = self.root / "actual"
        actual.mkdir()
        (self.root / "linked").symlink_to("actual", target_is_directory=True)
        gate = self.manifest["gates"][0]
        gate["cwd"] = "linked"
        gate["argv"][1] = "../probe.mjs"
        (actual / "retained.txt").write_text("fixture")
        self.save()
        self.commit()
        self.assertTrue(self.ready()["ready"])

    def test_interrupt_never_reuses_successful_run(self):
        report = self.ready()
        gate = self.manifest["gates"][1]
        gate["argv"] = [NODE, "-e", "require('fs').writeFileSync('proof/started', 'yes'); setTimeout(() => {}, 3000)"]
        (self.root / "proof").mkdir()
        self.save()
        self.commit()
        self.declare()
        process = subprocess.Popen([NODE, str(SCRIPT), "acceptance", "run",
                                    str(self.root / "acceptance.json")],
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            deadline = time.monotonic() + 5
            while not (self.root / "proof/started").exists() and process.poll() is None:
                self.assertLess(time.monotonic(), deadline, "gate did not start")
                time.sleep(0.01)
            process.send_signal(signal.SIGINT)
            process.communicate(timeout=5)
            self.assertNotEqual(0, process.returncode)
            self.assertFalse(self.cli("check", 1)["ready"])
            current = json.loads(Path(report["store"], "run.json").read_text())
            self.assertNotEqual(report["runId"], current["id"])
        finally:
            if process.poll() is None:
                process.kill()
                process.communicate()

    def test_shared_premise_failures_accumulate_across_findings(self):
        self.manifest["gates"][0]["argv"][2] = "fail"
        self.save()
        first_head = self.commit()
        self.declare()
        first = self.cli("run", 1)
        (self.root / "tracked.txt").write_text("second attempted fix")
        second_head = self.commit()
        second = self.cli("run", 1)
        attempts = [(first_head, first["runId"]), (second_head, second["runId"])]
        for index, (head, run_id) in enumerate(attempts):
            self.manifest["findings"].append({
                "id": f"identity-{index}", "class": "owner identity", "premise": "A different new premise",
                "focusedScenarioId": "owner", "affectedScenarioIds": ["adjacent"],
                "coverageReason": "Both classes of ownership share the same key",
                "failedAttempts": [{"head": head, "premise": "Shared key is safe",
                                    "gateId": "focus", "reproRunId": run_id}], "investigations": []})
        self.manifest["gates"][0]["argv"][2] = "pass"
        self.save()
        self.commit()
        self.declare()
        self.assertIn("Attack the Premise", " ".join(self.cli("run", 1)["problems"]))
        self.manifest["findings"][0]["investigations"].append({
            "premise": "Shared key is safe", "gateId": "focus", "evidenceScenarioIds": ["owner", "adjacent"],
            "conclusion": "Separate identities need separate keys throughout"})
        self.save()
        self.commit()
        self.declare()
        self.assertTrue(self.cli("run")["ready"])

    def test_historical_repro_survives_removed_working_directory(self):
        old = self.root / "old-checks"
        old.mkdir()
        (old / "retain.txt").write_text("fixture")
        gate = self.manifest["gates"][0]
        gate["cwd"] = "old-checks"
        gate["argv"] = [NODE, "../probe.mjs", "fail"]
        self.save()
        failed_head = self.commit()
        self.declare()
        failed = self.cli("run", 1)
        (old / "retain.txt").unlink()
        old.rmdir()
        gate.pop("cwd")
        gate["argv"] = [NODE, "probe.mjs", "pass"]
        self.manifest["findings"] = [{
            "id": "owner-fix", "class": "owner identity", "premise": "Use separate identities",
            "focusedScenarioId": "owner", "affectedScenarioIds": ["adjacent"],
            "coverageReason": "Both owner and adjacent identities need independent state",
            "failedAttempts": [{"head": failed_head, "premise": "One shared identity is enough",
                                "gateId": "focus", "reproRunId": failed["runId"]}], "investigations": []}]
        self.save()
        self.commit()
        self.declare()
        self.assertTrue(self.cli("run")["ready"])
        self.assertTrue(self.cli("check")["ready"])

    def test_manifest_edited_after_declaration_cannot_produce_a_ready_run(self):
        self.declare()
        self.manifest["outcomes"][0]["description"] += " (reworded after declaration)"
        self.save()
        self.commit("Edit manifest after declaration")
        report = self.cli("run", 1)
        self.assertFalse(report["ready"])
        self.assertIn("manifest changed since declaration", " ".join(report["problems"]))


if __name__ == "__main__":
    unittest.main()
