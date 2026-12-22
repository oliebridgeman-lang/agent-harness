"""Exercise preflight with a frozen project and no provider or network access."""

from contextlib import ExitStack
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[2] / "skills/harness/scripts/preflight.py"
spec = importlib.util.spec_from_file_location("harness_preflight", SCRIPT)
preflight = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = preflight
spec.loader.exec_module(preflight)

CHECK_SOURCE = b"import sys\nprint('checked ' + sys.argv[1])\nsys.exit(1 if sys.argv[1] == 'fail' else 0)\n"
HASH = "a" * 64
HEAD = "1" * 40
BASE = "2" * 40
ALL = ["unit", "lint", "docs"]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def policy():
    return {
        "version": 1, "scope": "fixture project",
        "checks": [{"id": name, "argv": ["@python", "checks.py", name], "timeoutMs": 5000,
                    "failCodes": [1], "platforms": ["linux", "darwin", "win32"],
                    "requires": ["lock"]} for name in ALL],
        "paths": [{"path": "src/", "checkIds": ["unit"]},
                  {"path": "src/api/", "checkIds": ["lint"]},
                  {"path": "docs/", "checkIds": ["docs"]}],
        "shared": ["package-lock.json"], "full": ALL.copy(),
        "questions": [{"id": "api-contract", "paths": ["src/api/"],
                       "question": "Does the changed API preserve the public contract?"}],
        "files": {"checks.py": sha(CHECK_SOURCE)},
    }


def snapshot(changes=None):
    return {"version": 1, "repository": "fixture/project", "head": HEAD, "base": BASE,
            "tree": "b" * 64, "environment": "c" * 64, "dependencies": {"lock": HASH},
            "changes": changes if changes is not None else [{"status": "M", "path": "src/item.py"}]}


class FakeRunner:
    def __init__(self, results=None):
        self.calls = []
        self.results = results or {}

    def __call__(self, argv, cwd, timeout_ms):
        name = argv[-1]
        self.calls.append(name)
        return self.results.get(name, preflight.CommandResult(0, f"checked {name}".encode()))


class RejectingModel(types.ModuleType):
    def __init__(self):
        super().__init__("openai")
        self.calls = 0
        self.OpenAI = self.reject
        self.responses = types.SimpleNamespace(create=self.reject)

    def reject(self, *args, **kwargs):
        self.calls += 1
        raise AssertionError("Model access is forbidden")


class PreflightTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        (self.root / "checks.py").write_bytes(CHECK_SOURCE)

    def run_report(self, p, s, allowed=ALL, runner=None, pin=None):
        raw = encoded(p)
        return preflight.preflight(raw, pin or sha(raw), s, allowed, self.root,
                                   runner=runner if runner is not None else FakeRunner())

    def test_frozen_cases_preserve_git_environment(self):
        environment = {**os.environ, "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.quotepath",
                       "GIT_CONFIG_VALUE_0": ""}

        def probe():
            result = subprocess.run(["git", "rev-parse", "--is-inside-work-tree"],
                                    cwd=SCRIPT.parents[3], env=os.environ, capture_output=True)
            self.assertEqual(0, result.returncode, "Git must accept the inherited configuration")
            self.assertEqual(b"true", result.stdout.strip())

        with patch.object(os, "environ", environment):
            probe()
            self.test_frozen_cases_are_local_and_repeatable_without_credentials()
            probe()
            self.assertIn("GIT_CONFIG_VALUE_0", os.environ)

    def test_frozen_cases_are_local_and_repeatable_without_credentials(self):
        failed = preflight.CommandResult(1, stderr=b"assertion: owner was lost")
        infra = preflight.CommandResult(2, stderr=b"tool could not start")
        cases = [
            ("mapped", [{"status": "M", "path": "src/item.py"}], ALL, {},
             ("PASS", ["unit"], [], ["unit"])),
            ("failure", [{"status": "M", "path": "src/item.py"}], ALL, {"unit": failed},
             ("FAIL", ["unit"], ["check-failed"], ["unit"])),
            ("review", [{"status": "M", "path": "src/api/item.py"}], ALL, {},
             ("REVIEW", ["unit", "lint"], ["semantic-review"], ["unit", "lint"])),
            ("failure-and-review", [{"status": "M", "path": "src/api/item.py"}], ALL, {"unit": failed},
             ("FAIL", ["unit", "lint"], ["check-failed", "semantic-review"], ["unit", "lint"])),
            ("infrastructure-and-review", [{"status": "M", "path": "src/api/item.py"}], ALL, {"unit": infra},
             ("HOLD", ["unit", "lint"], ["exit-code", "semantic-review"], ["unit", "lint"])),
            ("denied-and-review", [{"status": "M", "path": "src/api/item.py"}], ["unit"], {},
             ("HOLD", ["unit", "lint"], ["permission", "semantic-review"], [])),
            ("unknown", [{"status": "M", "path": "unknown/file.py"}], ALL, {},
             ("PASS", ALL, [], ALL)),
            ("shared", [{"status": "M", "path": "package-lock.json"}], ALL, {},
             ("PASS", ALL, [], ALL)),
            ("new", [{"status": "A", "path": "src/new.py"}], ALL, {},
             ("PASS", ALL, [], ALL)),
            ("deleted", [{"status": "D", "path": "src/item.py"}], ALL, {},
             ("PASS", ALL, [], ALL)),
            ("empty", [], ALL, {}, ("HOLD", [], ["coverage"], [])),
            ("unsafe-path", [{"status": "M", "path": "../outside"}], ALL, {},
             ("HOLD", [], ["input"], [])),
        ]
        for name, changes, allowed, results, expected in cases:
            with self.subTest(name=name):
                reports = []
                for credentials_present in (True, False):
                    runner = FakeRunner(results)
                    model = RejectingModel()
                    writes = []
                    original_open = Path.open

                    def guarded_open(path, mode="r", *args, **kwargs):
                        if any(flag in mode for flag in "wax+"):
                            writes.append(str(path))
                            raise AssertionError("External write is forbidden")
                        return original_open(path, mode, *args, **kwargs)

                    with ExitStack() as stack:
                        stack.enter_context(patch.dict(sys.modules, {"openai": model}))
                        stack.enter_context(patch.object(socket, "socket", side_effect=AssertionError("Network is forbidden")))
                        stack.enter_context(patch.object(subprocess, "Popen", side_effect=AssertionError("Process is forbidden")))
                        stack.enter_context(patch.object(Path, "open", guarded_open))
                        stack.enter_context(patch.object(os, "environ", {"OPENAI_API_KEY": "fixture"} if credentials_present else {}))
                        report = self.run_report(policy(), snapshot(changes), allowed, runner)
                    actual = (report["status"], report["checkIds"],
                              [item["code"] for item in report["reasons"]], runner.calls)
                    self.assertEqual(expected, actual)
                    self.assertEqual(0, model.calls)
                    self.assertEqual([], writes)
                    reports.append(report)
                self.assertEqual(reports[0], reports[1])
                if name.startswith("failure"):
                    evidence = reports[0]["checks"][0]
                    self.assertEqual("unit", evidence["id"])
                    self.assertEqual(1, evidence["exitCode"])
                    self.assertEqual("assertion: owner was lost", evidence["stderr"]["excerpt"])
                    self.assertEqual(sha(failed.stderr), evidence["stderr"]["sha256"])

    def test_rename_paths_and_order_have_the_same_coverage_and_binding(self):
        rename = [{"status": "R", "from": "src/old.py", "to": "docs/new.md"},
                  {"status": "M", "path": "src/item.py"}]
        expanded = [{"status": "M", "path": "src/item.py"},
                    {"status": "A", "path": "docs/new.md"},
                    {"status": "D", "path": "src/old.py"},
                    {"status": "M", "path": "src/item.py"}]
        first = self.run_report(policy(), snapshot(rename))
        second = self.run_report(policy(), snapshot(list(reversed(expanded))))
        self.assertEqual(first, second)
        self.assertEqual(ALL, first["checkIds"])
        self.assertEqual(["docs/new.md", "src/item.py", "src/old.py"], first["paths"])
        mapped = [{"status": "M", "path": "src/item.py"}, {"status": "M", "path": "docs/page.md"}]
        self.assertEqual(self.run_report(policy(), snapshot(mapped)),
                         self.run_report(policy(), snapshot(list(reversed(mapped)) + mapped)))

    def test_missing_coverage_and_required_inputs_hold_before_execution(self):
        cases = []
        p = policy()
        p["full"] = []
        cases.append(("no-full", p, snapshot([{"status": "M", "path": "other"}]), ALL, "coverage"))
        s = snapshot()
        s["dependencies"] = {}
        cases.append(("dependency", policy(), s, ALL, "dependency"))
        p = policy()
        p["checks"][0]["platforms"] = ["darwin" if sys.platform != "darwin" else "linux"]
        cases.append(("platform", p, snapshot(), ALL, "platform"))
        p = policy()
        p["checks"][0].update(argv=[str(self.root.parent / "missing-tool"), "checks.py"], toolSha256=HASH)
        cases.append(("missing-tool", p, snapshot(), ALL, "tool"))
        p = policy()
        p["checks"][0]["argv"] = ["python", "checks.py"]
        cases.append(("path-tool", p, snapshot(), ALL, "input"))
        p = policy()
        p["files"] = {}
        cases.append(("unpinned-script", p, snapshot(), ALL, "input"))
        p = policy()
        p["checks"][0]["argv"] = ["@python", "-c", "raise SystemExit(0)"]
        cases.append(("inline-python", p, snapshot(), ALL, "input"))
        p = policy()
        p["checks"][0]["argv"] = [str(self.root / "checks.py"), "checks.py"]
        p["checks"][0]["toolSha256"] = sha(CHECK_SOURCE)
        cases.append(("candidate-tool", p, snapshot(), ALL, "tool"))
        p = policy()
        p["full"] = ["unit"]
        cases.append(("incomplete-full", p, snapshot(), ALL, "input"))
        s = snapshot()
        del s["tree"]
        cases.append(("missing-tree", policy(), s, ALL, "input"))
        for name, p, s, allowed, code in cases:
            with self.subTest(name=name):
                runner = FakeRunner()
                result = self.run_report(p, s, allowed, runner)
                self.assertEqual("HOLD", result["status"])
                self.assertIn(code, [r["code"] for r in result["reasons"]])
                self.assertEqual([], runner.calls)

    def test_untrusted_policy_and_modified_check_files_never_execute(self):
        original = encoded(policy())
        for change in ("replace-tool", "remove-check"):
            p = policy()
            if change == "replace-tool":
                p["checks"][0]["argv"] = ["@python", "-c", "raise SystemExit(0)"]
            else:
                p["checks"].pop()
                p["full"].pop()
            runner = FakeRunner()
            result = self.run_report(p, snapshot(), runner=runner, pin=sha(original))
            self.assertEqual("HOLD", result["status"])
            self.assertEqual([], runner.calls)
        (self.root / "checks.py").write_bytes(b"raise SystemExit(0)\n")
        runner = FakeRunner()
        result = self.run_report(policy(), snapshot(), runner=runner)
        self.assertEqual("HOLD", result["status"])
        self.assertEqual("check-file", result["reasons"][0]["code"])
        self.assertEqual([], runner.calls)

    def test_changed_inputs_invalidate_binding(self):
        p = policy()
        raw = encoded(p)
        s = snapshot()
        report = self.run_report(p, s)
        matches = lambda data, allowed=ALL, raw=raw: preflight.binding_matches(
            report, raw, sha(raw), data, allowed, self.root)
        self.assertTrue(matches(s))
        for field, value in (("head", "3" * 40), ("base", "4" * 40), ("tree", "d" * 64),
                             ("environment", "e" * 64), ("repository", "other/project"),
                             ("dependencies", {"lock": "f" * 64}),
                             ("changes", [{"status": "M", "path": "docs/page.md"}])):
            with self.subTest(field=field):
                self.assertFalse(matches({**s, field: value}))
        self.assertFalse(matches(s, ["unit"]))
        p["scope"] = "changed policy"
        self.assertFalse(matches(s, raw=encoded(p)))
        (self.root / "checks.py").write_bytes(b"changed")
        self.assertFalse(matches(s))

    def test_check_mutation_and_known_failure_remain_visible(self):
        def mutate(argv, cwd, timeout_ms):
            (cwd / "checks.py").write_bytes(b"changed")
            return preflight.CommandResult(1, stderr=b"assertion failed")

        result = self.run_report(policy(), snapshot(), runner=mutate)
        self.assertEqual("FAIL", result["status"])
        self.assertEqual(["changed-input", "check-failed"], [r["code"] for r in result["reasons"]])

    def test_real_runner_and_cli_use_pins_and_classify_exit_codes(self):
        p = policy()
        p["checks"][0]["argv"][-1] = "fail"
        result = preflight.preflight(encoded(p), sha(encoded(p)), snapshot(), ALL, self.root)
        self.assertEqual("FAIL", result["status"])
        self.assertEqual(["checked fail"], result["checks"][0]["stdout"]["excerpt"].splitlines())
        p = policy()
        policy_file, snapshot_file = self.root / "policy.json", self.root / "snapshot.json"
        policy_file.write_bytes(encoded(p))
        snapshot_file.write_bytes(encoded(snapshot()))
        command = [sys.executable, "-I", "-B", str(SCRIPT), "--policy", str(policy_file),
                   "--policy-sha256", sha(policy_file.read_bytes()), "--snapshot", str(snapshot_file),
                   "--snapshot-sha256", sha(snapshot_file.read_bytes()), "--repo", str(self.root),
                   "--allow-check", "unit"]
        completed = subprocess.run(command, capture_output=True, text=True, check=False)
        self.assertEqual(0, completed.returncode, completed.stderr + completed.stdout)
        self.assertEqual("PASS", json.loads(completed.stdout)["status"])
        command[command.index("--snapshot-sha256") + 1] = "0" * 64
        completed = subprocess.run(command, capture_output=True, text=True, check=False)
        self.assertEqual(2, completed.returncode)
        self.assertEqual("HOLD", json.loads(completed.stdout)["status"])

    def test_duplicate_json_and_unclassified_command_errors_hold(self):
        raw = encoded(policy()).replace(b'"version":1', b'"version":1,"version":1')
        result = preflight.preflight(raw, sha(raw), snapshot(), ALL, self.root, runner=FakeRunner())
        self.assertEqual("HOLD", result["status"])
        self.assertIn("duplicate JSON key", result["reasons"][0]["detail"])
        for error in ("timeout", "output-limit", "incomplete-output"):
            with self.subTest(error=error):
                runner = FakeRunner({"unit": preflight.CommandResult(None, error=error)})
                result = self.run_report(policy(), snapshot(), runner=runner)
                self.assertEqual("HOLD", result["status"])
                self.assertEqual(error, result["reasons"][0]["detail"])

    def test_real_timeout_and_output_limit_hold(self):
        cases = [(b"import time\ntime.sleep(5)\n", 100, "timeout"),
                 (b"import sys\nsys.stdout.buffer.write(b'x' * 1100000)\n", 5000, "output-limit")]
        for source, timeout, error in cases:
            with self.subTest(error=error):
                (self.root / "checks.py").write_bytes(source)
                p = policy()
                p["files"]["checks.py"] = sha(source)
                p["checks"][0]["timeoutMs"] = timeout
                result = preflight.preflight(encoded(p), sha(encoded(p)), snapshot(), ALL, self.root)
                self.assertEqual("HOLD", result["status"])
                self.assertEqual(error, result["reasons"][0]["detail"])


if __name__ == "__main__":
    unittest.main()
