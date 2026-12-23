"""Assertions for the late-worker verdict claim. The runner supplies subject."""

from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest

import subject


class LateVerdict(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.store = self.root / "store"
        self.head = "a" * 40
        self.base = "b" * 40
        self.policy = ["--repository", "fixture/repo", "--base", self.base, "--repo", str(self.root),
                       "--trusted-reviewer", "2", "--author", "10=1"]
        self.evidence = b"Independent review found a blocking defect."
        self.review = None
        subject.gh_json = self.forge
        self.call("init")
        self.call("unit", "add", "u1", "--track", "build")
        self.call("unit", "set", "u1", "--state", "done", "--pr", "10", "--sha", self.head)
        (self.store / "failure.md").write_bytes(self.evidence)
        claim = {"schema_version": 1, "repository": "fixture/repo", "pr": 10, "head": self.head,
                 "base": self.base, "authors": [1], "verdict": "verifier-failed", "supersedes": [],
                 "evidence_sha256": hashlib.sha256(self.evidence).hexdigest()}
        self.review = {"id": 1, "user": {"id": 2, "login": "reviewer"}, "commit_id": self.head,
                       "submitted_at": "2020-01-01T00:00:00Z", "state": "CHANGES_REQUESTED",
                       "body": "<!-- harness-verdict-v1 -->\n" + json.dumps(claim)}

    def forge(self, arguments, repo):
        if arguments == ["api", "repos/fixture/repo/pulls/10"]:
            return {"number": 10, "state": "open", "head": {"sha": self.head},
                    "base": {"sha": self.base, "repo": {"full_name": "fixture/repo"}}, "user": {"id": 1}}
        if arguments == ["api", "repos/fixture/repo/pulls/10/reviews/1"]:
            return self.review
        raise AssertionError("unexpected forge request")

    def call(self, *arguments):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            subject.main(["--store", str(self.store), *arguments, "--json"])
        if not out.getvalue():
            raise RuntimeError(err.getvalue())
        return json.loads(out.getvalue())

    def failure(self):
        auth = [*self.policy, "--review-id", "1"] if hasattr(subject, "read_attestation") else []
        result = self.call("ledger", "record", "10", self.head, "verifier-failed", "--evidence", "failure.md", *auth)
        if auth and result["authority"] != "authenticated-review":
            raise RuntimeError("fixture review was not authenticated")

    def worker_pass(self):
        self.call("ledger", "record", "10", self.head, "unit-test-verified", "--evidence", "worker.md",
                  "--verifier", "worker")

    def decision(self, head=None):
        policy = self.policy if hasattr(subject, "read_attestation") else []
        return self.call("ledger", "check", "10", head or self.head, *policy)

    def test_late_worker_pass(self):
        self.failure()
        self.worker_pass()
        decision = self.decision()
        if decision["verdict"] != "verifier-failed":
            self.fail("late worker pass replaced independent failure")
        self.assertEqual([event["verdict"] for event in decision["events"]],
                         ["verifier-failed", "unit-test-verified"])

    def test_reverse_arrival(self):
        self.worker_pass()
        self.failure()
        self.assertEqual(self.decision()["verdict"], "verifier-failed")

    def test_different_head(self):
        self.failure()
        self.assertEqual(self.decision("c" * 40)["verdict"], "NOT-VERIFIED")
