import copy
import ctypes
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


SCRIPT = Path(__file__).resolve().parents[2] / "skills/harness/scripts/check-plan.mjs"
NODE = shutil.which("node")


@unittest.skipUnless(NODE and shutil.which("git"), "Node and Git are required")
class AcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.child_env = None
        self.temp = tempfile.TemporaryDirectory(prefix="ah")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "project"
        self.root.mkdir()
        self.git("init", "-q")
        self.git("config", "user.name", "Acceptance fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.git("config", "core.autocrlf", "false")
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
                              capture_output=True, text=True, env=self.child_env).stdout.strip()

    def save(self):
        (self.root / "acceptance.json").write_bytes((json.dumps(self.manifest, indent=2) + "\n").encode())

    def commit(self, message="Update fixture"):
        self.git("add", ".")
        self.git("commit", "-qm", message)
        return self.git("rev-parse", "HEAD")

    def cli(self, action, code=0, *extra):
        return self.cli_at(self.root / "acceptance.json", action, code, *extra)

    def cli_at(self, manifest, action, code=0, *extra):
        result = subprocess.run([NODE, str(SCRIPT), "acceptance", action,
                                 str(manifest), *extra],
                                capture_output=True, text=True, env=self.child_env)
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

    def mixed_parent(self):
        parent = Path(self.temp.name) / "Mixed Parent"
        parent.mkdir()
        destination = parent / self.root.name
        self.root.rename(destination)
        self.root = destination
        return parent

    def test_case_aliases_share_declaration_run_and_store(self):
        parent = self.mixed_parent()
        aliases = [parent / "PROJECT", parent.with_name("MIXED PARENT") / "project"]
        if not all((alias / "acceptance.json").exists() for alias in aliases):
            self.skipTest("volume is case-sensitive")
        for alias in aliases:
            with self.subTest(alias=alias):
                self.assertTrue(os.path.samefile(self.root / "acceptance.json", alias / "acceptance.json"))
                declared = self.declare()
                run = self.cli_at(alias / "acceptance.json", "run")
                checked = self.cli("check")
                for report in (run, checked):
                    self.assertTrue(report["ready"])
                    self.assertEqual(declared["repoRoot"], report["repoRoot"])
                    self.assertEqual(declared["store"], report["store"])
                    self.assertEqual(run["runId"], report["runId"])
                receipt = Path(run["store"], "runs", run["runId"], "receipt.json")
                self.assertEqual(declared["declarationId"], json.loads(receipt.read_bytes())["declarationId"])

    def test_linked_worktree_has_separate_store_and_rejects_replayed_receipt(self):
        parent = self.mixed_parent()
        linked = parent / "linked worktree"
        self.git("worktree", "add", "-q", "-b", "linked-fixture", str(linked), "HEAD")
        store = Path(self.temp.name) / "receipts"
        option = ("--store", str(store))
        declared = self.cli("declare", 0, *option)
        run = self.cli("run", 0, *option)
        linked_manifest = linked / "acceptance.json"
        self.assertFalse(self.cli_at(linked_manifest, "check", 1, *option)["ready"])
        linked_declared = self.cli_at(linked_manifest, "declare", 0, *option)
        self.assertNotEqual(declared["store"], linked_declared["store"])
        self.assertNotEqual(declared["repoRoot"], linked_declared["repoRoot"])
        self.assertTrue(self.cli_at(linked_manifest, "run", 0, *option)["ready"])
        alias_parent = parent.with_name("MIXED PARENT")
        if alias_parent.exists() and os.path.samefile(parent, alias_parent):
            aliased = self.cli_at(alias_parent / "linked worktree/acceptance.json", "check", 0, *option)
            self.assertEqual(linked_declared["store"], aliased["store"])
        shutil.copytree(declared["store"], linked_declared["store"], dirs_exist_ok=True)
        replay = self.cli_at(linked_manifest, "check", 1, *option)
        self.assertIn("another repository", " ".join(replay["problems"]))
        self.assertEqual(run["runId"], self.cli("check", 0, *option)["runId"])

    def test_case_distinct_worktrees_do_not_share_evidence(self):
        parent = self.mixed_parent()
        other = parent / "PROJECT"
        if other.exists() and os.path.samefile(self.root, other):
            self.skipTest("volume is case-insensitive")
        self.git("worktree", "add", "-q", "-b", "case-fixture", str(other), "HEAD")
        self.assertFalse(os.path.samefile(self.root, other))
        store = Path(self.temp.name) / "receipts"
        option = ("--store", str(store))
        declared = self.cli("declare", 0, *option)
        self.cli("run", 0, *option)
        self.assertFalse(self.cli_at(other / "acceptance.json", "check", 1, *option)["ready"])
        alternate = self.cli_at(other / "acceptance.json", "declare", 0, *option)
        self.assertNotEqual(declared["store"], alternate["store"])

    def test_tracked_hardlinked_manifests_do_not_share_evidence(self):
        other = self.root / "other.json"
        try:
            os.link(self.root / "acceptance.json", other)
        except OSError as error:
            self.skipTest(f"hardlinks unavailable: {error}")
        self.commit("Track separate manifest paths")
        self.assertTrue(os.path.samefile(self.root / "acceptance.json", other))
        run = self.ready()
        alternate = self.cli_at(other, "check", 1)
        self.assertFalse(alternate["ready"])
        self.assertNotEqual(run["store"], alternate["store"])
        declared = self.cli_at(other, "declare")
        self.assertNotEqual(run["store"], declared["store"])
        self.assertEqual(run["runId"], self.cli("check")["runId"])

    def test_legacy_alias_record_is_reused_when_binding_is_provable(self):
        parent = self.mixed_parent()
        alias = parent.with_name("MIXED PARENT") / "PROJECT"
        if not (alias / "acceptance.json").exists() or not os.path.samefile(self.root, alias):
            self.skipTest("volume is case-sensitive")
        old_root = subprocess.run(
            [NODE, "-e", "const fs=require('fs'), p=require('path'); console.log(fs.realpathSync(p.dirname(fs.realpathSync(process.argv[1]))))",
             str(alias / "acceptance.json")], check=True, capture_output=True, text=True).stdout.strip()
        if old_root == str(self.root.resolve()):
            self.skipTest("filesystem already returns canonical spelling")
        report = self.ready()
        source = Path(report["store"])
        base = Path(self.temp.name) / "legacy-store"
        base.mkdir()
        old_key = hashlib.sha256((old_root + "\0acceptance.json").encode()).hexdigest()
        legacy = base / old_key
        shutil.copytree(source, legacy)
        run_dir = legacy / "runs" / report["runId"]
        receipt_path = run_dir / "receipt.json"
        receipt = json.loads(receipt_path.read_bytes())
        snapshot = json.loads((legacy / "declarations" / (receipt["declarationId"] + ".json")).read_bytes())
        snapshot["repoRoot"] = old_root
        snapshot_bytes = (json.dumps(snapshot) + "\n").encode()
        snapshot_id = hashlib.sha256(snapshot_bytes).hexdigest()
        (legacy / "declarations" / (snapshot_id + ".json")).write_bytes(snapshot_bytes)
        (legacy / "declaration.json").write_text(json.dumps({"id": snapshot_id}))
        receipt["repoRoot"] = old_root
        receipt["declarationId"] = snapshot_id
        for gate in receipt["gates"]:
            gate["declaredCwd"] = gate["cwd"] = old_root
            for stream in ("stdout", "stderr"):
                gate[stream]["path"] = str(legacy / Path(gate[stream]["path"]).relative_to(source))
        receipt_bytes = (json.dumps(receipt) + "\n").encode()
        receipt_path.write_bytes(receipt_bytes)
        digest = hashlib.sha256(receipt_bytes).hexdigest()
        (run_dir / "receipt.sha256").write_text(digest)
        (legacy / "run.json").write_text(json.dumps({"id": report["runId"], "receiptSha256": digest}))
        option = ("--store", str(base))
        checked = self.cli_at(alias / "acceptance.json", "check", 0, *option)
        self.assertEqual(report["runId"], checked["runId"])
        self.assertTrue(os.path.samefile(checked["store"], legacy))
        canonical = self.cli("check", 0, *option)
        self.assertEqual(checked["runId"], canonical["runId"])
        self.assertTrue(os.path.samefile(canonical["store"], legacy))
        self.assertTrue(self.cli_at(alias / "acceptance.json", "run", 0, *option)["ready"])
        self.assertTrue(self.cli_at(alias / "acceptance.json", "check", 0, *option)["ready"])
        declared = self.cli("declare", 0, *option)
        self.assertTrue(os.path.samefile(declared["store"], legacy))
        snapshot = json.loads((legacy / "declarations" / (declared["declarationId"] + ".json")).read_bytes())
        self.assertEqual(snapshot["previous"], snapshot_id)
        self.assertTrue(self.cli("run", 0, *option)["ready"])
        self.assertTrue(self.cli_at(alias / "acceptance.json", "check", 0, *option)["ready"])
        current_key = hashlib.sha256((report["repoRoot"] + "\0acceptance.json").encode()).hexdigest()
        shutil.copytree(legacy, base / current_key)
        for manifest in (self.root / "acceptance.json", alias / "acceptance.json"):
            self.assertIn("multiple receipt stores", self.cli_at(manifest, "declare", 2, *option))

    def test_untracked_manifest_and_unrelated_root_are_rejected(self):
        untracked = self.root / "untracked.json"
        untracked.write_bytes((self.root / "acceptance.json").read_bytes())
        self.assertIn("tracked", self.cli_at(untracked, "declare", 2))
        untracked.unlink()
        subdir = self.root / "subdir"
        subdir.mkdir()
        self.manifest["repoRoot"] = "subdir"
        self.save()
        self.assertIn("actual repository root", self.cli("declare", 2))

    def test_link_escaping_root_is_rejected(self):
        outside = Path(self.temp.name) / "outside"
        outside.mkdir()
        link = self.root / "proof/escape"
        link.parent.mkdir()
        if os.name == "nt":
            result = subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J", str(link), str(outside)],
                                    capture_output=True, text=True)
            if result.returncode:
                self.skipTest("Windows directory junction unavailable")
        else:
            link.symlink_to(outside, target_is_directory=True)
        self.manifest["gates"][0]["cwd"] = "proof/escape"
        self.save()
        self.commit()
        self.declare()
        report = self.cli("run", 1)
        self.assertIn("cwd must be within repoRoot", " ".join(report["problems"]))
        self.assertFalse(self.cli("check", 1)["ready"])

    def test_source_store_link_with_missing_descendant_is_rejected(self):
        link = Path(self.temp.name) / "source-link"
        if os.name == "nt":
            result = subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J", str(link), str(self.root)],
                                    capture_output=True, text=True)
            if result.returncode:
                self.skipTest("Windows directory junction unavailable")
        else:
            link.symlink_to(self.root, target_is_directory=True)
        self.assertIn("outside", self.cli("declare", 2, "--store", str(link / "missing")))

    def test_generated_artifact_cannot_follow_a_link_outside_the_run(self):
        gate = self.manifest["gates"][0]
        gate["argv"] = [NODE, "-e", """
const fs = require('fs'), path = require('path');
fs.symlinkSync(process.env.HARNESS_ACCEPTANCE_REPO_ROOT, path.join(process.argv[1], 'escape'),
  process.platform === 'win32' ? 'junction' : 'dir');
console.log(JSON.stringify({ok:true}));
""", "{run}"]
        gate["artifacts"] = ["{run}/escape/tracked.txt"]
        self.save()
        self.commit()
        self.declare()
        report = self.cli("run", 1)
        self.assertIn("artifact evidence", " ".join(report["problems"]))
        self.assertFalse(self.cli("check", 1)["ready"])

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
        self.child_env = {**os.environ, "PATH": f"{shim}{os.pathsep}{os.environ['PATH']}"}
        try:
            self.assertTrue(self.ready()["ready"])
            self.assertTrue(self.cli("check")["ready"])
            (self.root / "child/child/tracked.txt").write_text("changed")
            self.assertIn("child/child", " ".join(self.cli("check", 1)["problems"]))
            (self.root / "child/child/tracked.txt").write_text("original")
        finally:
            self.child_env = None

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
            with self.subTest(label=label):
                head = self.git("rev-parse", "HEAD")
                self.child_env = {**os.environ, **env}
                try:
                    self.assertTrue(self.cli("check")["ready"])
                    leaf.write_text("changed")
                    try:
                        self.assertIn("child/child", " ".join(self.cli("check", 1)["problems"]))
                    finally:
                        leaf.write_text("original")
                finally:
                    self.child_env = None
                self.assertEqual(head, self.git("rev-parse", "HEAD"))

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
        name = "second path.txt" if os.name == "nt" else "second\npath.txt"
        (self.root / name).write_text("another path")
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
        try:
            (self.root / "linked").symlink_to("actual", target_is_directory=True)
        except OSError as error:
            if os.name == "nt" and error.winerror == 1314:
                self.skipTest("Windows symlink privilege unavailable")
            raise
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
        gate["argv"] = [NODE, "-e", """
const fs = require('fs');
fs.writeFileSync('proof/starting', String(process.pid));
fs.renameSync('proof/starting', 'proof/started');
const deadline = Date.now() + 8000;
const timer = setInterval(() => {
  if (fs.existsSync('proof/stop') || Date.now() > deadline) {
    fs.writeFileSync('proof/stopped', 'yes');
    clearInterval(timer);
  }
}, 20);
"""]
        (self.root / "proof").mkdir()
        self.save()
        self.commit()
        self.declare()
        process = subprocess.Popen([NODE, str(SCRIPT), "acceptance", "run",
                                    str(self.root / "acceptance.json")],
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            deadline = time.monotonic() + 60
            while not (self.root / "proof/started").exists() and process.poll() is None:
                self.assertLess(time.monotonic(), deadline, "gate did not start")
                time.sleep(0.01)
            if os.name == "nt":
                process.terminate()
            else:
                process.send_signal(signal.SIGINT)
            (self.root / "proof/stop").write_text("stop")
            process.communicate(timeout=5)
            self.assertNotEqual(0, process.returncode)
            self.assertFalse(self.cli("check", 1)["ready"])
            current = json.loads(Path(report["store"], "run.json").read_text())
            self.assertNotEqual(report["runId"], current["id"])
        finally:
            if process.poll() is None:
                process.kill()
                process.communicate()
            if (self.root / "proof/started").exists():
                (self.root / "proof/stop").write_text("stop")
                deadline = time.monotonic() + 10
                pid = int((self.root / "proof/started").read_text())
                while (self.windows_process_running(pid) if os.name == "nt"
                       else not (self.root / "proof/stopped").exists()):
                    self.assertLess(time.monotonic(), deadline, "fixture gate did not stop")
                    time.sleep(0.02)

    @staticmethod
    def windows_process_running(pid):
        from ctypes import wintypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel.WaitForSingleObject.restype = wintypes.DWORD
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = kernel.OpenProcess(0x00100000, False, pid)
        if not handle:
            if ctypes.get_last_error() == 87:
                return False
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            result = kernel.WaitForSingleObject(handle, 0)
            if result == 0xFFFFFFFF:
                raise ctypes.WinError(ctypes.get_last_error())
            return result == 258
        finally:
            kernel.CloseHandle(handle)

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
