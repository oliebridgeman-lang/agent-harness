#!/usr/bin/env python3
"""Run the repository's Python assurance checks with isolated test modules."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z_0-9]*(?:\.[A-Za-z_][A-Za-z_0-9]*)*\Z")
SHA = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})\Z")
STATUSES = ("passed", "failed", "blocked", "unsupported")


def host_name():
    return {"win32": "windows", "darwin": "macos", "linux": "linux"}.get(sys.platform, "unknown")


def run_command(args, root, timeout):
    try:
        return subprocess.run(args, cwd=root, capture_output=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None


def version(command, root):
    if not shutil.which(command):
        return None
    result = run_command([command, "--version"], root, 10)
    if result is None or result.returncode:
        return None
    match = re.search(rb"\d+\.\d+(?:\.\d+)*(?:\.windows\.\d+)?", result.stdout)
    return match[0].decode("ascii") if match else None


def identity(root):
    head = run_command(["git", "rev-parse", "HEAD"], root, 10)
    sha = head.stdout.decode("ascii", "replace").strip() if head and not head.returncode else ""
    status = run_command(["git", "status", "--porcelain=v1", "-z", "--untracked-files=normal"], root, 10)
    lock = root / "package-lock.json"
    try:
        digest = hashlib.sha256(lock.read_bytes()).hexdigest()
    except OSError:
        digest = None
    return {
        "os": host_name(), "python": platform.python_version(), "git": version("git", root),
        "node": version("node", root), "lock_sha256": digest,
        "sha": sha if SHA.fullmatch(sha) else None,
        "clean": None if status is None or status.returncode else not bool(status.stdout),
    }


def flatten(suite):
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from flatten(test)
        else:
            yield test


PLATFORM_SKIPS = (
    ("test_acceptance.AcceptanceTests.test_clean_submodules_stay_ready_when_git_translates_foreach_output",
     "the git shim is a POSIX shell script", "windows", "POSIX shell required"),
    ("test_acceptance.AcceptanceTests.test_clean_submodule_path_ending_in_a_space_stays_ready",
     "Windows cannot create a path ending in a space", "windows", "trailing-space paths unavailable"),
    ("test_audit.AuditTests.test_inherited_pipe_holder_is_bounded_and_killed",
     "Linux process-group liveness proof", "nonlinux", "Linux process groups required"),
    ("test_run_lane.RunLaneTests.", "verified process inventory requires Linux", "nonlinux",
     "Linux process inventory required"),
    ("test_control_cli.PtyRecipeTests.test_reads_response_after_sending_help",
     "PTY recipe needs a POSIX terminal", "windows", "POSIX terminal required"),
    ("test_control_cli.PtyRecipeTests.test_missing_readiness_or_reply_fails",
     "PTY recipe needs a POSIX terminal", "windows", "POSIX terminal required"),
)

CAPABILITY_BLOCKS = {
    "test_review_upstream.EvidenceTests.test_symlink_local_evidence_is_rejected_not_followed": ("Windows symlink privilege unavailable", "Windows symlink privilege unavailable"),
    "test_worktree_audit.WorktreeAuditTests.test_symlinked_repository_and_receipt_paths_match_and_report_canonical_paths": ("Windows symlink privilege unavailable", "Windows symlink privilege unavailable"),
    "test_acceptance.AcceptanceTests.test_case_aliases_share_declaration_run_and_store": ("volume is case-sensitive", "case-insensitive volume unavailable"),
    "test_acceptance.AcceptanceTests.test_case_distinct_worktrees_do_not_share_evidence": ("volume is case-insensitive", "case-sensitive volume unavailable"),
    "test_acceptance.AcceptanceTests.test_legacy_alias_record_is_reused_when_binding_is_provable": ("volume is case-sensitive", "case-insensitive volume unavailable"),
    "test_acceptance.AcceptanceTests.test_link_escaping_root_is_rejected": ("Windows directory junction unavailable", "Windows directory junction unavailable"),
    "test_acceptance.AcceptanceTests.test_source_store_link_with_missing_descendant_is_rejected": ("Windows directory junction unavailable", "Windows directory junction unavailable"),
    "test_acceptance.AcceptanceTests.test_valid_symlink_working_directory": ("Windows symlink privilege unavailable", "Windows symlink privilege unavailable"),
}


def skip_status(reason, test_id):
    host = host_name()
    if test_id in CAPABILITY_BLOCKS and CAPABILITY_BLOCKS[test_id][0] == reason:
        return "blocked", CAPABILITY_BLOCKS[test_id][1]
    for target_id, expected, target_host, label in PLATFORM_SKIPS:
        matches = test_id.startswith(target_id) if target_id.endswith(".") else test_id == target_id
        if matches and reason == expected and (host == target_host or (target_host == "nonlinux" and host != "linux")):
            return "unsupported", label
    return "blocked", "unclassified skip; rerun the test for details"


class Results(unittest.TestResult):
    def __init__(self):
        super().__init__()
        self.rows = {}
        self.fixture_problem = False
        self.fixture_failed = False

    def record(self, test, status, reason, skipped=False):
        key = test.id()
        if not IDENTIFIER.fullmatch(key):
            self.fixture_problem = True
            self.fixture_failed |= status == "failed"
            return
        priority = {"passed": 0, "unsupported": 1, "blocked": 2, "failed": 3}
        if key not in self.rows or priority[status] > priority[self.rows[key]["status"]]:
            self.rows[key] = {"id": key, "status": status, "reason": reason, "skipped": skipped}

    def addSuccess(self, test):
        super().addSuccess(test)
        self.record(test, "passed", "assertions passed")

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self.record(test, "failed", "assertion failed")

    def addError(self, test, err):
        super().addError(test, err)
        self.record(test, "failed", "test or fixture raised an error")

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        test = getattr(test, "test_case", test)
        self.record(test, *skip_status(reason, test.id()), skipped=True)

    def addExpectedFailure(self, test, err):
        super().addExpectedFailure(test, err)
        self.record(test, "blocked", "expected failure does not establish coverage")

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        self.record(test, "failed", "unexpected success")

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err is not None:
            self.record(test, "failed", "subtest failed")


def worker(root, operation, module, output):
    sys.dont_write_bytecode = True
    tests = root / "scripts" / "tests"
    sys.path.insert(0, str(tests))
    loader = unittest.TestLoader()
    suite = (loader.loadTestsFromName(module) if module else
             loader.discover(str(tests)))
    cases = list(flatten(suite))
    ids = [case.id() for case in cases if type(case).__name__ != "_FailedTest"]
    data = {"ids": ids, "discovery_errors": len(loader.errors)}
    if operation == "run" and not loader.errors:
        result = Results()
        suite.run(result)
        data.update(rows=list(result.rows.values()), fixture_problem=result.fixture_problem,
                    fixture_failed=result.fixture_failed)
    output.write_text(json.dumps(data), encoding="utf-8")


def call_worker(root, operation, module, timeout):
    with tempfile.TemporaryDirectory(prefix="harness-tests-") as temp:
        output = Path(temp) / "result.json"
        args = [sys.executable, str(Path(__file__).resolve()), "_worker", str(root),
                operation, module or "", str(output)]
        try:
            result = subprocess.run(args, cwd=root, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, timeout=timeout, check=False)
            if result.returncode:
                return None
            return json.loads(output.read_text(encoding="utf-8"))
        except (OSError, ValueError, subprocess.TimeoutExpired):
            return None


def inventory(root):
    tests = root / "scripts" / "tests"
    return sorted(".".join(path.relative_to(tests).with_suffix("").parts)
                  for path in tests.rglob("test*.py") if path.is_file())


def counts(rows):
    result = {status: sum(row["status"] == status for row in rows) for status in STATUSES}
    result["skips"] = sum(row.get("skipped", False) for row in rows)
    return result


def assess(root, module, timeout):
    info = identity(root)
    problems = []
    if info["os"] == "unknown":
        problems.append("unsupported host")
    for key in ("sha", "git", "node", "lock_sha256"):
        if info[key] is None:
            problems.append(f"missing {key}")
    if info["clean"] is not True:
        problems.append("worktree is dirty or cleanliness is unknown")
    check = run_command([sys.executable, "scripts/check.py"], root, timeout)
    check_exit = check.returncode if check is not None else None
    if check_exit is None:
        problems.append("validator could not run or timed out")
    expected = inventory(root)
    if not expected or any(not IDENTIFIER.fullmatch(name) for name in expected):
        problems.append("test inventory empty or invalid")
    if module and module not in expected:
        problems.append("requested module missing")
    selected = [module] if module and module in expected else ([] if module else expected)
    discovery = call_worker(root, "discover", module, timeout) if selected else None
    if discovery is None:
        problems.append("discovery did not complete")
        discovered_ids = []
    else:
        discovered_ids = discovery["ids"]
        if discovery["discovery_errors"]:
            problems.append("discovery imports failed")
    if len(set(discovered_ids)) != len(discovered_ids) or any(
            not IDENTIFIER.fullmatch(test_id) for test_id in discovered_ids):
        problems.append("duplicate or invalid test IDs")
    grouped = {name: [] for name in selected}
    for test_id in discovered_ids:
        if not IDENTIFIER.fullmatch(test_id):
            continue
        owners = [name for name in selected if test_id.startswith(name + ".")]
        if len(owners) != 1:
            problems.append("discovered test has unknown module")
        else:
            grouped[owners[0]].append(test_id)
    modules = {}
    rows = []
    fixture_failed = False
    for name, ids in grouped.items():
        if not ids:
            modules[name] = {"status": "blocked", "reason": "no tests discovered"}
            problems.append("module has no discovered tests")
            continue
        execution = call_worker(root, "run", name, timeout)
        if (execution is None or execution.get("discovery_errors") or execution.get("ids") != ids
                or "rows" not in execution):
            modules[name] = {"status": "blocked", "reason": "module failed to run or collection changed"}
            problems.append("module execution incomplete")
            continue
        by_id = {row["id"]: row for row in execution["rows"]}
        if execution["fixture_problem"] or set(by_id) - set(ids):
            problems.append("module fixture failed")
        fixture_failed |= execution["fixture_failed"]
        module_rows = [by_id.get(test_id, {"id": test_id, "status": "blocked",
                       "reason": "test did not run", "skipped": False}) for test_id in ids]
        rows.extend(module_rows)
        modules[name] = {"counts": counts(module_rows)}
    totals = counts(rows)
    if not totals["passed"]:
        problems.append("no passing test results")
    if identity(root) != info:
        problems.append("checkout or tool identity changed during the run")
    if check_exit not in (0, None) or totals["failed"] or fixture_failed:
        disposition = "failed"
    elif problems or totals["blocked"]:
        disposition = "blocked"
    else:
        disposition = "passed"
    return {"schema": 1, "identity": info, "scope": "targeted" if module else "full",
            "disposition": disposition, "full_claim": disposition == "passed" and not module,
            "validator": {"command": "python scripts/check.py", "exit": check_exit},
            "discovery": {"command": "python -m unittest discover -s scripts/tests",
                          "modules": modules},
            "counts": totals, "tests": rows, "problems": sorted(set(problems))}


def verify_report(root, path, timeout):
    problems = []
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
        current = identity(root)
        if (report["identity"] != current or current["clean"] is not True
                or any(current[key] is None for key in ("sha", "git", "node", "lock_sha256"))):
            problems.append("receipt identity differs or checkout is not clean")
        if (report["schema"] != 1 or report["scope"] != "full" or not report["full_claim"]
                or report["disposition"] != "passed" or report["problems"]
                or report["validator"]["exit"] != 0):
            problems.append("receipt does not claim a successful full Python run")
        modules = inventory(root)
        discovery = call_worker(root, "discover", "", timeout)
        if (not modules or set(report["discovery"]["modules"]) != set(modules)
                or not discovery or discovery["discovery_errors"]):
            problems.append("discovery could not establish complete coverage")
        else:
            ids = discovery["ids"]
            rows = report["tests"]
            if (not ids or len(set(ids)) != len(ids) or [row["id"] for row in rows] != ids
                    or any(not any(test_id.startswith(name + ".") for test_id in ids)
                           for name in modules)):
                problems.append("receipt test IDs differ from current discovery")
            if any(report["discovery"]["modules"][name] != {
                    "counts": counts([row for row in rows if row["id"].startswith(name + ".")])}
                   for name in modules):
                problems.append("receipt module counts differ from test results")
            if (report["counts"] != counts(rows) or any(row["status"] not in ("passed", "unsupported")
                    or (row["status"] == "passed" and row["skipped"])
                    or (row["status"] == "unsupported" and
                        (not row["skipped"] or not any(skip_status(reason, row["id"]) == ("unsupported", row["reason"])
                                                       for _, reason, _, _ in PLATFORM_SKIPS))) for row in rows)):
                problems.append("receipt has incomplete or inconsistent results")
            if not counts(rows)["passed"]:
                problems.append("receipt has no passing test results")
    except (OSError, ValueError, TypeError, KeyError):
        problems.append("invalid or unreadable receipt")
    return {"verified": not problems, "problems": problems}


def main():
    if sys.argv[1:2] == ["_worker"]:
        _, _, root, operation, module, output = sys.argv
        worker(Path(root), operation, module, Path(output))
        return 0
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT, help="repository root")
    parser.add_argument("--module", help="run one discovered module by name; never a full claim")
    parser.add_argument("--timeout", type=int, default=1200, help="seconds per command (1–3600)")
    parser.add_argument("--report", type=Path, help="write a new JSON receipt; existing files are refused")
    parser.add_argument("--verify-report", type=Path, help="check a full receipt against this checkout")
    args = parser.parse_args()
    if not 1 <= args.timeout <= 3600:
        parser.error("--timeout must be between 1 and 3600 seconds")
    if args.module and not IDENTIFIER.fullmatch(args.module):
        parser.error("--module must be a Python module name")
    if args.verify_report:
        if args.module or args.report:
            parser.error("--verify-report cannot be combined with --module or --report")
        result = verify_report(args.root.resolve(), args.verify_report, args.timeout)
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0 if result["verified"] else 1
    report = assess(args.root.resolve(), args.module, args.timeout)
    encoded = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.report:
        try:
            with args.report.open("x", encoding="utf-8") as output:
                output.write(encoded)
        except OSError:
            parser.error("cannot create report; choose a new writable file")
    print(encoded, end="")
    return 0 if report["disposition"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
