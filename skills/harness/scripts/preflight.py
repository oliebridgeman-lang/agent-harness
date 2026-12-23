#!/usr/bin/env python3
"""Run only independently pinned, explicitly permitted preflight checks."""

import argparse
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading


SHA256 = re.compile(r"[0-9a-f]{64}\Z")
REVISION = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})\Z")
IDENTIFIER = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
PLATFORMS = {"linux", "darwin", "win32"}
OUTPUT_LIMIT = 1024 * 1024
EXCERPT_LIMIT = 2048


class Invalid(ValueError):
    """An input cannot establish safe coverage."""


def require(condition, message):
    if not condition:
        raise Invalid(message)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode("ascii")


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"duplicate JSON key {key}")
        result[key] = value
    return result


def parse_json(data):
    try:
        return json.loads(data, object_pairs_hook=unique_object,
                          parse_constant=lambda _: require(False, "invalid JSON number"))
    except (UnicodeError, ValueError) as exc:
        raise Invalid(f"invalid JSON: {exc}") from exc


def fields(value, required, optional=()):
    require(type(value) is dict and set(required) <= value.keys()
            and value.keys() <= set(required) | set(optional),
            f"expected fields {', '.join(required)}")


def text(value):
    return type(value) is str and bool(value.strip()) and "\0" not in value


def digest(value):
    return type(value) is str and SHA256.fullmatch(value) is not None


def identifier(value):
    return type(value) is str and IDENTIFIER.fullmatch(value) is not None


def strings(value, predicate, *, empty=False):
    return (type(value) is list and (empty or bool(value))
            and all(predicate(item) for item in value) and len(set(value)) == len(value))


def repo_path(value):
    return (text(value) and "\\" not in value and not value.startswith("/")
            and not re.match(r"[A-Za-z]:", value)
            and all(part not in ("", ".", "..") for part in value.split("/"))
            and all(ord(char) >= 32 for char in value))


def pattern(value):
    return value == "*" or (type(value) is str and repo_path(value.removesuffix("/")))


def matches(path, rule):
    return rule == "*" or (path.startswith(rule) if rule.endswith("/") else path == rule)


def load_policy(raw, pin):
    require(digest(pin) and sha256(raw) == pin, "trusted policy digest missing or mismatched")
    policy = parse_json(raw)
    fields(policy, ("version", "scope", "checks", "paths", "shared", "full", "questions", "files"))
    require(type(policy["version"]) is int and policy["version"] == 1 and text(policy["scope"]),
            "invalid policy version or scope")
    checks = policy["checks"]
    require(type(checks) is list and bool(checks), "policy needs checks")
    ids = set()
    for check in checks:
        fields(check, ("id", "argv", "timeoutMs", "failCodes", "platforms", "requires"),
               ("toolSha256",))
        require(identifier(check["id"]) and check["id"] not in ids, "invalid or duplicate check ID")
        ids.add(check["id"])
        argv = check["argv"]
        require(type(argv) is list and bool(argv) and text(argv[0])
                and all(type(arg) is str and "\0" not in arg for arg in argv),
                f"{check['id']} has invalid argv")
        tool = argv[0]
        require((tool == "@python" and "toolSha256" not in check)
                or (Path(tool).is_absolute() and digest(check.get("toolSha256"))),
                f"{check['id']} needs @python or an absolute pinned tool")
        require(type(check["timeoutMs"]) is int and 1 <= check["timeoutMs"] <= 3600000,
                f"{check['id']} has invalid timeout")
        fail = check["failCodes"]
        require(type(fail) is list and all(type(code) is int and 0 < code <= 255 for code in fail)
                and len(set(fail)) == len(fail), f"{check['id']} has invalid failure codes")
        require(strings(check["platforms"], lambda p: p in PLATFORMS)
                and strings(check["requires"], identifier, empty=True),
                f"{check['id']} has invalid prerequisites")
    require(type(policy["paths"]) is list, "invalid path map")
    seen = set()
    for entry in policy["paths"]:
        fields(entry, ("path", "checkIds"))
        rule, selected = entry["path"], entry["checkIds"]
        require(pattern(rule) and rule != "*" and rule not in seen
                and strings(selected, lambda i: i in ids), "invalid or duplicate path mapping")
        seen.add(rule)
    require(strings(policy["shared"], pattern, empty=True), "invalid shared paths")
    require(strings(policy["full"], lambda i: i in ids, empty=True)
            and (not policy["full"] or set(policy["full"]) == ids),
            "full suite must include every declared check")
    require(type(policy["questions"]) is list, "invalid questions")
    questions = set()
    for question in policy["questions"]:
        fields(question, ("id", "paths", "question"))
        require(identifier(question["id"]) and question["id"] not in questions
                and strings(question["paths"], pattern) and text(question["question"]),
                "invalid or duplicate semantic question")
        questions.add(question["id"])
    require(type(policy["files"]) is dict
            and all(repo_path(path) and digest(value) for path, value in policy["files"].items()),
            "invalid pinned check files")
    for check in checks:
        argv = check["argv"]
        require(len(argv) >= 2 and not argv[1].startswith("-")
                and repo_path(argv[1]) and argv[1].endswith(".py")
                and argv[1] in policy["files"],
                f"{check['id']} must pin a direct repository Python script")
    return policy


