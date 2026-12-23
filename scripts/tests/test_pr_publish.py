import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from pr_landing_fixture import LandingFixture


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "skills/harness/scripts/pr_publish.py"
FIXTURE = Path(__file__).parent / "fixtures/pr_publish_gh.py"
LAUNCHER = FIXTURE.with_name("pr_cli_launcher.py")
GIT_FIXTURE = FIXTURE.with_name("pr_publish_git.py")
REQUEST_ID = "630b9d5e-3f2a-4f7e-8b0c-2d5f9a8c1e42"


class PrPublishTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.remote = self.root / "fork.git"
        self.base_remote = self.root / "base.git"
        self.work = self.root / "work"
        self.work.mkdir()
        self.hooks = self.root / "hooks"
        self.hooks.mkdir()
        self.git_executable = shutil.which("git")
        if not self.git_executable:
            self.fail("Git is required for the local publication fixture")
        self.scenario_path = self.root / "scenario.json"
        self.log = self.root / "calls.jsonl"
        self.env = {**os.environ, "PR_TEST_GH_FIXTURE": str(FIXTURE),
                    "PR_TEST_GIT": self.git_executable, "PR_TEST_GIT_FIXTURE": str(GIT_FIXTURE),
                    "PR_TEST_PYTHON": sys.executable, "PR_TEST_GIT_RACE": "",
                    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
                    "GIT_ALLOW_PROTOCOL": "file",
                    "PUBLISH_SCENARIO": str(self.scenario_path), "PUBLISH_LOG": str(self.log)}
        self.git("init", "--bare", str(self.remote))
        self.git("init", "--bare", str(self.base_remote))
        self.git("init", "-b", "guessed-topic")
        self.git("config", "user.email", "fixture@example.invalid")
        self.git("config", "user.name", "Fixture")
        self.git("config", "core.hooksPath", str(self.hooks))
        self.git("config", f"url.{self.remote.as_uri()}.insteadOf", "git@github.com:contributor/fork.git")
        self.git("remote", "add", "origin", str(self.base_remote))
        self.base = self.commit("base")
        self.head = self.commit("initial")
        self.git("push", str(self.remote), "HEAD:refs/heads/actual-topic")
        self.new_head = self.commit("fixed")
        self.git("push", str(self.remote), "HEAD:refs/testing/prepared")
        self.git("--git-dir", str(self.remote), "update-ref", "-d", "refs/testing/prepared")
        self.snapshot = {
            "id": "PR_fixture", "number": 12, "url": "https://github.com/fixture/project/pull/12",
            "headRefOid": self.head, "headRefName": "actual-topic",
            "headRepository": {"nameWithOwner": "contributor/fork",
                               "url": "https://github.com/contributor/fork",
                               "sshUrl": "git@github.com:contributor/fork.git"},
            "baseRefOid": self.base, "baseRefName": "main", "state": "OPEN", "isDraft": False,
            "mergeable": "MERGEABLE", "mergeStateStatus": "CLEAN", "reviewDecision": "APPROVED",
            "mergedAt": None, "autoMergeRequest": None,
        }
        self.scenario = {"snapshots": [self.snapshot], "remote": str(self.remote),
                         "head_from_remote": True}
        self.landing = LandingFixture(self.root, self.work, self.head, self.base, self.env, self.git)
        self.scenario.update(self.landing.data(self.head))

    def git(self, *arguments, check=True, input=None):
        return subprocess.run([self.git_executable, *arguments], cwd=self.work, env=self.env,
                              input=input, text=True, capture_output=True, check=check, timeout=10)

    def commit(self, content):
        (self.work / "content").write_text(content)
        self.git("add", "content")
        self.git("commit", "-m", content)
        return self.git("rev-parse", "HEAD").stdout.strip()

    def run_cli(self, action="push", *arguments, execute=True):
        self.scenario_path.write_text(json.dumps(self.scenario))
        self.log.unlink(missing_ok=True)
        result = subprocess.run([sys.executable, str(LAUNCHER), str(SCRIPT), action, "--repo", "fixture/project",
                                 "12", "--expected-head", self.head, *arguments,
                                 *(["--execute"] if action == "merge" and execute else [])], cwd=self.work,
                                env=self.env, capture_output=True, text=True, timeout=10)
        self.assertTrue(self.log.exists(), result.stderr)
        calls = [json.loads(line) for line in self.log.read_text().splitlines()]
        self.assertEqual(calls[0]["arguments"][:2], ["api", "graphql"])
        self.assertEqual(calls[0]["payload"]["variables"], {"owner": "fixture", "name": "project", "number": 12})
        return result

    def refs(self, repository):
        result = self.git("--git-dir", str(repository), "for-each-ref", "--format=%(refname) %(objectname)")
        return dict(line.split() for line in result.stdout.splitlines())

    def mutations(self):
        calls = [json.loads(line) for line in self.log.read_text().splitlines()] if self.log.exists() else []
        return [call for call in calls if "PUT" in call["arguments"]]

    def test_push_updates_exact_existing_fork_ref_not_local_or_origin_branch(self):
        result = self.run_cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.refs(self.remote), {"refs/heads/actual-topic": self.new_head})
        self.assertEqual(self.refs(self.base_remote), {})
        receipt = json.loads(result.stdout)
        self.assertEqual(receipt["head_repository"], "contributor/fork")
        self.assertEqual(receipt["head_ref"], "actual-topic")
        self.assertEqual(receipt["status"], "published")

    def test_missing_branch_is_not_created(self):
        self.git("--git-dir", str(self.remote), "update-ref", "-d", "refs/heads/actual-topic")
        result = self.run_cli()
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("does not exist", result.stderr)
        self.assertEqual(self.refs(self.remote), {})

    def test_https_transport_uses_github_target_and_confirms_published_head(self):
        self.git("config", f"url.{self.remote.as_uri()}.insteadOf", "https://github.com/contributor/fork.git")
        result = self.run_cli("push", "--transport", "https")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.refs(self.remote), {"refs/heads/actual-topic": self.new_head})

    def test_unconfirmed_push_reports_failure_without_retrying_or_creating_refs(self):
        self.scenario["head_from_remote"] = False
        result = self.run_cli()
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("publication not confirmed", result.stderr)
        self.assertEqual(self.refs(self.remote), {"refs/heads/actual-topic": self.new_head})
        self.assertEqual(self.refs(self.base_remote), {})

    def test_missing_head_repository_cannot_publish(self):
        self.snapshot["headRepository"] = None
        result = self.run_cli()
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("head repository", result.stderr)
        self.assertEqual(self.refs(self.remote), {"refs/heads/actual-topic": self.head})

    def test_stale_expected_head_and_remote_movement_cannot_overwrite_changes(self):
        for github_matches in (True, False):
            with self.subTest(github_matches=github_matches):
                self.scenario["head_from_remote"] = github_matches
                self.git("--git-dir", str(self.remote), "update-ref", "refs/heads/actual-topic", self.new_head)
                result = self.run_cli()
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("head", result.stderr)
                self.assertEqual(self.refs(self.remote), {"refs/heads/actual-topic": self.new_head})

    def test_deleted_or_moved_branch_between_read_and_push_is_not_recreated_or_overwritten(self):
        for replacement in (None, self.new_head):
            with self.subTest(replacement=replacement):
                self.git("--git-dir", str(self.remote), "update-ref", "refs/heads/actual-topic", self.head)
                hook = self.hooks / "pre-push"
                hook.write_text('#!/bin/sh\nexec "$PR_TEST_PYTHON" "$PR_TEST_GIT_FIXTURE" --move\n',
                                encoding="utf-8", newline="\n")
                hook.chmod(0o755)
                self.env.update(RACE_REMOTE=str(self.remote), RACE_HEAD=replacement or "")
                if replacement is None:
                    self.env["RACE_DELETE"] = "1"
                else:
                    self.env.pop("RACE_DELETE", None)
                result = self.run_cli()
                self.assertEqual(result.returncode, 2, result.stderr)
                expected = {"refs/heads/actual-topic": replacement} if replacement else {}
                self.assertEqual(self.refs(self.remote), expected)

    def test_push_never_overwrites_a_remote_that_moved_after_the_last_check(self):
        other = self.git("commit-tree", "HEAD^{tree}", "-p", self.head, "-m", "other").stdout.strip()
        self.git("push", str(self.remote), f"{other}:refs/testing/other")
        self.git("--git-dir", str(self.remote), "update-ref", "-d", "refs/testing/other")
        self.env.update(PR_TEST_GIT_RACE="1", RACE_REMOTE=str(self.remote), RACE_HEAD=other)
        result = self.run_cli()
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(self.refs(self.remote), {"refs/heads/actual-topic": other})

    def test_rewrite_requires_explicit_flag_and_still_uses_expected_head(self):
        self.git("checkout", "--orphan", "rewrite")
        rewritten = self.commit("rewrite")
        result = self.run_cli()
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(self.refs(self.remote), {"refs/heads/actual-topic": self.head})
        result = self.run_cli("push", "--allow-rewrite")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.refs(self.remote), {"refs/heads/actual-topic": rewritten})

    def stack(self, predecessor_merged=False):
        return [{"number": 5, "pull_requests": [
            {"number": 11, "state": "closed" if predecessor_merged else "open",
             "merged_at": "2026-10-23T01:00:00Z" if predecessor_merged else None,
             "head": {"sha": self.head}},
            {"number": 12, "state": "open", "merged_at": None, "head": {"sha": self.head}},
            {"number": 13, "state": "open", "merged_at": None, "head": {"sha": self.new_head}},
        ]}]

    def prepare_merge(self, response):
        self.scenario["head_from_remote"] = False
        self.scenario["merge_response"] = response
        merged = {**self.snapshot, "state": "MERGED", "mergedAt": "2026-10-23T01:00:00Z"}
        self.scenario["snapshots"] = [self.snapshot] * 4 + [merged]

    def test_native_stack_refuses_unmerged_predecessor_without_mutation(self):
        self.scenario["stacks"] = self.stack()
        for state in ("open", "closed"):
            with self.subTest(state=state):
                self.scenario["stacks"][0]["pull_requests"][0]["state"] = state
                result = self.run_cli("merge")
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("predecessor #11", result.stderr)
                self.assertEqual(self.mutations(), [])

    def test_native_stack_holds_when_atomic_topology_guard_is_unavailable(self):
        self.scenario["stacks"] = self.stack(predecessor_merged=True)
        self.prepare_merge({"status": "pending", "details": {"uuid": REQUEST_ID,
                            "expected_head_sha": self.head, "merge_method": "squash",
                            "merge_action": "default", "bypass_rules": False}})
        self.scenario["poll_response"] = {"status": "merged", "details": {"sha": self.new_head}}
        result = self.run_cli("merge")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("native-stack-atomicity-unavailable", result.stderr)
        self.assertEqual(self.mutations(), [])

    def test_standalone_merge_uses_same_guarded_api(self):
        self.prepare_merge({"status": "merged", "details": {"sha": self.new_head}})
        result = self.run_cli("merge")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(self.mutations()), 1)
        self.assertEqual(self.mutations()[0]["payload"], {"sha": self.head, "merge_method": "squash",
                                                         "merge_action": "default", "bypass_rules": False})

    def test_changed_head_or_target_before_merge_prevents_mutation(self):
        for change in ({"headRefOid": self.new_head}, {"headRefName": "renamed"}, {"baseRefName": "release"}):
            with self.subTest(change=change):
                self.scenario["head_from_remote"] = False
                self.scenario["snapshots"] = [self.snapshot, {**self.snapshot, **change}]
                result = self.run_cli("merge")
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertEqual(self.mutations(), [])

    def test_pending_queue_and_failure_are_not_reported_merged_or_retried(self):
        for response in ({"status": "enqueued", "details": {"uuid": REQUEST_ID,
                          "expected_head_sha": self.head, "merge_method": "squash",
                          "merge_action": "default", "bypass_rules": False}},
                         {"status": "failed", "details": {"message": "Required check failed"}},
                         {"status": "pending", "details": {"uuid": REQUEST_ID,
                          "expected_head_sha": self.head, "merge_method": "squash",
                          "merge_action": "default", "bypass_rules": False}}):
            with self.subTest(status=response["status"]), tempfile.TemporaryDirectory(dir=self.landing.state) as state:
                self.landing.policy["state_directory"] = state
                self.landing.save()
                self.prepare_merge(response)
                self.scenario["poll_response"] = response
                result = self.run_cli("merge", "--wait", "0")
                self.assertEqual(result.returncode, 2 if response["status"] == "failed" else 3, result.stderr)
                self.assertEqual(len(self.mutations()), 1)
                if response["status"] != "failed":
                    self.assertEqual(json.loads(result.stdout)["status"], response["status"])

    def test_async_merged_response_requires_pr_state_confirmation(self):
        self.prepare_merge({"status": "merged", "details": {"sha": self.new_head}})
        self.scenario["snapshots"] = [self.snapshot]
        result = self.run_cli("merge")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("not confirmed", result.stderr)

    def test_ambiguous_stack_or_pending_request_does_not_fall_back_to_legacy_merge(self):
        self.scenario["stacks"] = self.stack(True) * 2
        result = self.run_cli("merge")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(self.mutations(), [])
        self.scenario["stacks"] = []
        self.scenario["merge_error"] = "HTTP 409: another merge request is pending"
        result = self.run_cli("merge")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(len(self.mutations()), 1)
        self.assertIn("another merge request is pending", result.stderr)

    def test_draft_pr_is_not_merged(self):
        self.scenario["snapshots"] = [{**self.snapshot, "isDraft": True}] * 3
        result = self.run_cli("merge")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("draft", result.stderr)
        self.assertEqual(self.mutations(), [])

    def test_closed_pr_is_neither_pushed_nor_merged(self):
        self.scenario["snapshots"] = [{**self.snapshot, "state": "CLOSED"}] * 3
        for action in ("push", "merge"):
            with self.subTest(action=action):
                result = self.run_cli(action)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("not open", result.stderr)
                self.assertEqual(self.mutations(), [])
                self.assertEqual(self.refs(self.remote), {"refs/heads/actual-topic": self.head})

    def test_pending_merge_with_different_options_is_rejected(self):
        details = {"uuid": REQUEST_ID, "expected_head_sha": self.head, "merge_method": "squash",
                   "merge_action": "default", "bypass_rules": False}
        for key, value in (("bypass_rules", True), ("merge_method", "merge"), ("expected_head_sha", self.new_head)):
            with self.subTest(key=key), tempfile.TemporaryDirectory(dir=self.landing.state) as state:
                self.landing.policy["state_directory"] = state
                self.landing.save()
                response = {"status": "pending", "details": {**details, key: value}}
                self.prepare_merge(response)
                self.scenario["poll_response"] = response
                result = self.run_cli("merge", "--wait", "1")
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("differ from guarded request", result.stderr)

    def test_head_url_that_does_not_match_the_github_identity_is_not_pushed_to(self):
        for url in ("https://github.com/someone-else/fork", "http://github.com/contributor/fork",
                    "https://user@github.com/contributor/fork"):
            with self.subTest(url=url):
                self.snapshot["headRepository"] = {**self.snapshot["headRepository"], "url": url}
                self.scenario["snapshots"] = [self.snapshot] * 3
                result = self.run_cli("push", "--transport", "https")
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("does not match GitHub identity", result.stderr)
                self.assertEqual(self.refs(self.remote), {"refs/heads/actual-topic": self.head})


if __name__ == "__main__":
    unittest.main()
