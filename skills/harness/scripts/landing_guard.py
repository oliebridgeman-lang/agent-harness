"""Fail-closed evidence and request journal for the trusted host's landing boundary."""

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time
from urllib.parse import quote

import orch
from pr_receipt import ReadError


class Hold(ReadError):
    """A stable reason why automatic landing is unavailable."""


def require(condition, reason):
    if not condition:
        raise Hold(reason)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "host-input-duplicate-key")
        result[key] = value
    return result


def decode(raw):
    try:
        return json.loads(raw, object_pairs_hook=unique,
                          parse_constant=lambda _: require(False, "host-input-invalid-number"))
    except (ValueError, UnicodeError) as exc:
        raise Hold("host-input-invalid-json") from exc


def pinned_file(path, pin):
    require(isinstance(pin, str) and re.fullmatch(r"[0-9a-f]{64}", pin), "host-pin-missing")
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise Hold("host-input-unavailable") from exc
    require(digest(raw) == pin, "host-pin-mismatch")
    return decode(raw)


def absolute(value):
    require(isinstance(value, str) and Path(value).is_absolute(), "host-path-not-absolute")
    return Path(value).resolve()


def ids(value):
    return (type(value) is list and bool(value) and all(type(i) is int and i > 0 for i in value)
            and len(set(value)) == len(value))


def checks(value):
    if type(value) is not list or not value:
        return None
    result = set()
    for item in value:
        if (type(item) is not dict or set(item) != {"name", "app_id"} or not isinstance(item["name"], str)
                or not item["name"] or type(item["app_id"]) is not int or item["app_id"] < 1):
            return None
        result.add((item["name"], item["app_id"]))
    return result if len(result) == len(value) else None


@dataclass(frozen=True)
class Host:
    policy: dict
    authority: dict
    policy_pin: str

    @classmethod
    def load(cls):
        # These variables are injected by the trusted host. The worker must not control them.
        root = absolute(os.environ.get("HARNESS_LANDING_HOST"))
        policy_pin = os.environ.get("HARNESS_LANDING_POLICY_SHA256")
        authority_pin = os.environ.get("HARNESS_LANDING_AUTHORITY_SHA256")
        policy = pinned_file(root / "policy.json", policy_pin)
        authority = pinned_file(root / "authority.json", authority_pin)
        require(type(policy) is dict and set(policy) == {
            "version", "repository", "expires_at", "reviewers", "authors", "required_checks",
            "queue_checks", "queue_verified_until", "base_ref", "native_stacks_disabled", "live_required",
            "acceptance", "ledger_store", "state_directory"
        }, "host-policy-invalid")
        require(type(authority) is dict and set(authority) == {
            "version", "policy_sha256", "repository", "pr", "head", "base", "patch_id", "action", "expires_at"
        }, "action-authority-invalid")
        require(type(policy["version"]) is int and policy["version"] == 1
                and type(authority["version"]) is int and authority["version"] == 1, "host-policy-invalid")
        require(ids(policy["reviewers"]) and ids(policy["authors"])
                and not set(policy["reviewers"]) & set(policy["authors"]), "reviewer-policy-invalid")
        require(checks(policy["required_checks"]) is not None
                and checks(policy["queue_checks"]) == checks(policy["required_checks"]), "required-check-policy-unknown")
        require(type(policy["live_required"]) is bool, "acceptance-policy-invalid")
        require(isinstance(policy["base_ref"], str) and bool(policy["base_ref"])
                and policy["native_stacks_disabled"] is True, "queue-policy-invalid")
        require(type(policy["expires_at"]) is int and type(policy["queue_verified_until"]) is int
                and type(authority["expires_at"]) is int, "host-expiry-invalid")
        acceptance = policy["acceptance"]
        require(type(acceptance) is dict and set(acceptance) == {
            "repo_path", "manifest", "manifest_sha256", "store", "node", "node_sha256", "checker_sha256"
        }, "acceptance-policy-invalid")
        for key in ("repo_path", "manifest", "store", "node"):
            absolute(acceptance[key])
        absolute(policy["ledger_store"])
        absolute(policy["state_directory"])
        require(not root.is_relative_to(absolute(acceptance["repo_path"]))
                and not absolute(policy["state_directory"]).is_relative_to(absolute(acceptance["repo_path"])),
                "host-state-inside-repository")
        return cls(policy, authority, policy_pin)

    def authorize(self, snapshot, patch_id, now=None):
        now = int(time.time()) if now is None else now
        p, a = self.policy, self.authority
        require(p["expires_at"] > now and p["queue_verified_until"] > now, "host-policy-expired")
        require(a["expires_at"] > now, "action-authority-expired")
        require(isinstance(p["repository"], str) and p["repository"].casefold() == snapshot.repository.casefold(),
                "host-repository-mismatch")
        require(p["base_ref"] == snapshot.base_ref, "host-base-ref-mismatch")
        require(a["policy_sha256"] == self.policy_pin and a["action"] == "merge"
                and isinstance(a["repository"], str) and a["repository"].casefold() == snapshot.repository.casefold()
                and type(a["pr"]) is int and a["pr"] == snapshot.number and a["head"] == snapshot.head_sha
                and a["base"] == snapshot.base_sha and a["patch_id"] == patch_id,
                "action-authority-scope-mismatch")