def load_snapshot(snapshot):
    fields(snapshot, ("version", "repository", "head", "base", "tree", "environment",
                      "dependencies", "changes"))
    require(type(snapshot["version"]) is int and snapshot["version"] == 1
            and text(snapshot["repository"]), "invalid snapshot version or repository")
    require(all(type(snapshot[key]) is str and REVISION.fullmatch(snapshot[key])
                for key in ("head", "base"))
            and all(digest(snapshot[key]) for key in ("tree", "environment")),
            "missing revision, tree or environment evidence")
    deps = snapshot["dependencies"]
    require(type(deps) is dict and all(identifier(k) and digest(v) for k, v in deps.items()),
            "invalid dependency evidence")
    require(type(snapshot["changes"]) is list, "invalid changes")
    changes = set()
    for change in snapshot["changes"]:
        require(type(change) is dict and "status" in change, "invalid change")
        status = change["status"]
        if status == "R":
            fields(change, ("status", "from", "to"))
            require(repo_path(change["from"]) and repo_path(change["to"]), "invalid rename paths")
            changes.update((("D", change["from"]), ("A", change["to"])))
        else:
            fields(change, ("status", "path"))
            require(status in ("M", "A", "D", "T") and repo_path(change["path"]),
                    "invalid change status or path")
            changes.add((status, change["path"]))
    return {**snapshot, "changes": sorted(changes)}


def select(policy, changes):
    paths = sorted({path for _, path in changes})
    fallback = set()
    selected = set()
    for status, path in changes:
        if status != "M":
            fallback.add("changed-path-shape")
        if any(matches(path, rule) for rule in policy["shared"]):
            fallback.add("shared-path")
        mapped = [entry for entry in policy["paths"] if matches(path, entry["path"])]
        if not mapped:
            fallback.add("unmapped-path")
        for entry in mapped:
            selected.update(entry["checkIds"])
    if fallback:
        selected = set(policy["full"])
    ordered = [check["id"] for check in policy["checks"] if check["id"] in selected]
    questions = [question for question in policy["questions"]
                 if any(matches(path, rule) for path in paths for rule in question["paths"])]
    return paths, sorted(fallback), ordered, questions


def file_digest(path):
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def resolve_tool(check, root):
    name = check["argv"][0]
    tool = Path(sys.executable if name == "@python" else name).resolve(strict=True)
    require(tool.is_file() and os.access(tool, os.X_OK), "tool unavailable")
    require(not tool.is_relative_to(root), "tool must be outside the repository")
    require(tool == Path(sys.executable).resolve(strict=True), "only the current Python interpreter is supported")
    actual = file_digest(tool)
    require(name == "@python" or actual == check["toolSha256"], "tool digest mismatch")
    argv = (str(tool), "-I", "-B", *check["argv"][1:])
    return argv, actual


def verify_files(policy, root):
    for name, expected in sorted(policy["files"].items()):
        try:
            file = (root / name).resolve(strict=True)
            require(file.is_relative_to(root) and file.is_file(), "file outside repository")
            require(file_digest(file) == expected, "file digest mismatch")
        except (OSError, Invalid) as exc:
            raise Invalid(f"pinned check file {name}: {exc}") from exc


@dataclass(frozen=True)
class CommandResult:
    exit_code: int | None
    stdout: bytes = b""
    stderr: bytes = b""
    error: str | None = None


