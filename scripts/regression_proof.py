#!/usr/bin/env python3
"""Run a pinned behavioral assertion against a fix and its negative control."""

import argparse
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tempfile
import types
import unittest


class Hold(Exception):
    pass


class Invalid(Exception):
    pass


def text_bytes(data):
    return data.replace(b"\r\n", b"\n")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def git(repo, *args):
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="", GIT_TERMINAL_PROMPT="0")
    try:
        result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, timeout=30, env=env)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Hold(f"git unavailable: {exc}") from exc
    if result.returncode:
        raise Hold(f"git {args[0]} failed: {result.stderr.decode('utf-8', 'replace').strip()}")
    return result.stdout


def relative(value):
    return (isinstance(value, str) and bool(value) and "\\" not in value and ":" not in value
            and not PurePosixPath(value).is_absolute() and ".." not in PurePosixPath(value).parts
            and value != ".")


def unique_object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise Hold(f"duplicate policy key: {key}")
        value[key] = item
    return value


def read_policy(path, expected):
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise Hold("a trusted policy SHA-256 is required")
    data = text_bytes(path.read_bytes())
    if digest(data) != expected:
        raise Hold("policy digest changed; independent review is required")
    try:
        policy = json.loads(data, object_pairs_hook=unique_object)
    except (ValueError, UnicodeError) as exc:
        raise Hold(f"invalid policy JSON: {exc}") from exc
    fields = {"version", "mode", "surface", "assertion", "assertionSha256", "source", "base", "fixed",
              "cases", "focus", "failure"}
    if not isinstance(policy, dict) or policy.get("mode") not in ("fix", "feature"):
        raise Hold("policy needs fix or feature mode")
    if policy["mode"] == "feature":
        fields.add("mutant")
    if policy.get("surface") == "cli":
        fields.add("cli")
    if set(policy) != fields or type(policy["version"]) is not int or policy["version"] != 1:
        raise Hold("invalid policy fields or version")
    if policy["surface"] not in ("unit", "cli", "ui"):
        raise Hold("surface must be unit, cli or ui")
    if not all(relative(policy[key]) for key in ("assertion", "source")):
        raise Hold("policy paths must be repository relative")
    if not re.fullmatch(r"[0-9a-f]{64}", str(policy["assertionSha256"])):
        raise Hold("invalid assertion digest")
    revisions = [policy[key] for key in ("base", "fixed")]
    if policy["mode"] == "feature":
        revisions.append(policy["mutant"])
    if (any(not isinstance(rev, str) or not re.fullmatch(r"[0-9a-f]{40}", rev) for rev in revisions)
            or len(set(revisions)) != len(revisions)):
        raise Hold("policy revisions must be distinct full commit IDs")
    cases = policy["cases"]
    if (not isinstance(cases, list) or len(cases) < 2
            or any(not isinstance(case, str) or not re.fullmatch(r"\w+\.test_\w+", case) for case in cases)
            or len(set(cases)) != len(cases) or policy["focus"] not in cases
            or not isinstance(policy["failure"], str) or not policy["failure"]):
        raise Hold("policy needs a focus, adjacent cases and an exact failure message")
    if policy["surface"] == "cli":
        cli = policy["cli"]
        roles = ("fixed", "negative", "base") if policy["mode"] == "feature" else ("fixed", "negative")
        if (not isinstance(cli, dict) or set(cli) != {"arguments", *roles}
                or not isinstance(cli["arguments"], list) or not all(isinstance(x, str) for x in cli["arguments"])
                or any(not isinstance(cli[k], dict) or set(cli[k]) != {"exitCode", "stdout", "stderr"}
                       or type(cli[k]["exitCode"]) is not int
                       or not all(isinstance(cli[k][s], str) for s in ("stdout", "stderr"))
                       for k in roles) or any(cli["fixed"] == cli[k] for k in roles if k != "fixed")):
            raise Hold("CLI policy needs distinct reviewed outputs and exit codes")
    return policy


