"""Trusted host and forge data for offline landing tests."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "skills/harness/scripts"))
import orch


def sha(data):
    return hashlib.sha256(data).hexdigest()


class LandingFixture:
    def __init__(self, root, work, head, base, env, git):
        self.root = root / "host"
        self.root.mkdir()
        self.state = self.root / "state"
        self.state.mkdir()
        self.store = self.root / "ledger"
        self.store.mkdir()
        self.manifest = work / "acceptance.json"
        self.manifest.write_text('{"fixture": true}', encoding="utf-8")
        self.node = Path(sys.executable).resolve()
        scripts = ROOT / "skills/harness/scripts"
        checker_hash = sha((scripts / "check-plan.mjs").read_bytes() + b"\0" + (scripts / "acceptance.mjs").read_bytes())
        self.policy = {"version": 1, "repository": "fixture/project", "expires_at": int(time.time()) + 3600,
                       "reviewers": [200], "authors": [100], "required_checks": [{"name": "ci", "app_id": 42}],
                       "queue_checks": [{"name": "ci", "app_id": 42}], "queue_verified_until": int(time.time()) + 3600,
                       "base_ref": "main", "native_stacks_disabled": True,
                       "live_required": True, "ledger_store": str(self.store), "state_directory": str(self.state),
                       "acceptance": {"repo_path": str(work.resolve()), "manifest": str(self.manifest.resolve()),
                                      "manifest_sha256": sha(self.manifest.read_bytes()), "store": str(self.root),
                                      "node": str(self.node), "node_sha256": sha(self.node.read_bytes()),
                                      "checker_sha256": checker_hash}}
        diff = git("diff", "--binary", "--full-index", base, head, "--").stdout
        result = subprocess.run([sys.executable, "-c", "pass"], capture_output=True, check=True)
        assert result.returncode == 0
        patch = git("patch-id", "--stable", input=diff).stdout.split()[0]
        self.authority = {"version": 1, "policy_sha256": "", "repository": "fixture/project", "pr": 12,
                          "head": head, "base": base, "patch_id": patch, "action": "merge",
                          "expires_at": int(time.time()) + 3600}
        evidence = self.store / "proof.txt"
        evidence.write_text("independent live proof", encoding="utf-8")
        self.claim = {"schema_version": 1, "repository": "fixture/project", "pr": 12, "head": head, "base": base,
                      "authors": [100], "verdict": "live-ui-verified", "evidence_sha256": sha(evidence.read_bytes()),
                      "supersedes": []}
        row = {"pr": "12", "sha": head, "verdict": "live-ui-verified", "evidence": "proof.txt", "verifier": "reviewer",
               "ts": "2026-01-01T00:00:00Z", "repository": "fixture/project", "base": base, "review_id": "300",
               "reviewer_id": "200", "authors": "[100]", "evidence_sha256": self.claim["evidence_sha256"],
               "supersedes": "[]", "review_claim": ""}
        row["event_id"] = orch.event_identity(row)
        orch.write_table(self.store / "ledger.tsv", orch.LEDGER_FIELDS, [row])
        self.pull = {"number": 12, "state": "open", "head": {"sha": head}, "base": {
            "sha": base, "repo": {"full_name": "fixture/project"}}, "user": {"id": 100}}
        self.review = {"id": 300, "user": {"id": 200, "login": "reviewer"}, "commit_id": head,
                       "state": "APPROVED", "submitted_at": "2026-01-01T00:00:00Z",
                       "body": "<!-- harness-verdict-v1 -->\n" + json.dumps(self.claim)}
        self.rules = [{"type": "merge_queue"}, {"type": "required_status_checks", "parameters": {
            "required_status_checks": [{"context": "ci", "integration_id": 42}]}}]
        self.protection = {"required_status_checks": {"contexts": ["ci"], "checks": [{"context": "ci", "app_id": 42}]}}
        self.env = env
        env.update(HARNESS_LANDING_HOST=str(self.root.resolve()), PR_TEST_NODE=str(self.node))
        self.save()

    def save(self):
        policy = json.dumps(self.policy, sort_keys=True).encode()
        self.authority["policy_sha256"] = sha(policy)
        authority = json.dumps(self.authority, sort_keys=True).encode()
        (self.root / "policy.json").write_bytes(policy)
        (self.root / "authority.json").write_bytes(authority)
        self.env.update(HARNESS_LANDING_POLICY_SHA256=sha(policy), HARNESS_LANDING_AUTHORITY_SHA256=sha(authority))

    def data(self, head):
        return {"pull": self.pull, "review": self.review, "rules": self.rules, "protection": self.protection,
                "acceptance": {"ready": True, "head": head, "runId": "fixture-run",
                               "repoRoot": self.policy["acceptance"]["repo_path"]}}
