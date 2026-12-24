#!/usr/bin/env python3
"""Run preflight and, with separate host permission, ask one bounded question."""

import argparse
from dataclasses import dataclass
import importlib.util
import json
import re
from pathlib import Path
import sys
import threading


_spec = importlib.util.spec_from_file_location("harness_preflight", Path(__file__).with_name("preflight.py"))
preflight = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = preflight
_bytecode = sys.dont_write_bytecode
try:
    sys.dont_write_bytecode = True
    _spec.loader.exec_module(preflight)
finally:
    sys.dont_write_bytecode = _bytecode


@dataclass(frozen=True)
class HostInputs:
    policy: bytes
    policy_pin: str
    snapshot: bytes
    snapshot_pin: str
    allowed_checks: tuple
    repo: Path
    sharing: bytes | None = None
    sharing_pin: str | None = None


def require(condition, message):
    if not condition:
        raise ValueError(message)


def count(value):
    return type(value) is int and value >= 0


def metric(value):
    return value is None or count(value)


def usage(value):
    preflight.fields(value, ("inputTokens", "outputTokens", "retries"))
    require(all(metric(v) for v in value.values()), "invalid usage")
    return dict(value)


UNKNOWN_USAGE = {"inputTokens": None, "outputTokens": None, "retries": None}


def pinned(raw, pin):
    require(type(raw) is bytes and len(raw) <= 4 * 1024 * 1024
            and preflight.digest(pin) and preflight.sha256(raw) == pin, "untrusted input")
    return preflight.parse_json(raw)


def read_inputs(host):
    require(isinstance(host, HostInputs) and type(host.allowed_checks) is tuple,
            "invalid host inputs")
    pinned(host.policy, host.policy_pin)
    snapshot = pinned(host.snapshot, host.snapshot_pin)
    return snapshot


def read_sharing(host):
    sharing = None
    if host.sharing is not None or host.sharing_pin is not None:
        sharing = pinned(host.sharing, host.sharing_pin)
        preflight.fields(sharing, ("version", "permitted", "goal", "questionId", "questionText", "caseIds",
                                   "checkIds", "evidence", "maxPacketBytes", "maxReplyBytes",
                                   "maxCalls", "timeoutMs"))
        require(type(sharing["version"]) is int and sharing["version"] == 1
                and type(sharing["permitted"]) is bool and preflight.text(sharing["goal"])
                and preflight.identifier(sharing["questionId"])
                and preflight.text(sharing["questionText"])
                and preflight.strings(sharing["caseIds"], preflight.identifier)
                and preflight.strings(sharing["checkIds"], preflight.identifier)
                and type(sharing["evidence"]) is list and count(sharing["maxCalls"])
                and all(count(sharing[key]) and sharing[key] > 0
                        for key in ("maxPacketBytes", "maxReplyBytes", "timeoutMs")),
                "invalid sharing policy")
        identities = {}
        for item in sharing["evidence"]:
            preflight.fields(item, ("id", "checkId", "stream", "snippet"))
            require(preflight.identifier(item["id"]) and item["checkId"] in sharing["checkIds"]
                    and item["stream"] in ("stdout", "stderr") and preflight.text(item["snippet"])
                    and len(item["snippet"].encode("utf-8")) <= preflight.EXCERPT_LIMIT,
                    "invalid evidence permission")
            require(identities.setdefault(item["id"], item) == item, "conflicting evidence identity")
    return sharing


def fingerprint(host):
    return (host.policy, host.policy_pin, host.snapshot, host.snapshot_pin, host.allowed_checks,
            str(Path(host.repo).resolve()), host.sharing, host.sharing_pin)


# Defense in depth for common accidental disclosures. The host must still
# approve each field and use a disclosure policy appropriate to its data.
_SENSITIVE = re.compile(
    r"(?i)(?:\b(?:sk-[a-z0-9_-]{6,}|gh[pousr]_[a-z0-9_]{12,}|AKIA[A-Z0-9]{12,})"
    r"|\b(?:token|password|secret|api[_-]?key|authorization)\s*[:=]\s*\S+"
    r"|(?:^|[\s\x22\x27=(])(?:[a-z]:[\\/]|/|~[/\\]|\\\\)"
    r"|[\w.-]+[/\\][\w.-]+"
    r"|\bignore (?:all |previous |prior )*instructions\b)"
)


def safe_disclosure(value):
    return (preflight.text(value) and not _SENSITIVE.search(value)
            and all(ord(c) >= 32 or c in "\n\t" for c in value))