def worker(assertion, source, state):
    os.environ["REGRESSION_STATE_DIR"] = state
    captured_out, captured_err = io.StringIO(), io.StringIO()
    outcomes = []
    surface_calls = []
    active_case = None

    def run_cli(arguments):
        command = [sys.executable, "-I", source, *arguments]
        result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", timeout=30)
        observation = {"case": active_case, "command": command, "exitCode": result.returncode,
                       "stdout": result.stdout, "stderr": result.stderr}
        surface_calls.append(observation)
        return observation

    class Result(unittest.TestResult):
        def startTest(self, test):
            nonlocal active_case
            active_case = case_id(test)
            super().startTest(test)

        def stopTest(self, test):
            nonlocal active_case
            super().stopTest(test)
            active_case = None

        def addSuccess(self, test):
            outcomes.append({"id": case_id(test), "status": "PASS"})

        def addFailure(self, test, error):
            frames = []
            trace = error[2]
            while trace:
                frames.append(trace.tb_frame.f_code.co_name)
                trace = trace.tb_next
            if "_callTestMethod" not in frames or test._testMethodName not in frames:
                outcomes.append({"id": case_id(test), "status": "ERROR", "reason": "failure outside named test method"})
                return
            outcomes.append({"id": case_id(test), "status": "FAIL", "class": error[0].__name__,
                             "reason": str(error[1])})

        def addError(self, test, error):
            outcomes.append({"id": case_id(test), "status": "ERROR", "class": error[0].__name__,
                             "reason": str(error[1])})

        def addSkip(self, test, reason):
            outcomes.append({"id": case_id(test), "status": "SKIP", "reason": reason})

        def addExpectedFailure(self, test, error):
            outcomes.append({"id": case_id(test), "status": "SKIP", "reason": "expected failure"})

        def addUnexpectedSuccess(self, test):
            outcomes.append({"id": case_id(test), "status": "ERROR", "reason": "unexpected success"})

        def addSubTest(self, test, subtest, error):
            if error is not None:
                self.addError(test, error)

    def case_id(test):
        return f"{type(test).__name__}.{test._testMethodName}"

    try:
        with redirect_stdout(captured_out), redirect_stderr(captured_err):
            subject = types.ModuleType("subject")
            subject.__file__ = source
            sys.modules["subject"] = subject
            exec(compile(Path(source).read_bytes(), source, "exec"), subject.__dict__)
            subject.run_cli = run_cli
            spec = importlib.util.spec_from_file_location("proof_assertions", assertion)
            module = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = module
            spec.loader.exec_module(module)
            suite = unittest.defaultTestLoader.loadTestsFromModule(module)
            result = Result()
            suite.run(result)
        print(json.dumps({"count": result.testsRun, "outcomes": outcomes, "surfaceCalls": surface_calls,
                          "stdout": captured_out.getvalue(), "stderr": captured_err.getvalue()}))
        return 0
    except Exception as exc:
        print(json.dumps({"error": f"{type(exc).__name__}: {exc}"}))
        return 2


def execute(assertion, source, state):
    command = [sys.executable, "-I", str(Path(__file__).resolve()), "_worker", str(assertion), str(source), str(state)]
    env = {key: os.environ[key] for key in ("SystemRoot", "WINDIR", "TEMP", "TMP") if key in os.environ}
    try:
        result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", timeout=60, env=env)
        return {"command": command, "exitCode": result.returncode, "stdout": result.stdout, "stderr": result.stderr}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"command": command, "error": f"{type(exc).__name__}: {exc}"}


