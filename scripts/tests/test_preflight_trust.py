"""Check which command forms can establish trusted preflight evidence."""

import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[2] / "skills/harness/scripts/preflight.py"
spec = importlib.util.spec_from_file_location("harness_preflight_trust", SCRIPT)
preflight = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = preflight
spec.loader.exec_module(preflight)


def sha(data):
    return hashlib.sha256(data).hexdigest()


class PreflightTrustTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.python = str(Path(sys.executable).resolve())
        self.python_hash = sha(Path(self.python).read_bytes())
        self.source = b"raise SystemExit(1)\n"
        (self.root / "checks.py").write_bytes(self.source)

    def policy(self, argv, files, tool_hash=None):
        check = {"id": "unit", "argv": argv, "timeoutMs": 5000,
                 "failCodes": [1], "platforms": ["linux", "darwin", "win32"], "requires": []}
        if tool_hash is not None:
            check["toolSha256"] = tool_hash
        return {"version": 1, "scope": "fixture", "checks": [check],
                "paths": [{"path": "src/", "checkIds": ["unit"]}], "shared": [],
                "full": ["unit"], "questions": [], "files": files}

    def report(self, policy, tree, path="src/item.py"):
        raw = json.dumps(policy, sort_keys=True).encode()
        snapshot = {"version": 1, "repository": "fixture/project", "head": "1" * 40,
                    "base": "2" * 40, "tree": sha(tree), "environment": "a" * 64,
                    "dependencies": {}, "changes": [{"status": "M", "path": path}]}
        return preflight.preflight(raw, sha(raw), snapshot, ["unit"], self.root)

    def test_absolute_python_cannot_run_an_unpinned_candidate_script(self):
        policy = self.policy([self.python, "checks.py"], {}, self.python_hash)
        original = self.report(policy, self.source)
        replacement = b"raise SystemExit(0)\n"
        (self.root / "checks.py").write_bytes(replacement)
        changed = self.report(policy, replacement, "checks.py")
        self.assertEqual("HOLD", changed["status"])
        self.assertEqual("HOLD", original["status"])
        self.assertEqual([], changed["checks"])

    def test_pinned_direct_scripts_work_for_both_python_forms(self):
        for executable, tool_hash in (("@python", None), (self.python, self.python_hash)):
            with self.subTest(executable=executable):
                (self.root / "checks.py").write_bytes(self.source)
                policy = self.policy([executable, "checks.py"], {"checks.py": sha(self.source)}, tool_hash)
                self.assertEqual("FAIL", self.report(policy, self.source)["status"])
                replacement = b"raise SystemExit(0)\n"
                (self.root / "checks.py").write_bytes(replacement)
                result = self.report(policy, replacement)
                self.assertEqual("HOLD", result["status"])
                self.assertEqual([], result["checks"])

    def test_indirect_commands_cannot_use_unpinned_package_configuration(self):
        config = b'{"scripts":{"test":"check"}}'
        (self.root / "package.json").write_bytes(config)
        for argv, tool_hash in ((["@python", "-m", "unittest", "discover"], None),
                                ([self.python, "-m", "unittest", "discover"], self.python_hash),
                                ([self.python, "run", "test"], self.python_hash)):
            with self.subTest(argv=argv):
                policy = self.policy(argv, {"checks.py": sha(self.source)}, tool_hash)
                (self.root / "package.json").write_bytes(b'{"scripts":{"test":"exit 0"}}')
                calls = []
                raw = json.dumps(policy).encode()
                snapshot = {"version": 1, "repository": "fixture/project", "head": "1" * 40,
                            "base": "2" * 40, "tree": sha(config), "environment": "a" * 64,
                            "dependencies": {}, "changes": [{"status": "M", "path": "src/item.py"}]}
                result = preflight.preflight(raw, sha(raw), snapshot, ["unit"], self.root,
                                             runner=lambda *args: calls.append(args) or preflight.CommandResult(0))
                self.assertEqual("HOLD", result["status"])
                self.assertEqual([], calls)


if __name__ == "__main__":
    unittest.main()