def receipt_decision(snapshot, receipt, host, ledger, acceptance, rules, protection, patch_id):
    """Pure decision over independently obtained evidence. Raises a stable hold reason."""
    host.authorize(snapshot, patch_id)
    require(snapshot.state == "OPEN" and not snapshot.draft, "pr-not-open-or-draft")
    require(snapshot.review_decision == "APPROVED", "review-not-approved")
    require(snapshot.mergeable == "MERGEABLE" and snapshot.merge_state in {"CLEAN", "UNSTABLE"}, "merge-state-blocked")
    require(type(receipt) is dict and receipt.get("capture_status") == "complete"
            and receipt.get("repository", "").casefold() == snapshot.repository.casefold()
            and receipt.get("number") == snapshot.number, "receipt-incomplete")
    for key in ("before", "after"):
        observed = receipt.get(key)
        require(type(observed) is dict and all(observed.get(name) == getattr(snapshot, name)
                for name in ("id", "repository", "number", "head_sha", "base_sha", "base_ref", "head_ref", "state", "draft")),
                "receipt-identity-changed")
    require(type(receipt.get("review_threads")) is list
            and all(type(t) is dict and t.get("resolved") is True for t in receipt["review_threads"]),
            "review-thread-unresolved")
    require(type(acceptance) is dict and acceptance.get("ready") is True
            and acceptance.get("head") == snapshot.head_sha and isinstance(acceptance.get("runId"), str)
            and bool(acceptance["runId"]), "acceptance-not-current")
    require(type(ledger) is dict and ledger.get("status") == "PASS" and ledger.get("pr") == str(snapshot.number)
            and ledger.get("sha") == snapshot.head_sha and ledger.get("reconciliation_required") is False,
            "independent-verdict-unverified")
    claim = ledger.get("current_head_ledger")
    require(type(claim) is dict and isinstance(claim.get("repository"), str)
            and claim["repository"].casefold() == snapshot.repository.casefold()
            and claim.get("pr") == str(snapshot.number) and claim.get("sha") == snapshot.head_sha
            and claim.get("base") == snapshot.base_sha and str(claim.get("reviewer_id", "")).isdigit()
            and int(claim["reviewer_id"]) in host.policy["reviewers"]
            and claim.get("verdict") == ledger.get("verdict"), "independent-claim-mismatch")
    allowed = {"live-ui-verified"} if host.policy["live_required"] else {"live-ui-verified", "unit-test-verified"}
    require(ledger.get("verdict") in allowed, "live-proof-missing" if host.policy["live_required"] else "independent-verdict-unverified")
    expected = checks(host.policy["required_checks"])
    require(type(rules) is list and any(type(r) is dict and r.get("type") == "merge_queue" for r in rules),
            "protected-merge-queue-required")
    # Read both active rulesets and classic protection. Unknown app identities cannot satisfy a pin.
    try:
        configured = set()
        for rule in rules:
            if rule["type"] == "required_status_checks":
                for item in rule["parameters"]["required_status_checks"]:
                    configured.add((item["context"], item["integration_id"]))
        classic = protection["required_status_checks"]
        if classic is not None:
            entries = classic["checks"]
            classic_checks = {(item["context"], item["app_id"]) for item in entries}
            require(set(classic["contexts"]) == {name for name, _ in classic_checks}, "required-check-policy-unknown")
            configured.update(classic_checks)
    except (KeyError, TypeError, ValueError) as exc:
        raise Hold("required-check-policy-unknown") from exc
    require(configured == expected and bool(expected), "required-check-policy-mismatch")
    observed = receipt.get("current_checks")
    require(type(observed) is list, "required-check-missing")
    found = set()
    for check in observed:
        require(type(check) is dict and type(check.get("required")) is bool, "required-check-policy-unknown")
        if not check["required"]:
            continue
        key = (check.get("name"), check.get("app_id"))
        require(key in expected and key not in found, "required-check-identity-mismatch")
        require(check.get("head_sha") == snapshot.head_sha and check.get("observed_state") == "pass"
                and check.get("kind") == "CheckRun" and check.get("status") == "COMPLETED"
                and check.get("conclusion") == "SUCCESS",
                "required-check-not-passing")
        found.add(key)
    require(found == expected, "required-check-missing")
    return {"status": "eligible", "repository": snapshot.repository, "number": snapshot.number,
            "head_sha": snapshot.head_sha, "base_sha": snapshot.base_sha, "patch_id": patch_id,
            "policy_sha256": host.policy_pin, "run_id": acceptance["runId"], "review_id": claim.get("review_id")}


