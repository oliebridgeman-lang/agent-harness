"""Exercise real pinned revisions and disposable proof controls without a model or network."""

from contextlib import redirect_stdout
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("regression_proof", ROOT / "scripts/regression_proof.py")
proof = importlib.util.module_from_spec(spec)
spec.loader.exec_module(proof)
POLICY = ROOT / "scripts/fixtures/regression_proof/late_verdict.json"
POLICY_SHA = "6cf1cf45bbda1cee7af79a2f3d01f0d5193327bf598e83a61f32a129d82f6e11"
ASSERTION = '''import unittest
import subject

class Feature(unittest.TestCase):
    def test_scale(self):
        if subject.scale(2) != 4:
            self.fail("scale must double")

    def test_existing(self):
        self.assertEqual(subject.existing(), 7)
'''


def fixture_env():
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0",
               GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="")
    return env


class LateVerdictProofTests(unittest.TestCase):
    def test_pinned_late_verdict_fails_then_passes(self):
        policy = proof.read_policy(POLICY, POLICY_SHA)
        try:
            sources = [proof.git(ROOT, "show", f'{policy[key]}:{policy["source"]}') for key in ("base", "fixed")]
        except proof.Hold:
            if proof.git(ROOT, "rev-parse", "--is-shallow-repository").strip() == b"true":
                self.skipTest("pinned historical revisions unavailable in shallow checkout")
            raise
        assertion = ROOT / policy["assertion"]
        self.assertEqual(proof.digest(proof.text_bytes(assertion.read_bytes())), policy["assertionSha256"])
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            for role, source in zip(("negative", "fixed"), sources):
                path = folder / f"{role}.py"
                path.write_bytes(source)
                state = folder / f"{role}-state"
                state.mkdir()
                runs = [proof.execute(assertion, path, state) for _ in range(2)]
                rows = proof.classify(policy, runs)
                self.assertEqual(rows[0], rows[1])
                for row in rows[0]:
                    if role == "negative" and row["id"] == policy["focus"]:
                        self.assertEqual(row, {"id": policy["focus"], "status": "FAIL", "class": "AssertionError",
                                               "reason": policy["failure"]})
                    else:
                        self.assertEqual(row["status"], "PASS")
        print("LateVerdict.test_late_worker_pass: expected AssertionError on base, PASS on fixed")


class ProofControlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="proof-controls-")
        cls.addClassCleanup(cls.temp.cleanup)
        cls.repo = Path(cls.temp.name) / "repo"
        cls.repo.mkdir()

        def git(*args):
            return subprocess.run(["git", "-C", str(cls.repo), *args], check=True, capture_output=True,
                                  text=True, timeout=30, env=fixture_env()).stdout.strip()

        git("init", "-q")
        git("config", "user.name", "Proof fixture")
        git("config", "user.email", "fixture@example.invalid")
        git("config", "commit.gpgsign", "false")
        git("config", "core.hooksPath", str(Path(cls.temp.name) / "no-hooks"))
        source = cls.repo / "subject.py"
        common = "def existing():\n    return 7\n"
        commits = []
        cli = 'if __name__ == "__main__":\n    import sys\n    print(scale(int(sys.argv[1])))\n'
        for label, body in (("base", common + "def scale(n):\n    return 0\n" + cli), ("mutant", common + "def scale(n):\n    return n * 3\n" + cli),
                            ("fixed", common + "def scale(n):\n    return n * 2\n" + cli)):
            source.write_text(body, encoding="utf-8")
            git("add", "subject.py")
            git("commit", "-qm", label)
            commits.append(git("rev-parse", "HEAD"))
        cls.commits = commits

    def setUp(self):
        self.assertion = self.repo / "assertion.py"
        self.policy_path = Path(self.temp.name) / "policy.json"
        self.assertion.write_text(ASSERTION, encoding="utf-8")
        self.policy = {"version": 1, "mode": "feature", "surface": "unit", "assertion": "assertion.py",
                       "source": "subject.py", "base": self.commits[0], "mutant": self.commits[1],
                       "fixed": self.commits[2], "cases": ["Feature.test_scale", "Feature.test_existing"],
                       "focus": "Feature.test_scale", "failure": "scale must double"}
        self.pin()
        self.addCleanup(self.assertion.unlink, missing_ok=True)

    def pin(self):
        self.policy["assertionSha256"] = proof.digest(proof.text_bytes(self.assertion.read_bytes()))
        self.policy_path.write_text(json.dumps(self.policy, indent=2), encoding="utf-8")
        self.policy_sha = proof.digest(proof.text_bytes(self.policy_path.read_bytes()))

    def run_proof(self):
        return proof.run_proof(self.repo, self.policy_path, self.policy_sha)

    def test_feature_mutation_is_exercised(self):
        result = self.run_proof()
        self.assertEqual(result["decision"], "PASS", result["reasons"])
        self.assertEqual(result["runs"][0]["revision"], self.commits[1])
        self.assertEqual(json.loads(result["runs"][0]["stdout"])["outcomes"][-1]["status"], "FAIL")

    def test_always_green_and_wrong_failure_are_rejected(self):
        for assertion, reason in ((ASSERTION.replace('self.fail("scale must double")', "pass"), "negative control"),
                                  (ASSERTION.replace('self.fail("scale must double")', 'self.fail("wrong reason")'),
                                   "negative control")):
            with self.subTest(reason=reason, assertion=assertion):
                self.assertion.write_text(assertion, encoding="utf-8")
                self.pin()
                result = self.run_proof()
                self.assertEqual(result["decision"], "FAIL")
                self.assertIn(reason, result["reasons"][0])

    def test_feature_already_present_on_base_is_rejected(self):
        assertion = ASSERTION.replace("if subject.scale(2) != 4:", "if subject.scale(2) not in (0, 4):")
        self.assertion.write_text(assertion, encoding="utf-8")
        self.pin()
        result = self.run_proof()
        self.assertEqual(result["decision"], "FAIL", result["reasons"])
        self.assertIn("base control", result["reasons"][0])

    def test_setup_and_teardown_failures_cannot_prove_named_test(self):
        for hook in ("setUp", "tearDown"):
            with self.subTest(hook=hook):
                assertion = ASSERTION.replace('''    def test_scale(self):
        if subject.scale(2) != 4:
            self.fail("scale must double")''', f'''    def {hook}(self):
        if subject.scale(2) != 4:
            self.fail("scale must double")

    def test_scale(self):
        pass''')
                self.assertion.write_text(assertion, encoding="utf-8")
                self.pin()
                result = self.run_proof()
                self.assertEqual(result["decision"], "HOLD", result["reasons"])
                self.assertIn("errored", result["reasons"][0])

    def test_cli_ignored_output_cannot_override_reviewed_policy(self):
        self.policy["surface"] = "cli"
        self.policy["cli"] = {"arguments": ["2"], "fixed": {"exitCode": 0, "stdout": "999\n", "stderr": ""},
                              "negative": {"exitCode": 0, "stdout": "6\n", "stderr": ""},
                              "base": {"exitCode": 0, "stdout": "0\n", "stderr": ""}}
        assertion = ASSERTION.replace("        if subject.scale(2) != 4:",
                                      '        subject.run_cli(["2"])\n        if subject.scale(2) != 4:')
        self.assertion.write_text(assertion, encoding="utf-8")
        self.pin()
        result = self.run_proof()
        self.assertEqual(result["decision"], "FAIL", result["reasons"])
        self.assertIn("CLI output or exit code", result["reasons"][0])

    def test_missing_adjacent_case_and_zero_collection(self):
        for assertion, decision, reason in ((ASSERTION.split("    def test_existing")[0], "FAIL", "adjacent"),
                                            ("import unittest\n", "HOLD", "no tests")):
            with self.subTest(decision=decision):
                self.assertion.write_text(assertion, encoding="utf-8")
                self.pin()
                result = self.run_proof()
                self.assertEqual(result["decision"], decision, result["reasons"])
                self.assertIn(reason, result["reasons"][0])

    def test_missing_tool_is_hold(self):
        with patch.object(proof.sys, "executable", str(self.repo / "missing-python")):
            result = self.run_proof()
        self.assertEqual(result["decision"], "HOLD")
        self.assertTrue(all("error" in run for run in result["runs"]))

    def test_changed_assertion_or_expectation_needs_new_review(self):
        self.assertion.write_text(ASSERTION + "\n", encoding="utf-8")
        self.assertEqual(self.run_proof()["decision"], "HOLD")
        self.policy["failure"] = "a different expectation"
        self.pin()
        changed = proof.run_proof(self.repo, self.policy_path, "0" * 64)
        self.assertEqual(changed["decision"], "HOLD")
        self.assertIn("independent review", changed["reasons"][0])

    def test_alternating_probe_holds_and_preserves_attempts(self):
        flaky = ASSERTION.replace("import unittest", "import os\nfrom pathlib import Path\nimport unittest")
        flaky = flaky.replace("        if subject.scale(2) != 4:", '''        marker = Path(os.environ["REGRESSION_STATE_DIR"]) / "seen"
        if marker.exists():
            self.fail("alternating result")
        marker.touch()
        if subject.scale(2) != 4:''')
        self.assertion.write_text(flaky, encoding="utf-8")
        self.pin()
        first, second = self.run_proof(), self.run_proof()
        for result in (first, second):
            self.assertEqual(result["decision"], "HOLD")
            self.assertIn("disagree", result["reasons"][0])
            self.assertEqual(len(result["runs"]), 6)
        self.assertEqual([r["stdout"] for r in first["runs"]], [r["stdout"] for r in second["runs"]])

    def test_required_surface_must_be_exercised(self):
        for surface in ("ui", "cli"):
            with self.subTest(surface=surface):
                self.policy["surface"] = surface
                if surface == "cli":
                    self.policy["cli"] = {"arguments": ["2"], "fixed": {"exitCode": 0, "stdout": "4\n", "stderr": ""},
                                          "negative": {"exitCode": 0, "stdout": "6\n", "stderr": ""},
                                          "base": {"exitCode": 0, "stdout": "0\n", "stderr": ""}}
                self.pin()
                result = self.run_proof()
                self.assertEqual(result["decision"], "HOLD")
                self.assertIn("surface", result["reasons"][0])

    def test_cli_runs_the_actual_surface_and_replays(self):
        self.policy["surface"] = "cli"
        self.policy["cli"] = {"arguments": ["2"], "fixed": {"exitCode": 0, "stdout": "4\n", "stderr": ""},
                              "negative": {"exitCode": 0, "stdout": "6\n", "stderr": ""},
                              "base": {"exitCode": 0, "stdout": "0\n", "stderr": ""}}
        assertion = ASSERTION.replace("subject.scale(2)", 'subject.run_cli(["2"])["stdout"].strip()')
        assertion = assertion.replace("!= 4:", '!= "4":')
        self.assertion.write_text(assertion, encoding="utf-8")
        self.pin()
        receipt = Path(self.temp.name) / "cli-receipt.json"
        args = ["regression_proof", "run", "--repo", str(self.repo), "--policy", str(self.policy_path),
                "--policy-sha256", self.policy_sha, "--receipt", str(receipt)]
        with patch.object(sys, "argv", args), redirect_stdout(io.StringIO()):
            self.assertEqual(proof.main(), 0)
        recorded = json.loads(receipt.read_bytes())
        for run in recorded["runs"]:
            self.assertEqual(json.loads(run["stdout"])["surfaceCalls"][0]["exitCode"], 0)
        args[1] = "check"
        args.extend(["--receipt-sha256", proof.digest(receipt.read_bytes())])
        with patch.object(sys, "argv", args), redirect_stdout(io.StringIO()):
            self.assertEqual(proof.main(), 0)

    def test_altered_receipt_and_changed_expectation_invalidate_check(self):
        receipt = Path(self.temp.name) / "receipt.json"
        receipt.write_text('{"policySha256":"' + self.policy_sha + '"}', encoding="utf-8")
        trusted = proof.digest(receipt.read_bytes())
        receipt.write_text("{}", encoding="utf-8")
        args = ["regression_proof", "check", "--repo", str(self.repo), "--policy", str(self.policy_path),
                "--policy-sha256", self.policy_sha, "--receipt", str(receipt), "--receipt-sha256", trusted]
        with patch.object(sys, "argv", args), redirect_stdout(io.StringIO()) as out:
            self.assertEqual(proof.main(), 1)
        self.assertEqual(json.loads(out.getvalue())["decision"], "FAIL")
        receipt.write_text(json.dumps({"policySha256": self.policy_sha}), encoding="utf-8")
        args[-1] = proof.digest(receipt.read_bytes())
        self.policy["failure"] = "new agreed expectation"
        self.pin()
        args[args.index("--policy-sha256") + 1] = self.policy_sha
        with patch.object(sys, "argv", args), redirect_stdout(io.StringIO()) as out:
            self.assertEqual(proof.main(), 2)
        self.assertEqual(json.loads(out.getvalue())["decision"], "HOLD")