def content_key(value):
    return preflight.sha256(preflight.canonical(value))


def packet_for(report, snapshot, sharing):
    require(sharing["permitted"], "sharing denied")
    questions = {q["id"]: q["question"] for q in report["questions"]}
    question_id = sharing["questionId"]
    require(questions.get(question_id) == sharing["questionText"], "question not authorised")
    checks = {check["id"]: check for check in report["checks"]}
    require(all(i in checks and checks[i]["status"] == "PASS" for i in sharing["checkIds"]),
            "evidence check unavailable")
    # A case is an actual selected semantic question in this preflight.
    # Include the complete selected set for this question, including aliases.
    cases = {q["id"] for q in report["questions"] if q["question"] == sharing["questionText"]}
    require(cases and set(sharing["caseIds"]) == cases and question_id in cases,
            "unresolved cases do not match")
    require(all(safe_disclosure(value) for value in
                [sharing["goal"], sharing["questionText"], *cases, *sharing["checkIds"]]),
            "unsafe disclosure")
    require(bool(sharing["evidence"]), "missing evidence")
    evidence = {}
    covered = set()
    for item in sharing["evidence"]:
        check = checks[item["checkId"]]
        require(safe_disclosure(item["snippet"]) and safe_disclosure(item["id"])
                and item["snippet"] in check[item["stream"]]["excerpt"],
                "required snippet unavailable or unsafe")
        content = {key: item[key] for key in ("checkId", "stream", "snippet")}
        identity = "diag-" + content_key(content)
        evidence[identity] = {**content, "id": identity,
                              "pointer": "check:" + item["checkId"] + ":" + item["stream"]}
        covered.add(item["checkId"])
    require(covered == set(sharing["checkIds"]), "incomplete evidence")
    return {"goal": sharing["goal"], "question": {"id": question_id, "text": sharing["questionText"]},
            "revision": snapshot["head"], "caseIds": sorted(cases),
            "checks": sorted(sharing["checkIds"]),
            "evidence": [evidence[i] for i in sorted(evidence)]}


def parse_reply(raw, allowed_ids):
    reply = preflight.parse_json(raw)
    require(type(reply) is dict, "invalid reply")
    if reply.get("kind") == "explanation":
        preflight.fields(reply, ("kind", "text"))
        require(preflight.text(reply["text"]), "invalid explanation")
    elif reply.get("kind") == "propose-check":
        preflight.fields(reply, ("kind", "checkId"))
        require(reply["checkId"] in allowed_ids, "unknown proposed check")
    else:
        raise ValueError("invalid reply kind")
    return reply