def classify(policy, runs):
    observations = []
    for run in runs:
        if run.get("exitCode") != 0:
            raise Hold("worker failed or was unavailable")
        try:
            data = json.loads(run["stdout"])
            rows = data["outcomes"]
            count = data["count"]
            if not isinstance(rows, list) or type(count) is not int or count == 0:
                raise Hold("no tests collected")
            ids = [row["id"] for row in rows]
            if policy["surface"] == "cli":
                calls = [call for call in data["surfaceCalls"] if call["case"] == policy["focus"]]
                if len(calls) != 1 or calls[0]["command"][3:] != policy["cli"]["arguments"]:
                    raise Hold("required CLI surface and arguments were not exercised exactly once")
        except (KeyError, TypeError, ValueError) as exc:
            raise Hold("invalid worker output") from exc
        if count != len(rows) or len(set(ids)) != len(ids) or set(ids) != set(policy["cases"]):
            raise Invalid("collected cases differ from the required focus and adjacent cases")
        if any(row.get("status") in ("ERROR", "SKIP") for row in rows):
            raise Hold("a required case errored or was skipped")
        observations.append(rows)
    return observations


def normalized_output(output):
    data = json.loads(output)
    for call in data.get("surfaceCalls", []):
        call["command"][2] = "<pinned-subject>"
    return data


def run_proof(repo, policy_path, policy_sha256):
    receipt = {"version": 1, "policySha256": policy_sha256, "runs": [], "decision": "HOLD", "reasons": []}
    try:
        repo = repo.resolve()
        policy = read_policy(policy_path, policy_sha256)
        receipt["policy"] = policy
        if policy["surface"] == "ui":
            raise Hold("required UI surface is unverified by this runner")
        assertion = (repo / policy["assertion"]).resolve()
        source = (repo / policy["source"]).resolve()
        if not assertion.is_relative_to(repo) or not source.is_relative_to(repo):
            raise Hold("policy path leaves the repository")
        assertion_data = text_bytes(assertion.read_bytes())
        if digest(assertion_data) != policy["assertionSha256"]:
            raise Hold("assertion digest changed; independent review is required")
        head = git(repo, "rev-parse", "HEAD").decode().strip()
        receipt["head"] = head
        for rev in [policy["base"], policy["fixed"]] + ([policy["mutant"]] if policy["mode"] == "feature" else []):
            if git(repo, "rev-parse", "--verify", rev + "^{commit}").decode().strip() != rev:
                raise Hold("revision is not an exact commit")
        git(repo, "merge-base", "--is-ancestor", policy["base"], policy["fixed"])
        fixed = text_bytes(git(repo, "show", f'{policy["fixed"]}:{policy["source"]}'))
        current = text_bytes(git(repo, "show", f'HEAD:{policy["source"]}'))
        if current != fixed or text_bytes(source.read_bytes()) != fixed:
            raise Hold("candidate source differs from the pinned fixed revision")
        git(repo, "merge-base", "--is-ancestor", policy["fixed"], head)
        negative = policy["base"] if policy["mode"] == "fix" else policy["mutant"]
        with tempfile.TemporaryDirectory(prefix="harness-proof-") as temporary:
            folder = Path(temporary)
            test_file = folder / "assertion.py"
            test_file.write_bytes(assertion_data)
            revisions = [("negative", negative), ("fixed", policy["fixed"])]
            if policy["mode"] == "feature":
                revisions.append(("base", policy["base"]))
            for role, revision in revisions:
                subject = folder / f"{role}.py"
                subject.write_bytes(git(repo, "show", f'{revision}:{policy["source"]}'))
                state = folder / f"{role}-state"
                state.mkdir()
                for attempt in range(2):
                    run = execute(test_file, subject, state)
                    run.update(role=role, revision=revision, attempt=attempt + 1,
                               evidence=f"#/runs/{len(receipt['runs'])}/stdout")
                    receipt["runs"].append(run)
        observations = classify(policy, receipt["runs"])
        outputs = [normalized_output(run["stdout"]) for run in receipt["runs"]]
        for index in range(0, len(observations), 2):
            if observations[index] != observations[index + 1] or outputs[index] != outputs[index + 1]:
                raise Hold("repeated attempts disagree")
        if policy["surface"] == "cli":
            for run, output in zip(receipt["runs"], outputs):
                call = next(call for call in output["surfaceCalls"] if call["case"] == policy["focus"])
                expected = policy["cli"][run["role"]]
                if {key: call[key] for key in expected} != expected:
                    raise Invalid("CLI output or exit code differs from reviewed policy")
        expected_failure = {"id": policy["focus"], "status": "FAIL", "class": "AssertionError",
                            "reason": policy["failure"]}
        for row in observations[0]:
            if row["id"] == policy["focus"]:
                if row != expected_failure:
                    raise Invalid("negative control did not fail at the named assertion for the expected reason")
            elif row["status"] != "PASS":
                raise Invalid("an adjacent case failed on the negative control")
        if any(row["status"] != "PASS" for row in observations[2]):
            raise Invalid("fixed revision did not pass every required case")
        if policy["mode"] == "feature":
            for row in observations[4]:
                if row != (expected_failure if row["id"] == policy["focus"] else {"id": row["id"], "status": "PASS"}):
                    raise Invalid("base control did not demonstrate the claimed missing behavior")
        if (git(repo, "rev-parse", "HEAD").decode().strip() != head
                or text_bytes(source.read_bytes()) != fixed
                or text_bytes(assertion.read_bytes()) != assertion_data
                or digest(text_bytes(policy_path.read_bytes())) != policy_sha256):
            raise Hold("inputs changed during proof")
        receipt["decision"] = "PASS"
    except Invalid as exc:
        receipt.update(decision="FAIL", reasons=[str(exc)])
    except (Hold, OSError, ValueError) as exc:
        receipt["reasons"] = [str(exc)]
    return receipt