@unittest.skipUnless(shutil.which("node"), "Node is required for the acceptance gate")
class AcceptanceProofGateTests(unittest.TestCase):
    def test_proof_gate_runs_and_receipt_is_bound(self):
        with tempfile.TemporaryDirectory(prefix="proof-gate-") as temporary:
            folder = Path(temporary)
            repo = folder / "repo"
            repo.mkdir()

            def git(*args):
                return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True,
                                      text=True, timeout=30, env=fixture_env()).stdout.strip()

            git("init", "-q")
            shell = subprocess.run(["git", "-C", str(repo), "submodule", "foreach", "--quiet", "true"],
                                   capture_output=True, text=True, timeout=30, env=fixture_env())
            if shell.returncode and "NtCreateDirectoryObject" in shell.stderr:
                self.skipTest("Git's MSYS shell is unavailable on this host")
            self.assertEqual(shell.returncode, 0, shell.stderr)
            git("config", "user.name", "Proof fixture")
            git("config", "user.email", "fixture@example.invalid")
            git("config", "commit.gpgsign", "false")
            git("config", "core.hooksPath", str(folder / "no-hooks"))
            source = repo / "subject.py"
            source.write_text("def existing():\n    return 7\ndef scale(n):\n    return n * 3\n", encoding="utf-8")
            git("add", ".")
            git("commit", "-qm", "negative")
            base = git("rev-parse", "HEAD")
            source.write_text("def existing():\n    return 7\ndef scale(n):\n    return n * 2\n", encoding="utf-8")
            git("add", ".")
            git("commit", "-qm", "fixed")
            fixed = git("rev-parse", "HEAD")
            assertion = repo / "assertion.py"
            assertion.write_text(ASSERTION, encoding="utf-8")
            policy = {"version": 1, "mode": "fix", "surface": "unit", "assertion": "assertion.py",
                      "assertionSha256": proof.digest(proof.text_bytes(assertion.read_bytes())), "source": "subject.py",
                      "base": base, "fixed": fixed, "cases": ["Feature.test_scale", "Feature.test_existing"],
                      "focus": "Feature.test_scale", "failure": "scale must double"}
            policy_file = repo / "policy.json"
            policy_file.write_text(json.dumps(policy), encoding="utf-8")
            policy_sha = proof.digest(proof.text_bytes(policy_file.read_bytes()))
            gate = {"id": "proof", "argv": [sys.executable, str(ROOT / "scripts/regression_proof.py"), "run",
                    "--policy", "policy.json", "--policy-sha256", policy_sha, "--receipt", "{run}/proof.json"],
                    "timeoutMs": 120000, "predicate": {"exitCode": 0, "jsonEquals": {"decision": "PASS"}},
                    "artifacts": ["{run}/proof.json"]}
            manifest = {"version": 1, "repoRoot": ".", "outcomes": [{"id": "scale", "description": "Double input",
                        "scenarioIds": ["scale"]}], "scenarios": [{"id": "scale", "setup": "Scale two",
                        "pass": "Result is four", "verification": {"gateIds": ["proof"]}}], "gates": [gate], "findings": []}
            (repo / "acceptance.json").write_text(json.dumps(manifest), encoding="utf-8")
            git("add", ".")
            git("commit", "-qm", "declare proof")

            def acceptance(action):
                return subprocess.run([shutil.which("node"), str(ROOT / "skills/harness/scripts/check-plan.mjs"),
                                       "acceptance", action, str(repo / "acceptance.json"), "--store", str(folder / "store")],
                                      capture_output=True, text=True, timeout=120, env=fixture_env())

            for action in ("declare", "run", "check"):
                result = acceptance(action)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            report = json.loads(result.stdout)
            receipt = Path(report["store"]) / "runs" / report["runId"] / "proof.json"
            self.assertEqual(json.loads(receipt.read_bytes())["decision"], "PASS")
            receipt.write_text("altered", encoding="utf-8")
            self.assertNotEqual(acceptance("check").returncode, 0)


if __name__ == "__main__":
    unittest.main()