def child_environment():
    return {"SystemRoot": os.environ["SystemRoot"]} if "SystemRoot" in os.environ else {}


def _run_command(argv, cwd, timeout_ms):
    env = child_environment()
    process = subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, shell=False)
    buffers = [bytearray(), bytearray()]
    overflow = threading.Event()

    def read_stream(stream, buffer):
        with stream:
            while chunk := stream.read(8192):
                remaining = OUTPUT_LIMIT - len(buffer)
                buffer.extend(chunk[:remaining])
                if len(chunk) > remaining:
                    overflow.set()
                    try:
                        process.kill()
                    except OSError:
                        pass
                    return

    threads = [threading.Thread(target=read_stream, args=(stream, buffer), daemon=True)
               for stream, buffer in zip((process.stdout, process.stderr), buffers)]
    for thread in threads:
        thread.start()
    error = None
    try:
        process.wait(timeout=timeout_ms / 1000)
    except subprocess.TimeoutExpired:
        error = "timeout"
        process.kill()
        process.wait()
    for thread in threads:
        thread.join(timeout=1)
    if overflow.is_set():
        error = "output-limit"
    elif any(thread.is_alive() for thread in threads):
        error = "incomplete-output"
    return CommandResult(process.returncode, bytes(buffers[0]), bytes(buffers[1]), error)


def output_evidence(data):
    return {"sha256": sha256(data), "bytes": len(data),
            "excerpt": data[:EXCERPT_LIMIT].decode("utf-8", errors="replace"),
            "truncated": len(data) > EXCERPT_LIMIT}


def reason(code, detail, **identity):
    return {"code": code, "detail": detail, **identity}


def prepare(policy_raw, policy_sha256, snapshot, allowed_checks, repo_root, *, full_suite=False):
    policy = load_policy(policy_raw, policy_sha256)
    snapshot = load_snapshot(snapshot)
    require(type(full_suite) is bool, "invalid full suite selection")
    require(strings(allowed_checks, identifier, empty=True), "invalid check permissions")
    root = Path(repo_root).resolve(strict=True)
    require(root.is_dir(), "repository root unavailable")
    paths, fallback, ids, questions = select(policy, snapshot["changes"])
    if full_suite:
        ids = [check["id"] for check in policy["checks"] if check["id"] in policy["full"]]
        fallback = sorted(set(fallback) | {"requested-full-suite"})
    holds = []
    if not ids:
        holds.append(reason("coverage", "No approved complete check set covers this change"))
    checks = {check["id"]: check for check in policy["checks"]}
    tools = {}
    for check_id in ids:
        check = checks[check_id]
        if check_id not in allowed_checks:
            holds.append(reason("permission", "Check execution is not permitted", checkId=check_id))
        if sys.platform not in check["platforms"]:
            holds.append(reason("platform", "Check does not support this platform", checkId=check_id))
        for dep in check["requires"]:
            if dep not in snapshot["dependencies"]:
                holds.append(reason("dependency", f"Missing dependency evidence: {dep}", checkId=check_id))
        if check_id in allowed_checks and sys.platform in check["platforms"]:
            try:
                tools[check_id] = resolve_tool(check, root)
            except (OSError, Invalid) as exc:
                holds.append(reason("tool", str(exc), checkId=check_id))
    if ids and not holds:
        try:
            verify_files(policy, root)
        except Invalid as exc:
            holds.append(reason("check-file", str(exc)))
    binding = sha256(canonical({"policy": policy_sha256, "snapshot": snapshot,
                                "fullSuite": full_suite,
                                "platform": sys.platform, "python": sys.version,
                                "childEnvironment": child_environment(),
                                "allowedChecks": sorted(allowed_checks),
                                "root": sha256(os.fsencode(root)),
                                "tools": {i: sha256(canonical(tools[i])) for i in sorted(tools)}}))
    return policy, root, paths, fallback, ids, questions, holds, tools, binding


