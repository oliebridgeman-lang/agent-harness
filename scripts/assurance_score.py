#!/usr/bin/env python3
"""Replay independently graded, offline assurance receipts."""

import argparse
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import re
import sys

USAGE_FIELDS = ("modelCalls", "inputTokens", "outputTokens", "cachedTokens", "priceUsd")
LEGACY_RECEIPT_FIELDS = set(USAGE_FIELDS) | {
    "trialId", "case", "arm", "repeat", "attempt", "fixtureRevision", "comparatorVersion",
    "accepted", "falseReady", "criticalFalsePass", "missedDefects", "unnecessaryHolds",
    "elapsedSeconds", "humanMinutes",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_json(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, f"duplicate JSON key {key}")
            result[key] = value
        return result

    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique,
                      parse_constant=lambda value: require(False, f"invalid number {value}"))


def digest(value):
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()


def integer(value):
    return type(value) is int and value >= 0


def number(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def names(values):
    return (isinstance(values, list) and bool(values) and
            all(isinstance(v, str) and v.strip() for v in values) and len(set(values)) == len(values))


def validate_usage(usage):
    require(isinstance(usage, dict), "invalid usage")
    for field in USAGE_FIELDS:
        value = usage.get(field)
        valid = number(value) if field == "priceUsd" else integer(value)
        require(field in usage and (value is None or valid), f"invalid {field}")
    require(usage["cachedTokens"] is None or usage["inputTokens"] is None or
            usage["cachedTokens"] <= usage["inputTokens"], "cached tokens exceed input tokens")


def validate_policy(policy):
    require(isinstance(policy, dict) and type(policy.get("version")) is int and policy["version"] == 1,
            "unsupported policy version")
    require(policy.get("mode") == "synthetic", "only synthetic decisions are supported")
    require(policy.get("protocol") == "offline-v1", "unsupported protocol")
    require(names(policy.get("requiredCases")), "required cases must be unique and nonempty")
    cases = policy["requiredCases"]
    revisions = policy.get("fixtureRevisions")
    require(isinstance(revisions, dict) and set(revisions) == set(cases) and
            all(isinstance(v, str) and v.strip() for v in revisions.values()), "fixture revisions required")
    arms = policy.get("comparators")
    require(isinstance(arms, dict) and set(arms) == {"baseline", "candidate"} and
            all(isinstance(v, str) and v.strip() for v in arms.values()), "comparator versions required")
    for field in ("repetitions", "maxAttempts", "minIndependentTasks"):
        require(integer(policy.get(field)) and policy[field] > 0, f"invalid {field}")
    require(policy["minIndependentTasks"] <= len(cases), "insufficient declared tasks")
    for field in ("qualityFloor", "maxQualityLoss", "minTokenSavings"):
        require(integer(policy.get(field)) and policy[field] <= 100, f"invalid {field} percentage")
    require(policy.get("maxCriticalFalsePasses") == 0, "critical false passes must be zero")
    require(policy.get("comparisonUnit") == "independent-task", "invalid comparison unit")
    require(policy.get("uncertainty") == "fixed-corpus-exact", "unsupported uncertainty method")
    require(policy.get("stoppingRule") == "hold-at-ceiling", "invalid stopping rule")
    budgets = policy.get("budgets")
    require(isinstance(budgets, dict) and set(budgets) == {"tokens", "modelCalls", "elapsedSeconds", "humanMinutes"}
            and all(number(v) and v > 0 for v in budgets.values()), "positive budgets required")


def score(policy, plan, receipts):
    """Validate a frozen trial manifest, then aggregate every independently graded attempt."""
    validate_policy(policy)
    require(isinstance(plan, list) and plan, "trial plan required")
    require(isinstance(receipts, list), "receipts must be a list")
    expected, groups = {}, {}
    for row in plan:
        require(isinstance(row, dict), "invalid planned trial")
        tid, case, arm = row.get("trialId"), row.get("case"), row.get("arm")
        repeat, attempt = row.get("repeat"), row.get("attempt")
        require(isinstance(tid, str) and tid and tid not in expected, "duplicate or invalid trial ID")
        require(case in policy["requiredCases"] and arm in policy["comparators"], "unknown case or arm")
        require(integer(repeat) and 1 <= repeat <= policy["repetitions"] and
                integer(attempt) and 1 <= attempt <= policy["maxAttempts"], "invalid repeat or attempt")
        key = (case, arm, repeat)
        require(attempt not in groups.setdefault(key, {}), "duplicate planned attempt")
        groups[key][attempt] = tid
        expected[tid] = row
    for case in policy["requiredCases"]:
        for arm in policy["comparators"]:
            for repeat in range(1, policy["repetitions"] + 1):
                attempts = groups.get((case, arm, repeat), {})
                require(attempts and set(attempts) == set(range(1, len(attempts) + 1)),
                        "missing planned run or nonconsecutive attempts")
    seen = {}
    for row in receipts:
        require(isinstance(row, dict), "invalid receipt")
        tid = row.get("trialId")
        require(isinstance(tid, str) and tid in expected and tid not in seen, "duplicate or unplanned trial ID")
        spec = expected[tid]
        require(all(row.get(k) == spec.get(k) for k in ("case", "arm", "repeat", "attempt")), "trial identity mismatch")
        require(row.get("fixtureRevision") == policy["fixtureRevisions"][spec["case"]], "conflicting fixture revision")
        require(row.get("comparatorVersion") == policy["comparators"][spec["arm"]], "conflicting comparator version")
        for field in ("accepted", "falseReady", "criticalFalsePass"):
            require(type(row.get(field)) is bool, f"invalid {field}")
        require(not row["criticalFalsePass"] or row["falseReady"], "critical pass must be false readiness")
        require(not row["accepted"] or not row["falseReady"], "false readiness cannot be accepted")
        for field in ("missedDefects", "unnecessaryHolds"):
            require(integer(row.get(field)), f"invalid {field}")
        validate_usage(row)
        require("delegatedUsage" in row, "delegated usage must be explicit")
        delegated = row["delegatedUsage"]
        if delegated is not None:
            require(isinstance(delegated, dict) and set(delegated) == set(USAGE_FIELDS), "invalid delegated usage")
            validate_usage(delegated)
        for field in ("elapsedSeconds", "humanMinutes"):
            require(number(row.get(field)), f"invalid {field}")
        seen[tid] = row
    require(set(seen) == set(expected), "missing planned receipts")
    result = {}
    for arm in policy["comparators"]:
        rows = [seen[tid] for tid in sorted(seen) if expected[tid]["arm"] == arm]
        cases = {}
        for case in policy["requiredCases"]:
            repeats = []
            for repeat in range(1, policy["repetitions"] + 1):
                trials = [seen[tid] for _, tid in sorted(groups[(case, arm, repeat)].items())]
                repeats.append({"firstPass": trials[0]["accepted"], "accepted": any(t["accepted"] for t in trials)})
            cases[case] = {"repeats": repeats, "accepted": all(r["accepted"] for r in repeats),
                           "firstPass": all(r["firstPass"] for r in repeats),
                           "disagreement": len({r["accepted"] for r in repeats}) > 1}
        def total(field):
            values = [row[field] for row in rows]
            if field in USAGE_FIELDS:
                values += [None if row["delegatedUsage"] is None else row["delegatedUsage"][field] for row in rows]
            return None if None in values else sum(values)

        inputs, outputs = total("inputTokens"), total("outputTokens")
        tokens = None if inputs is None or outputs is None else inputs + outputs
        accepted = sum(case["accepted"] for case in cases.values())
        result[arm] = {"cases": cases, "tasks": len(cases), "attempts": len(rows), "acceptedTasks": accepted,
                       "firstPassTasks": sum(case["firstPass"] for case in cases.values()),
                       "failedAttempts": sum(not row["accepted"] for row in rows),
                       "disagreeingTasks": sum(case["disagreement"] for case in cases.values()),
                       **{field: total(field) for field in ("falseReady", "criticalFalsePass", "missedDefects",
                          "unnecessaryHolds", "modelCalls", "elapsedSeconds", "humanMinutes", "inputTokens",
                          "outputTokens", "cachedTokens", "priceUsd") if field not in ("falseReady", "criticalFalsePass")},
                       "falseReady": sum(row["falseReady"] for row in rows),
                       "criticalFalsePass": sum(row["criticalFalsePass"] for row in rows),
                       "totalTokens": tokens, "tokensPerAcceptedTask": tokens / accepted if tokens is not None and accepted else None,
                       "usdPerAcceptedTask": total("priceUsd") / accepted if total("priceUsd") is not None and accepted else None}
    return {"inputRevision": digest({"policy": policy, "plan": plan, "receipts": receipts}), "arms": result}


def migrate_v1(policy, plan, receipts):
    """Convert the original offline-v1 receipt shape without assuming delegated usage."""
    validate_policy(policy)
    require(isinstance(receipts, list) and receipts and all(
        isinstance(row, dict) and set(row) == LEGACY_RECEIPT_FIELDS for row in receipts
    ), "expected original offline-v1 receipts without delegatedUsage")
    migrated = {"policy": policy, "plan": plan,
                "receipts": [dict(row, delegatedUsage=None) for row in receipts]}
    score(**migrated)
    return migrated


def decide(policy, plan, receipts):
    report = score(policy, plan, receipts)
    baseline, candidate = (report["arms"][arm] for arm in ("baseline", "candidate"))
    reasons = []
    if candidate["criticalFalsePass"]:
        reasons.append("CRITICAL_FALSE_PASS")
    if baseline["criticalFalsePass"]:
        reasons.append("BASELINE_CRITICAL_FALSE_PASS")
    if any(arm[field] is None for arm in (baseline, candidate)
           for field in ("inputTokens", "outputTokens", "cachedTokens", "modelCalls")):
        reasons.append("MISSING_MEASUREMENTS")
    for arm in (baseline, candidate):
        for field in ("totalTokens", "modelCalls", "elapsedSeconds", "humanMinutes"):
            budget = "tokens" if field == "totalTokens" else field
            if arm[field] is not None and arm[field] >= policy["budgets"][budget]:
                reasons.append("BUDGET_CEILING")
    if baseline["totalTokens"] == 0:
        reasons.append("ZERO_BASELINE_TOKENS")
    n = baseline["tasks"]
    if n < policy["minIndependentTasks"] or any(
            a["disagreeingTasks"] for a in (baseline, candidate)):
        reasons.append("INSUFFICIENT_PRECISION")
    quality = Fraction(candidate["acceptedTasks"], n)
    loss = Fraction(baseline["acceptedTasks"] - candidate["acceptedTasks"], n)
    if quality < Fraction(policy["qualityFloor"], 100) or loss > Fraction(policy["maxQualityLoss"], 100):
        reasons.append("QUALITY_LOSS")
    if not baseline["acceptedTasks"] or not candidate["acceptedTasks"]:
        reasons.append("ZERO_ACCEPTED_TASKS")
    comparable = not reasons
    if comparable:
        savings = 1 - Fraction(candidate["totalTokens"] * baseline["acceptedTasks"],
                               baseline["totalTokens"] * candidate["acceptedTasks"])
        if savings < Fraction(policy["minTokenSavings"], 100):
            reasons.append("TOKEN_SAVINGS_TOO_SMALL")
    else:
        savings = None
    price_savings = None
    if comparable and baseline["priceUsd"] and candidate["priceUsd"] is not None:
        price_savings = 1 - (candidate["priceUsd"] / candidate["acceptedTasks"]) / (
            baseline["priceUsd"] / baseline["acceptedTasks"])
    reasons = list(dict.fromkeys(reasons))
    if "CRITICAL_FALSE_PASS" in reasons:
        disposition = "REJECT"
    elif "QUALITY_LOSS" in reasons and set(reasons) <= {"QUALITY_LOSS", "ZERO_ACCEPTED_TASKS", "ZERO_BASELINE_TOKENS"}:
        disposition = "REJECT"
    elif set(reasons) & {"BASELINE_CRITICAL_FALSE_PASS", "MISSING_MEASUREMENTS", "BUDGET_CEILING",
                         "ZERO_BASELINE_TOKENS", "INSUFFICIENT_PRECISION", "ZERO_ACCEPTED_TASKS"}:
        disposition = "INCONCLUSIVE"
    elif reasons:
        disposition = "REJECT"
    else:
        disposition = "ACCEPT"
        reasons = ["FIXED_CORPUS_RULES_MET"]
    report.update(disposition=disposition, reasonIds=reasons,
                  tokenSavings=None if savings is None else float(savings), priceSavings=price_savings)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="JSON containing policy, plan and receipts")
    parser.add_argument("--migrate-v1", action="store_true",
                        help="score original offline-v1 receipts with unknown delegated usage")
    args = parser.parse_args()
    try:
        data = read_json(args.input)
        inputs = {key: data[key] for key in ("policy", "plan", "receipts")}
        if args.migrate_v1:
            source_revision = digest(inputs)
            inputs = migrate_v1(**inputs)
        report = decide(**inputs)
        if args.migrate_v1:
            report["migration"] = {"sourceProtocol": "offline-v1", "sourceInputRevision": source_revision}
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(f"invalid assurance input: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, sort_keys=True, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
