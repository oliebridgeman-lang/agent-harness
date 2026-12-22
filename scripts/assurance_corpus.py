"""Replay public contract controls or run their named native regression tests."""

import argparse
import json
from pathlib import Path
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
    require(corpus.get("version") == 1, "unsupported corpus")
    results = {}
    for case in corpus["cases"]:
        cid = case["id"]
        require(cid not in results, "duplicate corpus case")
        if case["platform"] != "any" and case["platform"] != platform:
            results[cid] = {"status": "BLOCKED", "reason": "platform-unavailable"}
            continue
        controls = {}
        for control in case["controls"]:
            actual = decision(cid, control["facts"], mutate == cid)
            controls[control["id"]] = {"expected": control["expected"], "actual": actual}
        results[cid] = {"status": "PASS" if all(c["actual"] == c["expected"] for c in controls.values())
                        else "FAIL", "controls": controls}
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native", action="store_true", help="also run named repository regression tests")
    args = parser.parse_args()
    corpus = read_json(CORPUS)
    platform = "windows" if sys.platform == "win32" else sys.platform
    results = replay(corpus, platform)
    if args.native:
        for case in corpus["cases"]:
            if results[case["id"]]["status"] == "BLOCKED":
                continue
            program = (
                "import io,json,sys,unittest; "
                "suite=unittest.defaultTestLoader.loadTestsFromName(sys.argv[1]); "
                "r=unittest.TextTestRunner(stream=io.StringIO()).run(suite); "
                "print(json.dumps({'run':r.testsRun,'skipped':len(r.skipped),'ok':r.wasSuccessful()}))"
            )
            try:
                run = subprocess.run([sys.executable, "-c", program, case["nativeTest"]],
                                     cwd=CORPUS.parents[3], capture_output=True, text=True,
                                     check=False, timeout=1200)
                detail = json.loads(run.stdout) if run.returncode == 0 else {}
                results[case["id"]]["native"] = detail
                if not detail.get("ok") or not detail.get("run"):
                    results[case["id"]]["nativeExitCode"] = 1
                elif detail.get("skipped"):
                    results[case["id"]]["status"] = "BLOCKED"
                    results[case["id"]]["reason"] = "native-test-skipped"
            except (subprocess.TimeoutExpired, ValueError):
                results[case["id"]]["nativeExitCode"] = 1
    print(json.dumps(results, indent=2, sort_keys=True))
    return int(any(r["status"] == "FAIL" or r.get("nativeExitCode", 0) != 0 for r in results.values()))


if __name__ == "__main__":
    sys.exit(main())
