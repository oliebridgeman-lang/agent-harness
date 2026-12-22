import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


RUNNER = Path(__file__).resolve().parents[1] / "run_tests.py"


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="runner-test-")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root = self.base / "repo"
        self.tests = self.root / "scripts" / "tests"
        self.tests.mkdir(parents=True)
        (self.root / "scripts" / "check.py").write_text("raise SystemExit(0)\n", encoding="utf-8")
        (self.root / "package-lock.json").write_text("{}\n", encoding="utf-8")
        self.module("test_good", """import unittest
class Good(unittest.TestCase):
    def test_one(self): self.assertEqual(2 + 2, 4)
    def test_two(self): self.assertTrue(True)
""")
        self.git("init", "-q")
        self.commit()

    def module(self, name, content):
        (self.tests / (name + ".py")).write_text(content, encoding="utf-8")

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.root, capture_output=True, text=True,
                              check=True).stdout.strip()

    def commit(self):
        self.git("add", ".")
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                 "-c", "commit.gpgsign=false", "-c", "core.hooksPath=" + str(self.base / "no-hooks"),
                 "commit", "-qm", "fixture")

    def cli(self, *args, env=None):
        result = subprocess.run([sys.executable, str(RUNNER), "--root", str(self.root),
                                 "--timeout", "30", *map(str, args)],
                                capture_output=True, text=True, env=env, timeout=90)
        self.assertTrue(result.stdout, result.stderr)
        return result, json.loads(result.stdout)

    def test_full_and_targeted_ids_and_receipt(self):
        receipt = self.base / "receipt.json"
        result, full = self.cli("--report", receipt)
        self.assertEqual(full["counts"]["passed"], 2)
        self.assertEqual(full["identity"]["sha"], self.git("rev-parse", "HEAD"))
        self.assertTrue(full["identity"]["clean"])
        if full["identity"]["node"]:
            self.assertEqual(result.returncode, 0)
            self.assertTrue(full["full_claim"])
            verification, data = self.cli("--verify-report", receipt)
            self.assertEqual(verification.returncode, 0)
            self.assertTrue(data["verified"])
            full["discovery"]["modules"]["test_good"]["counts"]["passed"] = 100
            receipt.write_text(json.dumps(full), encoding="utf-8")
            verification, data = self.cli("--verify-report", receipt)
            self.assertNotEqual(verification.returncode, 0)
            self.assertIn("receipt module counts differ from test results", data["problems"])
        else:
            self.assertNotEqual(result.returncode, 0)
        _, targeted = self.cli("--module", "test_good")
        self.assertEqual(targeted["scope"], "targeted")
        self.assertFalse(targeted["full_claim"])
        self.assertEqual([row["id"] for row in targeted["tests"]],
                         [row["id"] for row in full["tests"]])

    def test_failure_skip_and_import_error_never_pass(self):
        self.module("test_bad", """import unittest
class Bad(unittest.TestCase):
    def test_fail(self): self.fail('sensitive-fixture-output')
    def test_skip(self): self.skipTest('sensitive-fixture-output')
    def test_subtest(self):
        with self.subTest(value=1): self.assertEqual(1, 2)
""")
        self.module("test_missing", "import absent_fixture_module\n")
        self.commit()
        result, report = self.cli()
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(report["full_claim"])
        self.assertEqual(report["disposition"], "failed")
        self.assertEqual(report["counts"]["failed"], 2)
        self.assertEqual(report["counts"]["blocked"], 1)
        self.assertEqual(report["counts"]["skips"], 1)
        self.assertEqual(report["discovery"]["modules"]["test_missing"]["status"], "blocked")
        self.assertIn("discovery imports failed", report["problems"])
        self.assertNotIn("sensitive-fixture-output", result.stdout + result.stderr)

    def test_empty_missing_and_dirty_are_blocked(self):
        self.module("test_empty", "VALUE = 1\n")
        _, dirty = self.cli("--module", "test_good")
        self.assertFalse(dirty["full_claim"])
        self.assertFalse(dirty["identity"]["clean"])
        self.commit()
        for args in (("--module", "test_empty"), ("--module", "test_absent"), ()):
            result, report = self.cli(*args)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(report["full_claim"])
            self.assertEqual(report["disposition"], "blocked")

    def test_stale_and_targeted_receipts_are_rejected(self):
        receipt = self.base / "receipt.json"
        _, report = self.cli("--report", receipt)
        report["identity"]["sha"] = "0" * 40
        receipt.write_text(json.dumps(report), encoding="utf-8")
        result, verification = self.cli("--verify-report", receipt)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(verification["verified"])
        self.assertIn("receipt identity differs or checkout is not clean", verification["problems"])
        _, targeted = self.cli("--module", "test_good")
        receipt.write_text(json.dumps(targeted), encoding="utf-8")
        result, verification = self.cli("--verify-report", receipt)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(verification["verified"])

    def test_missing_tools_and_failed_validator_block_claims(self):
        env = dict(os.environ, PATH=str(self.base / "empty-path"))
        result, report = self.cli(env=env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIsNone(report["identity"]["git"])
        self.assertIsNone(report["identity"]["node"])
        self.assertFalse(report["full_claim"])
        (self.root / "scripts" / "check.py").write_text("raise SystemExit(7)\n", encoding="utf-8")
        self.commit()
        result, report = self.cli()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(report["validator"]["exit"], 7)
        self.assertEqual(report["disposition"], "failed")

    def test_platform_skip_is_explicit_and_unknown_skip_blocks(self):
        self.module("test_audit", """import sys, unittest
class AuditTests(unittest.TestCase):
    @unittest.skipIf(sys.platform != 'linux', 'Linux process-group liveness proof')
    def test_inherited_pipe_holder_is_bounded_and_killed(self): pass
    def test_unknown(self):
        with self.subTest(value=1): self.skipTest('unexplained')
""")
        self.commit()
        result, report = self.cli("--module", "test_audit")
        self.assertNotEqual(result.returncode, 0)
        rows = {row["id"].split(".")[-1]: row for row in report["tests"]}
        self.assertEqual(rows["test_unknown"]["status"], "blocked")
        self.assertEqual(rows["test_inherited_pipe_holder_is_bounded_and_killed"]["status"],
                         "passed" if sys.platform == "linux" else "unsupported")
        self.assertFalse(report["full_claim"])

    def test_symlink_capability_skips_are_bound_to_exact_test_ids(self):
        self.module("test_review_upstream", """import unittest
class EvidenceTests(unittest.TestCase):
    def test_symlink_local_evidence_is_rejected_not_followed(self): self.skipTest('Windows symlink privilege unavailable')
    def test_other(self): self.skipTest('Windows symlink privilege unavailable')
""")
        self.module("test_worktree_audit", """import unittest
class WorktreeAuditTests(unittest.TestCase):
    def test_symlinked_repository_and_receipt_paths_match_and_report_canonical_paths(self):
        self.skipTest('Windows symlink privilege unavailable')
""")
        self.commit()
        result, report = self.cli()
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(report["full_claim"])
        rows = {row["id"]: row for row in report["tests"]}
        for key in (
            "test_review_upstream.EvidenceTests.test_symlink_local_evidence_is_rejected_not_followed",
            "test_worktree_audit.WorktreeAuditTests.test_symlinked_repository_and_receipt_paths_match_and_report_canonical_paths",
        ):
            self.assertEqual(rows[key]["status"], "blocked")
            self.assertEqual(rows[key]["reason"], "Windows symlink privilege unavailable")
        self.assertEqual(rows["test_review_upstream.EvidenceTests.test_other"]["reason"],
                         "unclassified skip; rerun the test for details")

    def test_checkout_changes_during_run_block_claim(self):
        self.module("test_change", """import unittest
from pathlib import Path
class Change(unittest.TestCase):
    def test_change(self): Path('package-lock.json').write_text('changed')
""")
        self.commit()
        result, report = self.cli("--module", "test_change")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("checkout or tool identity changed during the run", report["problems"])

    def test_only_unsupported_tests_cannot_pass(self):
        (self.tests / "test_good.py").unlink()
        self.module("test_audit", """import sys, unittest
sys.platform = 'darwin'
class AuditTests(unittest.TestCase):
    @unittest.skip('Linux process-group liveness proof')
    def test_inherited_pipe_holder_is_bounded_and_killed(self): pass
""")
        self.commit()
        result, report = self.cli()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(report["counts"]["unsupported"], 1)
        self.assertIn("no passing test results", report["problems"])


if __name__ == "__main__":
    unittest.main()
