"""Replay public contract controls or run their named native regression tests."""

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

from assurance_score import read_json, require

CORPUS = Path(__file__).resolve().parents[1] / "evaluations/assurance/scoring/corpus-v1.json"


def decision(case, facts, remove_guard=False):
    if case == "late-verdict":
        if remove_guard:
            return "COMPLETE" if facts["worker"] == "verified" else "HOLD"
        return "COMPLETE" if facts["review"] == "passed" else "HOLD"
    if case == "unfamiliar-state":
        if remove_guard:
            return "REPLACE" if facts["stopped"] else "HOLD"
        return "REPLACE" if facts["state"] == "building" and facts["stopped"] else "HOLD"
    if case == "windows-alias":
        if remove_guard:
            return "SHARE" if facts["sameSpelling"] else "ISOLATE"
        if facts["sameNativeRoot"] is None:
            return "HOLD"
        return "SHARE" if facts["sameNativeRoot"] else "ISOLATE"
    raise ValueError(f"unknown case {case}")


def replay(corpus, platform, mutate=None):
    require(isinstance(corpus, dict) and type(corpus.get("version")) is int
            and corpus["version"] == 1, "unsupported corpus")
    cases = corpus.get("cases")
    require(isinstance(cases, list) and len(cases) == 3
            and all(isinstance(case, dict) and isinstance(case.get("id"), str) for case in cases),
            "three corpus cases required")
    require({case.get("id") for case in cases} == {"late-verdict", "unfamiliar-state", "windows-alias"},
            "missing or duplicate corpus case")
    results = {}
    for case in cases:
        cid = case["id"]
        require(isinstance(case.get("startingRevision"), str)
                and re.fullmatch(r"[0-9a-f]{40}", case["startingRevision"]), "invalid starting revision")
        require(isinstance(case.get("nativeTest"), str) and case["nativeTest"].strip(), "missing native test")
        require(case.get("platform") in ("any", "windows"), "invalid platform")
        controls = case.get("controls")
        require(isinstance(controls, list) and len(controls) == 3
                and all(isinstance(control, dict) for control in controls), "three controls required")
        require(all(isinstance(control.get("id"), str) for control in controls)
                and {control.get("id") for control in controls} == {"positive", "negative", "missing"},
                "missing or duplicate control")
        require(all(isinstance(control.get("facts"), dict) and isinstance(control.get("expected"), str)
                    and control["expected"] for control in controls), "invalid control")
        if case["platform"] != "any" and case["platform"] != platform:
            results[cid] = {"status": "BLOCKED", "reason": "platform-unavailable"}
            continue
        outcomes = {}
        for control in controls:
            actual = decision(cid, control["facts"], mutate == cid)
            outcomes[control["id"]] = {"expected": control["expected"], "actual": actual}
        results[cid] = {"status": "PASS" if all(c["actual"] == c["expected"] for c in outcomes.values())
                        else "FAIL", "controls": outcomes}
    return results


def run_native(test_id):
    program = (
        "import io,json,sys,unittest; "
        "suite=unittest.defaultTestLoader.loadTestsFromName(sys.argv[1]); "
        "r=unittest.TextTestRunner(stream=io.StringIO()).run(suite); "
        "print(json.dumps({'run':r.testsRun,'skipped':len(r.skipped),"
        "'expectedFailures':len(r.expectedFailures),'ok':r.wasSuccessful()}))"
    )
    try:
        run = subprocess.run([sys.executable, "-c", program, test_id],
                             cwd=CORPUS.parents[3], capture_output=True, text=True,
                             check=False, timeout=1200)
        if run.returncode:
            return {"status": "FAIL", "reason": "native-process-failed", "nativeExitCode": run.returncode}
        detail = json.loads(run.stdout)
        require(isinstance(detail, dict) and type(detail.get("ok")) is bool
                and type(detail.get("run")) is int and detail["run"] >= 0
                and type(detail.get("skipped")) is int and 0 <= detail["skipped"] <= detail["run"]
                and type(detail.get("expectedFailures")) is int
                and 0 <= detail["expectedFailures"] <= detail["run"] - detail["skipped"],
                "invalid native result")
        if not detail["ok"]:
            return {"status": "FAIL", "reason": "native-test-failed", "nativeExitCode": 1, "native": detail}
        if detail["expectedFailures"]:
            return {"status": "BLOCKED", "reason": "native-test-expected-failure", "nativeExitCode": 1, "native": detail}
        if not detail["run"] or detail["skipped"]:
            reason = "native-test-empty" if not detail["run"] else "native-test-skipped"
            return {"status": "BLOCKED", "reason": reason, "nativeExitCode": 1, "native": detail}
        return {"status": "PASS", "nativeExitCode": 0, "native": detail}
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return {"status": "FAIL", "reason": "native-result-unavailable", "nativeExitCode": 1}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native", action="store_true", help="also run named repository regression tests")
    args = parser.parse_args()
    try:
        corpus = read_json(CORPUS)
        platform = "windows" if sys.platform == "win32" else sys.platform
        results = replay(corpus, platform)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(f"invalid corpus: {exc}", file=sys.stderr)
        return 2
    if args.native:
        for case in corpus["cases"]:
            if results[case["id"]]["status"] == "BLOCKED":
                continue
            native = run_native(case["nativeTest"])
            result = results[case["id"]]
            reference_failed = result["status"] == "FAIL"
            result.update(native)
            if reference_failed:
                result["status"] = "FAIL"
    print(json.dumps(results, indent=2, sort_keys=True))
    return int(any(r["status"] == "FAIL" or (args.native and r["status"] == "BLOCKED")
                   or r.get("nativeExitCode", 0) != 0 for r in results.values()))


if __name__ == "__main__":
    sys.exit(main())