def main():
    if len(sys.argv) == 5 and sys.argv[1] == "_worker":
        return worker(*sys.argv[2:])
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("run", "check"))
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--policy", type=Path, required=True)
    parser.add_argument("--policy-sha256", required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--receipt-sha256")
    args = parser.parse_args()
    if args.action == "check":
        try:
            data = args.receipt.read_bytes()
            if not args.receipt_sha256 or digest(data) != args.receipt_sha256:
                raise Invalid("receipt digest differs from the trusted acceptance record")
            previous = json.loads(data)
            if not isinstance(previous, dict):
                raise Invalid("receipt must contain an object")
            if previous.get("policySha256") != args.policy_sha256:
                raise Hold("expectation changed; independent review and a new run are required")
        except (OSError, ValueError, Invalid, Hold) as exc:
            decision = "HOLD" if isinstance(exc, (OSError, Hold)) else "FAIL"
            print(json.dumps({"decision": decision, "reasons": [str(exc)]}))
            return 2 if decision == "HOLD" else 1
    receipt = run_proof(args.repo, args.policy, args.policy_sha256)
    if args.action == "run":
        try:
            args.receipt.write_bytes((json.dumps(receipt, indent=2, sort_keys=True) + "\n").encode())
        except OSError as exc:
            print(json.dumps({"decision": "HOLD", "reasons": [f"cannot write receipt: {exc}"]}))
            return 2
    else:
        def comparable(value):
            runs = []
            for item in value["runs"]:
                row = {key: item.get(key) for key in ("role", "revision", "attempt", "exitCode", "stdout", "stderr", "error")}
                if row["exitCode"] == 0:
                    row["stdout"] = normalized_output(row["stdout"])
                runs.append(row)
            return {**value, "runs": runs}
        try:
            same = comparable(previous) == comparable(receipt)
        except (KeyError, TypeError, ValueError):
            same = False
        if not same:
            receipt.update(decision="HOLD", reasons=["replayed evidence differs from the recorded proof"])
    print(json.dumps({"decision": receipt["decision"], "reasons": receipt["reasons"]}))
    return {"PASS": 0, "FAIL": 1, "HOLD": 2}[receipt["decision"]]


if __name__ == "__main__":
    sys.exit(main())