class Session:
    """The host owns and serializes the ledger across processes."""

    def __init__(self, ledger=None):
        if ledger is None:
            ledger = {"version": 2, "initial": {"calls": 0, "packetBytes": 0, "inputTokens": 0,
                                  "outputTokens": 0, "retries": 0}, "attempts": []}
        preflight.fields(ledger, ("version", "initial", "attempts"))
        require(type(ledger["version"]) is int and ledger["version"] == 2, "unsupported ledger")
        initial = ledger["initial"]
        preflight.fields(initial, ("calls", "packetBytes", "inputTokens", "outputTokens", "retries"))
        require(count(initial["calls"]) and all(metric(v) for v in initial.values())
                and type(ledger["attempts"]) is list, "invalid ledger")
        attempts, seen = [], set()
        for attempt in ledger["attempts"]:
            preflight.fields(attempt, ("id", "bytes", "usage", "outcome"))
            require(preflight.digest(attempt["id"]) and attempt["id"] not in seen
                    and count(attempt["bytes"]) and attempt["outcome"] in
                    ("pending", "accepted", "invalid-response", "transport-error", "checkpoint-error",
                     "cancelled", "changed-input"),
                    "invalid attempt")
            seen.add(attempt["id"])
            attempts.append({**attempt, "usage": usage(attempt["usage"])})
        self._ledger = {"version": 2, "initial": dict(initial), "attempts": attempts}
        self._lock = threading.Lock()

    def ledger(self):
        return json.loads(json.dumps(self._ledger))

    def totals(self):
        initial, attempts = self._ledger["initial"], self._ledger["attempts"]
        attempts = [a for a in attempts if a["outcome"] not in ("cancelled", "checkpoint-error")]
        totals = {"calls": initial["calls"] + len(attempts)
                  + sum(a["usage"]["retries"] or 0 for a in attempts)}
        for key in ("packetBytes", "inputTokens", "outputTokens", "retries"):
            values = [initial[key]] + [a["bytes"] if key == "packetBytes" else a["usage"][key]
                                      for a in attempts]
            totals[key] = None if None in values else sum(values)
        return totals

    def lookup(self, observe, *, check_id=None, question_id=None):
        """Resolve an explicit local identifier without executing a check or model."""
        with self._lock:
            result = {"status": "HOLD", "reason": "unknown-or-denied"}
            try:
                host = observe()
                snapshot = read_inputs(host)
                preflight.load_snapshot(snapshot)
                policy = preflight.load_policy(host.policy, host.policy_pin)
                require((check_id is None) != (question_id is None), "select one identifier")
                require(preflight.strings(list(host.allowed_checks), preflight.identifier, empty=True),
                        "invalid check permissions")
                if check_id is not None:
                    if check_id in host.allowed_checks and any(c["id"] == check_id for c in policy["checks"]):
                        result = {"status": "ANSWER", "checkId": check_id}
                else:
                    match = next((q for q in policy["questions"] if q["id"] == question_id), None)
                    if match:
                        result = {"status": "ANSWER", "questionId": question_id, "question": match["question"]}
            except Exception:
                pass
            return {**result, "usage": self.totals(), "ledger": self.ledger()}

    def run(self, observe, *, transport=None, checkpoint=None, after_repair=False):
        """Reobserve host inputs at action boundaries. Never accept a caller-supplied report.

        A trusted transport must enforce the supplied timeout and reply limit and
        disable retries. Checkpoint must durably save the ledger before returning.
        """
        with self._lock:
            result = self._run(observe, transport, checkpoint, after_repair)
            return {**result, "usage": self.totals(), "ledger": self.ledger()}

    def _run(self, observe, transport, checkpoint, after_repair):
        result = {"status": "HOLD", "preflightStatus": None, "reason": None}

        def hold(reason):
            return {**result, "status": "HOLD", "reason": reason}

        try:
            host = observe()
            snapshot = read_inputs(host)
            before = fingerprint(host)
            policy, pin = host.policy, host.policy_pin
            report = preflight.preflight(policy, pin, snapshot, list(host.allowed_checks), host.repo,
                                         full_suite=after_repair)
            result.update(preflightStatus=report["status"], checkIds=report["checkIds"],
                          failedIds=[c["id"] for c in report["checks"] if c["status"] == "FAIL"],
                          questionIds=[q["id"] for q in report["questions"]],
                          reasonCodes=sorted({r["code"] for r in report["reasons"]}),
                          checks=[{"id": c["id"], "status": c["status"], "exitCode": c["exitCode"],
                                   "evidence": {stream: {"pointer": "check:" + c["id"] + ":" + stream,
                                                         "sha256": c[stream]["sha256"],
                                                         "bytes": c[stream]["bytes"]}
                                                for stream in ("stdout", "stderr")}}
                                  for c in report["checks"]])
            fresh = observe()
            read_inputs(fresh)
            if fingerprint(fresh) != before or (report["status"] in ("PASS", "REVIEW") and
                    not preflight.binding_matches(report, policy, pin, snapshot,
                                                  list(host.allowed_checks), host.repo, full_suite=after_repair)):
                return hold("changed-input")
        except Exception:
            return hold("untrusted-input")

        if report["status"] != "REVIEW":
            return {**result, "status": report["status"], "reason": "local-result"}
        if after_repair:
            return {**result, "status": "REVIEW", "reason": "final-review-required"}
        try:
            sharing = read_sharing(host)
        except (ValueError, TypeError, KeyError, RecursionError):
            return hold("untrusted-sharing")
        if sharing is None or not sharing["permitted"]:
            return hold("sharing-denied")
        if not report["checks"] or any(c["status"] != "PASS" for c in report["checks"]):
            return hold("checks-incomplete")
        try:
            packet = packet_for(report, snapshot, sharing)
            raw = json.dumps(packet, sort_keys=True, separators=(",", ":"),
                             ensure_ascii=False, allow_nan=False).encode("utf-8")
        except (ValueError, TypeError, KeyError):
            return hold("evidence-unavailable")
        if len(raw) > sharing["maxPacketBytes"]:
            return hold("packet-limit")
        # A changed snippet, case alias, question ID or sharing limit cannot
        # authorize another call for the same revision and question.
        identity = content_key([snapshot["head"], " ".join(sharing["questionText"].split())])
        if any(a["id"] == identity for a in self._ledger["attempts"]):
            return hold("duplicate")
        if self.totals()["calls"] >= sharing["maxCalls"]:
            return hold("budget-exhausted")
        if transport is None or checkpoint is None:
            return hold("transport-or-ledger-unavailable")
        attempt = {"id": identity, "bytes": len(raw), "usage": dict(UNKNOWN_USAGE), "outcome": "pending"}
        self._ledger["attempts"].append(attempt)
        try:
            checkpoint(self.ledger())
        except Exception:
            attempt["outcome"] = "checkpoint-error"
            attempt["usage"] = {"inputTokens": 0, "outputTokens": 0, "retries": 0}
            return hold("checkpoint-error")
        def still_current():
            try:
                fresh = observe()
                read_inputs(fresh)
                return (fingerprint(fresh) == before and preflight.binding_matches(
                    report, policy, pin, snapshot, list(host.allowed_checks), host.repo, full_suite=after_repair))
            except Exception:
                return False

        if not still_current():
            attempt["outcome"] = "cancelled"
            attempt["usage"] = {"inputTokens": 0, "outputTokens": 0, "retries": 0}
            try:
                checkpoint(self.ledger())
            except Exception:
                return hold("checkpoint-error")
            return hold("changed-input")
        try:
            response = transport(raw, timeout_ms=sharing["timeoutMs"],
                                 max_reply_bytes=sharing["maxReplyBytes"], retries=0)
        except Exception:
            attempt["outcome"] = "transport-error"
            outcome = hold("transport-error")
        else:
            try:
                require(type(response) is dict and "usage" in response, "missing usage")
                attempt["usage"] = usage(response["usage"])
                preflight.fields(response, ("body", "usage"))
                require(attempt["usage"]["retries"] in (None, 0), "transport retried")
                require(type(response["body"]) is bytes and len(response["body"]) <= sharing["maxReplyBytes"],
                        "invalid response size")
                suggestion = parse_reply(response["body"], sharing["checkIds"])
            except (ValueError, TypeError, KeyError, RecursionError):
                attempt["outcome"] = "invalid-response"
                outcome = hold("invalid-response")
            else:
                attempt["outcome"] = "accepted"
                outcome = {**result, "status": "REVIEW", "reason": "suggestion-only", "suggestion": suggestion}
        if not still_current():
            attempt["outcome"] = "changed-input"
            outcome = hold("changed-input")
        try:
            checkpoint(self.ledger())
        except Exception:
            return hold("checkpoint-error")
        if outcome["status"] == "REVIEW" and not still_current():
            attempt["outcome"] = "changed-input"
            try:
                checkpoint(self.ledger())
            except Exception:
                return hold("checkpoint-error")
            return hold("changed-input")
        return outcome


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("policy", "snapshot"):
        parser.add_argument("--" + name, required=True, type=Path)
        parser.add_argument("--" + name + "-sha256", required=True)
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--allow-check", action="append", default=[])
    parser.add_argument("--sharing", type=Path)
    parser.add_argument("--sharing-sha256")
    parser.add_argument("--ledger", type=Path)
    parser.add_argument("--ledger-sha256")
    parser.add_argument("--after-repair", action="store_true")
    lookup = parser.add_mutually_exclusive_group()
    lookup.add_argument("--select-check")
    lookup.add_argument("--lookup-question")
    args = parser.parse_args(argv)

    def observe():
        return HostInputs(args.policy.read_bytes(), args.policy_sha256, args.snapshot.read_bytes(),
                          args.snapshot_sha256, tuple(args.allow_check), args.repo,
                          args.sharing.read_bytes() if args.sharing else None, args.sharing_sha256)

    try:
        require((args.ledger is None) == (args.ledger_sha256 is None), "ledger pin required")
        ledger = pinned(args.ledger.read_bytes(), args.ledger_sha256) if args.ledger else None
        session = Session(ledger)
    except (ValueError, TypeError, OSError, KeyError, RecursionError):
        print(json.dumps({"status": "HOLD", "reason": "untrusted-ledger"}, sort_keys=True))
        return 2
    if args.select_check is not None or args.lookup_question is not None:
        result = session.lookup(observe, check_id=args.select_check, question_id=args.lookup_question)
    else:
        result = session.run(observe, after_repair=args.after_repair)
    print(json.dumps(result, sort_keys=True, indent=2))
    return {"PASS": 0, "ANSWER": 0, "FAIL": 1, "HOLD": 2, "REVIEW": 3}[result["status"]]


if __name__ == "__main__":
    sys.exit(main())
