from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "skills/harness/scripts"))
from landing_guard import Hold, Host, receipt_decision
import orch


class LandingDecisionTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = SimpleNamespace(
            id="PR_12", repository="fixture/project", number=12, head_sha="a" * 40,
            base_sha="b" * 40, head_ref="topic", base_ref="main", state="OPEN",
            draft=False, review_decision="APPROVED", mergeable="MERGEABLE", merge_state="CLEAN")
        policy = {"repository": "fixture/project", "base_ref": "main", "expires_at": 4102444800,
                  "queue_verified_until": 4102444800, "live_required": True,
                  "reviewers": [200], "authors": [100],
                  "required_checks": [{"name": "ci", "app_id": 42}],
                  "queue_checks": [{"name": "ci", "app_id": 42}]}
        authority = {"policy_sha256": "pinned", "repository": "fixture/project", "pr": 12,
                     "head": "a" * 40, "base": "b" * 40, "patch_id": "c" * 40,
                     "action": "merge", "expires_at": 4102444800}
        self.host = Host(policy, authority, "pinned")
        identity = {key: getattr(self.snapshot, key) for key in
                    ("id", "repository", "number", "head_sha", "base_sha", "base_ref",
                     "head_ref", "state", "draft")}
        self.receipt = {"capture_status": "complete", "repository": "fixture/project", "number": 12,
                        "before": dict(identity), "after": dict(identity), "review_threads": [],
                        "current_checks": [{"name": "ci", "app_id": 42, "head_sha": "a" * 40,
                                            "required": True, "kind": "CheckRun", "status": "COMPLETED",
                                            "conclusion": "SUCCESS", "observed_state": "pass"}]}
        self.acceptance = {"ready": True, "head": "a" * 40, "runId": "run-1"}
        self.ledger = {"status": "PASS", "pr": "12", "sha": "a" * 40, "verdict": "live-ui-verified",
                       "reconciliation_required": False,
                       "current_head_ledger": {"repository": "fixture/project", "pr": "12",
                                               "sha": "a" * 40, "base": "b" * 40, "reviewer_id": "200",
                                               "review_id": "300", "verdict": "live-ui-verified"}}
        self.rules = [{"type": "merge_queue"}, {"type": "required_status_checks",
                      "parameters": {"required_status_checks": [{"context": "ci", "integration_id": 42}]}}]
        self.protection = {"required_status_checks": None}

    def decide(self):
        return receipt_decision(self.snapshot, self.receipt, self.host, self.ledger,
                                self.acceptance, self.rules, self.protection, "c" * 40)

    def test_complete_evidence_is_eligible(self):
        self.assertEqual(self.decide()["status"], "eligible")

    def test_each_required_fact_fails_closed(self):
        cases = [
            ("snapshot", "state", "CLOSED", "pr-not-open-or-draft"),
            ("snapshot", "draft", True, "pr-not-open-or-draft"),
            ("snapshot", "review_decision", "CHANGES_REQUESTED", "review-not-approved"),
            ("snapshot", "mergeable", "UNKNOWN", "merge-state-blocked"),
            ("snapshot", "merge_state", "BLOCKED", "merge-state-blocked"),
            ("policy", "repository", "other/project", "host-repository-mismatch"),
            ("policy", "base_ref", "release", "host-base-ref-mismatch"),
            ("policy", "expires_at", 1, "host-policy-expired"),
            ("policy", "queue_verified_until", 1, "host-policy-expired"),
            ("authority", "expires_at", 1, "action-authority-expired"),
            ("authority", "policy_sha256", "other", "action-authority-scope-mismatch"),
            ("authority", "repository", "other/project", "action-authority-scope-mismatch"),
            ("authority", "pr", 13, "action-authority-scope-mismatch"),
            ("authority", "head", "d" * 40, "action-authority-scope-mismatch"),
            ("authority", "base", "d" * 40, "action-authority-scope-mismatch"),
            ("authority", "patch_id", "d" * 40, "action-authority-scope-mismatch"),
            ("authority", "action", "push", "action-authority-scope-mismatch"),
            ("receipt", "capture_status", "incomplete", "receipt-incomplete"),
            ("receipt", "repository", "other/project", "receipt-incomplete"),
            ("receipt", "after", {}, "receipt-identity-changed"),
            ("receipt", "review_threads", [{"resolved": False}], "review-thread-unresolved"),
            ("receipt", "current_checks", [], "required-check-missing"),
            ("acceptance", "ready", False, "acceptance-not-current"),
            ("acceptance", "head", "d" * 40, "acceptance-not-current"),
            ("acceptance", "runId", "", "acceptance-not-current"),
            ("ledger", "status", "HOLD", "independent-verdict-unverified"),
            ("ledger", "sha", "d" * 40, "independent-verdict-unverified"),
            ("ledger", "pr", "13", "independent-verdict-unverified"),
            ("ledger", "reconciliation_required", True, "independent-verdict-unverified"),
            ("ledger", "current_head_ledger", None, "independent-claim-mismatch"),
            ("ledger", "verdict", "unit-test-verified", "independent-claim-mismatch"),
        ]
        for group, key, value, reason in cases:
            with self.subTest(group=group, key=key):
                self.setUp()
                target = {"snapshot": self.snapshot, "policy": self.host.policy,
                          "authority": self.host.authority, "receipt": self.receipt,
                          "acceptance": self.acceptance, "ledger": self.ledger}[group]
                if group == "snapshot":
                    setattr(target, key, value)
                else:
                    target[key] = value
                with self.assertRaisesRegex(Hold, reason):
                    self.decide()

    def test_required_check_and_independent_claim_mutations(self):
        check_cases = [("required", False, "required-check-missing"),
                       ("app_id", 43, "required-check-identity-mismatch"),
                       ("head_sha", "d" * 40, "required-check-not-passing"),
                       ("observed_state", "pending", "required-check-not-passing"),
                       ("observed_state", "fail", "required-check-not-passing"),
                       ("conclusion", "SKIPPED", "required-check-not-passing"),
                       ("conclusion", "NEUTRAL", "required-check-not-passing")]
        for key, value, reason in check_cases:
            with self.subTest(key=key, value=value):
                self.setUp()
                self.receipt["current_checks"][0][key] = value
                with self.assertRaisesRegex(Hold, reason):
                    self.decide()
        for key, value in [("repository", "other/project"), ("base", "d" * 40),
                           ("reviewer_id", "100"), ("pr", "13"), ("sha", "d" * 40)]:
            with self.subTest(key=key):
                self.setUp()
                self.ledger["current_head_ledger"][key] = value
                with self.assertRaisesRegex(Hold, "independent-claim-mismatch"):
                    self.decide()
        self.setUp()
        self.ledger["verdict"] = self.ledger["current_head_ledger"]["verdict"] = "unit-test-verified"
        with self.assertRaisesRegex(Hold, "live-proof-missing"):
            self.decide()

    def test_queue_and_policy_must_be_known(self):
        for rules, protection, reason in [
            ([], self.protection, "protected-merge-queue-required"),
            ([{"type": "merge_queue"}], self.protection, "required-check-policy-mismatch"),
            (self.rules, {}, "required-check-policy-unknown"),
        ]:
            with self.subTest(reason=reason):
                self.rules, self.protection = rules, protection
                with self.assertRaisesRegex(Hold, reason):
                    self.decide()

    def test_text_scores_and_owner_checks_cannot_grant_review(self):
        self.ledger = {"status": "PASS", "verdict": "approved", "score": 100,
                       "worker_text": "approved", "owner_check": "pass"}
        with self.assertRaisesRegex(Hold, "independent-verdict-unverified"):
            self.decide()

    def test_ledger_forge_reads_obey_the_landing_deadline(self):
        with patch.object(orch.subprocess, "run") as run:
            with orch.forge_deadline(time.monotonic() - 1):
                with self.assertRaisesRegex(orch.ForgeReadError, "deadline"):
                    orch.gh_json(["api", "fixture"], ROOT)
            run.assert_not_called()
            run.return_value = SimpleNamespace(returncode=0, stdout="{}", stderr="")
            with orch.forge_deadline(time.monotonic() + 2):
                self.assertEqual(orch.gh_json(["api", "fixture"], ROOT), {})
            self.assertGreater(run.call_args.kwargs["timeout"], 0)
            self.assertLessEqual(run.call_args.kwargs["timeout"], 2)