def preflight(policy_raw, policy_sha256, snapshot, allowed_checks, repo_root, *, runner=_run_command,
              full_suite=False):
    """Return a local report. Inputs and permission must come from a trusted caller."""
    report = {"version": 1, "status": "HOLD", "scope": None, "binding": None,
              "paths": [], "selectionReasons": [], "checkIds": [], "checks": [],
              "questions": [], "reasons": []}
    try:
        (policy, root, paths, fallback, ids, questions, holds, tools, binding) = prepare(
            policy_raw, policy_sha256, snapshot, allowed_checks, repo_root, full_suite=full_suite)
    except (Invalid, OSError, TypeError, ValueError) as exc:
        report["reasons"].append(reason("input", str(exc)))
        return report
    report.update(scope=policy["scope"], binding=binding, paths=paths,
                  selectionReasons=fallback, checkIds=ids,
                  questions=[{"id": q["id"], "question": q["question"]} for q in questions])
    report["reasons"].extend(holds)
    if not holds:
        checks = {check["id"]: check for check in policy["checks"]}
        for check_id in ids:
            check = checks[check_id]
            try:
                verify_files(policy, root)
                argv, tool_hash = resolve_tool(check, root)
                require(tool_hash == tools[check_id][1] and argv == tools[check_id][0],
                        "tool changed during preflight")
                result = runner(argv, root, check["timeoutMs"])
            except (OSError, Invalid, subprocess.TimeoutExpired) as exc:
                result = CommandResult(None, error=str(exc))
            try:
                verify_files(policy, root)
                require(resolve_tool(check, root) == tools[check_id], "tool changed during preflight")
            except (OSError, Invalid) as exc:
                report["reasons"].append(reason("changed-input", str(exc), checkId=check_id))
                if not result.error and result.exit_code == 0:
                    result = CommandResult(None, result.stdout, result.stderr, "Check inputs changed during execution")
            if result.error or result.exit_code is None:
                status = "HOLD"
                report["reasons"].append(reason("execution", result.error or "Missing exit code", checkId=check_id))
            elif result.exit_code == 0:
                status = "PASS"
            elif result.exit_code in check["failCodes"]:
                status = "FAIL"
                report["reasons"].append(reason("check-failed", "Declared assertion failed", checkId=check_id))
            else:
                status = "HOLD"
                report["reasons"].append(reason("exit-code", f"Unclassified exit code {result.exit_code}", checkId=check_id))
            report["checks"].append({"id": check_id, "status": status, "exitCode": result.exit_code,
                                     "stdout": output_evidence(result.stdout),
                                     "stderr": output_evidence(result.stderr)})
    for question in questions:
        report["reasons"].append(reason("semantic-review", question["question"], questionId=question["id"]))
    states = {check["status"] for check in report["checks"]}
    if "FAIL" in states:
        report["status"] = "FAIL"
    elif holds or "HOLD" in states:
        report["status"] = "HOLD"
    elif questions:
        report["status"] = "REVIEW"
    elif ids and len(report["checks"]) == len(ids) and states == {"PASS"}:
        report["status"] = "PASS"
    return report


def binding_matches(report, policy_raw, policy_sha256, snapshot, allowed_checks, repo_root, *, full_suite=False):
    """Compare current inputs only. The caller must authenticate the report separately."""
    try:
        (_, _, _, _, ids, _, holds, _, binding) = prepare(
            policy_raw, policy_sha256, snapshot, allowed_checks, repo_root, full_suite=full_suite)
        return (not holds and type(report) is dict and report.get("binding") == binding
                and report.get("checkIds") == ids)
    except (Invalid, OSError, TypeError, ValueError):
        return False


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--policy", required=True, type=Path)
    parser.add_argument("--policy-sha256", required=True)
    parser.add_argument("--snapshot", required=True, type=Path)
    parser.add_argument("--snapshot-sha256", required=True)
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--allow-check", action="append", default=[])
    parser.add_argument("--full-suite", action="store_true")
    args = parser.parse_args(argv)
    try:
        raw = args.snapshot.read_bytes()
        require(digest(args.snapshot_sha256) and sha256(raw) == args.snapshot_sha256,
                "trusted snapshot digest missing or mismatched")
        report = preflight(args.policy.read_bytes(), args.policy_sha256, parse_json(raw),
                           args.allow_check, args.repo, full_suite=args.full_suite)
    except (OSError, Invalid) as exc:
        report = {"version": 1, "status": "HOLD", "reasons": [reason("input", str(exc))]}
    print(json.dumps(report, sort_keys=True, indent=2))
    return {"PASS": 0, "FAIL": 1, "HOLD": 2, "REVIEW": 3}[report["status"]]


if __name__ == "__main__":
    sys.exit(main())