def verify_acceptance(host, snapshot, remaining):
    a = host.policy["acceptance"]
    try:
        manifest, node = absolute(a["manifest"]), absolute(a["node"])
        checker = Path(__file__).with_name("check-plan.mjs")
        implementation = Path(__file__).with_name("acceptance.mjs")
        require(digest(manifest.read_bytes()) == a["manifest_sha256"]
                and digest(node.read_bytes()) == a["node_sha256"], "acceptance-pin-mismatch")
        checker_hash = digest(checker.read_bytes() + b"\0" + implementation.read_bytes())
        require(checker_hash == a["checker_sha256"], "acceptance-checker-pin-mismatch")
        result = subprocess.run([str(node), str(checker), "acceptance", "check", str(manifest),
                                 "--store", a["store"]], capture_output=True, text=True,
                                timeout=max(0.001, remaining()), check=False)
        require(result.returncode == 0, "acceptance-not-current")
        report = decode(result.stdout)
        require(type(report) is dict and report.get("repoRoot") == str(absolute(a["repo_path"]))
                and report.get("head") == snapshot.head_sha, "acceptance-identity-mismatch")
        return report
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Hold("acceptance-unavailable") from exc


def verify_ledger(host, snapshot, deadline):
    p = host.policy
    store = absolute(p["ledger_store"])
    try:
        before = (store / "ledger.tsv").read_bytes()
        with orch.forge_deadline(deadline):
            result = orch.ledger_decision(store, snapshot.repository, snapshot.number, snapshot.head_sha,
                                          snapshot.base_sha, set(p["reviewers"]), p["acceptance"]["repo_path"],
                                          set(p["authors"]))
        require(before == (store / "ledger.tsv").read_bytes(), "ledger-changed")
        return result
    except (orch.StoreError, OSError, ValueError, TypeError) as exc:
        raise Hold("independent-verdict-unverified") from exc


class Journal:
    """One durable intent per repository/PR. An interrupted intent never retries itself."""

    def __init__(self, host, snapshot):
        directory = absolute(host.policy["state_directory"])
        name = digest(f"{snapshot.repository.casefold()}#{snapshot.number}".encode()) + ".json"
        self.path = directory / name

    def read(self):
        try:
            return decode(self.path.read_bytes())
        except FileNotFoundError:
            return None
        except OSError as exc:
            raise Hold("request-journal-unavailable") from exc

    def begin(self, decision):
        try:
            with self.path.open("x", encoding="utf-8") as stream:
                json.dump({"decision": decision, "status": "intent"}, stream, sort_keys=True)
                stream.flush()
                os.fsync(stream.fileno())
        except FileExistsError as exc:
            raise Hold("request-already-recorded") from exc
        except OSError as exc:
            raise Hold("request-journal-unavailable") from exc

    def update(self, record):
        # Replace atomically. A crash leaves either the original intent or the complete update.
        import tempfile
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.path.parent,
                                             delete=False) as stream:
                temporary = Path(stream.name)
                json.dump(record, stream, sort_keys=True)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.path)
        except OSError as exc:
            raise Hold("request-journal-unavailable") from exc
