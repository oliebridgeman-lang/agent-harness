import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from fixtures.upstream_cli_launcher import fixture_commands

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
import monitor_upstream as monitor


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], stderr=subprocess.DEVNULL).decode().strip()


def commit_archive(root):
    blob = subprocess.check_output(["git", "-C", str(root), "hash-object", "-w", "--stdin"], input=b"archive")
    rows = (f"100644 {blob.decode().strip()}\tarchive/{index:05d}-{'x' * 88}\n" for index in range(16000))
    subprocess.run(["git", "-C", str(root), "update-index", "--index-info"], input="".join(rows).encode(), check=True)
    git(root, "commit", "-qm", "Add unrelated archive")


class RepositoryFixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="monitor-test-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.upstream = self.root / "upstream"
        self.upstream.mkdir()
        git(self.upstream, "init", "-b", "main")
        git(self.upstream, "config", "user.email", "test@example.invalid")
        git(self.upstream, "config", "user.name", "Fixture")
        self.write("watched/SKILL.md", "upstream skill\n")
        self.write("watched/helper.txt", "helper\n")
        self.write("outside.txt", "outside\n")
        self.before = self.commit()
        self.harness = self.root / "harness"
        (self.harness / "skills" / "sample").mkdir(parents=True)
        (self.harness / "skills" / "sample" / "SKILL.md").write_text("customized skill\n")
        (self.harness / "registry").mkdir()
        self.source = {"id": "source", "relationship": "adapted", "repository": "https://example.invalid/upstream",
                       "ref": "main", "paths": ["watched/"], "baseline_revision": self.before,
                       "last_reviewed_revision": self.before, "last_incorporated_revision": self.before}
        self.write_registry()
        fixture = self

        class FixtureGit(monitor.Git):
            fetches = []

            def fetch(self, repository, ref):
                self.fetches.append((repository, ref))
                self.command("-c", "protocol.file.allow=always", "fetch", "--no-tags", "--", str(fixture.upstream), ref)
                return self.command("rev-parse", "FETCH_HEAD^{commit}").decode().strip()

        self.transport = FixtureGit

    def write_registry(self, source=None):
        record = {"maintenance_notes": "Keep local customizations.", "reviewed_on": "2020-01-01",
                  "sources": [source or self.source]}
        self.index = {"schema_version": 1, "skills": {"sample": record}}
        self.save_registry()

    def save_registry(self):
        (self.harness / "registry" / "skills.json").write_text(json.dumps(self.index))

    def write(self, path, text):
        target = self.upstream / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)

    def commit(self):
        git(self.upstream, "add", "-A")
        git(self.upstream, "commit", "-m", "fixture", "--allow-empty")
        return git(self.upstream, "rev-parse", "HEAD")

    def collect(self):
        before = (self.harness / "registry" / "skills.json").read_bytes()
        report = monitor.collect(self.harness, git_factory=self.transport)
        self.assertEqual(before, (self.harness / "registry" / "skills.json").read_bytes())
        return report


class DetectorTests(RepositoryFixture):
    def test_unrelated_head_does_not_change_identity(self):
        first = self.collect()
        self.write("outside.txt", "unrelated\n")
        self.commit()
        second = self.collect()
        self.assertEqual("unchanged", second.results[0].status)
        self.assertNotEqual(first.results[0].head, second.results[0].head)
        self.assertEqual(monitor.fingerprint(monitor.compact(first, {})), monitor.fingerprint(monitor.compact(second, {})))

    def test_large_unrelated_tree_and_diff_preserve_boundary_renames(self):
        (self.upstream / "watched" / "helper.txt").rename(self.upstream / "helper.txt")
        (self.upstream / "outside.txt").rename(self.upstream / "watched" / "outside.txt")
        self.commit()
        commit_archive(self.upstream)
        result = self.collect().results[0]
        self.assertEqual("pending", result.status, result.error)
        self.assertEqual({("R", "watched/helper.txt", "helper.txt"), ("R", "outside.txt", "watched/outside.txt")},
                         {(change.kind, change.old_path, change.new_path) for change in result.changes})
        self.source["paths"] = ["watched/SKILL.md"]
        self.write_registry()
        self.assertEqual("unchanged", self.collect().results[0].status)
        self.source["paths"] = ["archive/"]
        self.write_registry()
        self.assertEqual("output-limit", self.collect().results[0].error)

    def test_change_and_entrypoint_customization_are_reported(self):
        self.write("watched/SKILL.md", "new upstream skill\n")
        self.commit()
        result = self.collect().results[0]
        self.assertEqual("pending", result.status)
        self.assertEqual(["watched/SKILL.md"], [c.new_path for c in result.changes])
        self.assertIn("+new upstream skill", result.upstream_patch)
        self.assertIn("+customized skill", result.customization_patch)
        self.assertIn("Supporting files have no declared local mapping", result.comparison_note)

    def test_literal_file_path_does_not_match_other_files(self):
        self.write("watched/[a].txt", "before\n")
        self.write("watched/a.txt", "before\n")
        self.source["last_reviewed_revision"] = self.commit()
        self.source["paths"] = ["watched/[a].txt"]
        self.write_registry()
        self.write("watched/a.txt", "unrelated\n")
        self.commit()
        self.assertEqual("unchanged", self.collect().results[0].status)
        self.write("watched/[a].txt", "after\n")
        self.commit()
        result = self.collect().results[0]
        self.assertEqual(["watched/[a].txt"], [c.new_path for c in result.changes])
        self.assertIn("+after", result.upstream_patch)
        self.assertNotIn("+unrelated", result.upstream_patch)

    def test_directory_replaced_with_file_is_missing(self):
        shutil.rmtree(self.upstream / "watched")
        self.write("watched", "replacement file\n")
        self.commit()
        result = self.collect().results[0]
        self.assertEqual("missing-path", result.error)
        self.assertEqual(("watched/",), result.missing_paths)
        self.assertFalse(any(c.new_path == "watched" for c in result.changes))

    def test_mode_change_changes_notification_identity(self):
        first = self.collect()
        git(self.upstream, "update-index", "--chmod=+x", "watched/helper.txt")
        git(self.upstream, "commit", "-m", "Change executable mode")
        result = self.collect().results[0]
        self.assertEqual("pending", result.status)
        self.assertEqual("100644", result.changes[0].old_mode)
        self.assertEqual("100755", result.changes[0].new_mode)
        self.assertEqual(result.changes[0].old_object, result.changes[0].new_object)
        self.assertNotEqual(monitor.fingerprint(monitor.compact(first, {})),
                            monitor.fingerprint(monitor.compact(monitor.Report((result,)), {})))

    def test_addition_and_deletion(self):
        self.write("watched/new.txt", "added\n")
        (self.upstream / "watched" / "helper.txt").unlink()
        self.commit()
        result = self.collect().results[0]
        self.assertEqual({"A", "D"}, {c.kind for c in result.changes})
        self.assertIn("+added", result.upstream_patch)
        self.assertIn("-helper", result.upstream_patch)

    def test_renames_across_both_watched_boundaries(self):
        (self.upstream / "watched" / "helper.txt").rename(self.upstream / "helper.txt")
        (self.upstream / "outside.txt").rename(self.upstream / "watched" / "outside.txt")
        self.commit()
        changes = self.collect().results[0].changes
        self.assertEqual({("watched/helper.txt", "helper.txt"), ("outside.txt", "watched/outside.txt")},
                         {(c.old_path, c.new_path) for c in changes})
        self.assertEqual({"R"}, {c.kind for c in changes})

    def test_absent_path_is_unknown_and_keeps_deletion_evidence(self):
        self.source["paths"] = ["watched/helper.txt"]
        self.write_registry()
        (self.upstream / "watched" / "helper.txt").unlink()
        self.commit()
        report = self.collect()
        self.assertTrue(report.failed)
        result = report.results[0]
        self.assertEqual("missing-path", result.error)
        self.assertEqual(("watched/helper.txt",), result.missing_paths)
        self.assertEqual("D", result.changes[0].kind)
        self.assertIn("-helper", result.upstream_patch)

    def test_absent_at_both_revisions_is_unknown(self):
        self.source["paths"] = ["absent"]
        self.write_registry()
        self.assertEqual("missing-path", self.collect().results[0].error)

    def test_whole_repository_path(self):
        self.source["paths"] = ["."]
        self.write_registry()
        self.write("outside.txt", "changed\n")
        self.commit()
        self.assertEqual("pending", self.collect().results[0].status)

    def test_fetch_is_shared_by_repository_and_ref(self):
        self.index["skills"]["other"] = copy.deepcopy(self.index["skills"]["sample"])
        self.save_registry()
        self.collect()
        self.assertEqual([("https://example.invalid/upstream", "main")], self.transport.fetches)

    def test_missing_ref_is_unknown(self):
        self.source["ref"] = "missing"
        self.write_registry()
        report = self.collect()
        self.assertTrue(report.failed)
        self.assertEqual("command-failed", report.results[0].error)

    def test_missing_reviewed_commit(self):
        self.source["last_reviewed_revision"] = "a" * 40
        self.write_registry()
        self.assertEqual("missing-commit", self.collect().results[0].error)

    def test_rewritten_history(self):
        git(self.upstream, "checkout", "--orphan", "replacement")
        self.write("watched/SKILL.md", "rewritten\n")
        self.commit()
        git(self.upstream, "branch", "-f", "main", "replacement")
        git(self.upstream, "tag", "old-history", self.before)
        original = self.transport.fetch

        def retaining_old_commit(transport, repository, ref):
            head = original(transport, repository, ref)
            transport.command("-c", "protocol.file.allow=always", "fetch", str(self.upstream), "old-history")
            return head

        with patch.object(self.transport, "fetch", retaining_old_commit):
            self.assertEqual("history-rewritten", self.collect().results[0].error)

    def test_fetch_failure_does_not_claim_clean(self):
        with patch.object(self.transport, "fetch", side_effect=monitor.MonitorError("timeout", "offline")):
            report = self.collect()
        self.assertEqual("unknown", report.results[0].status)
        self.assertTrue(report.failed)

    def test_patch_limit_is_unknown(self):
        self.write("watched/SKILL.md", "changed\n")
        self.commit()
        original = self.transport.command

        def limited(transport, *args, **kwargs):
            if "--binary" in args:
                raise monitor.MonitorError("output-limit", "Too much patch")
            return original(transport, *args, **kwargs)

        with patch.object(self.transport, "command", limited):
            result = self.collect().results[0]
        self.assertEqual("unknown", result.status)
        self.assertEqual("output-limit", result.error)

    def test_missing_local_entrypoint_is_unknown(self):
        self.write("watched/SKILL.md", "changed\n")
        self.commit()
        (self.harness / "skills" / "sample" / "SKILL.md").unlink()
        self.assertEqual("comparison-unavailable", self.collect().results[0].error)

    def test_ambiguous_entrypoint_reports_mapping_limit(self):
        self.write("watched/another/SKILL.md", "another\n")
        incorporated = self.commit()
        self.source["last_incorporated_revision"] = incorporated
        self.write_registry()
        self.write("watched/SKILL.md", "changed\n")
        self.commit()
        result = self.collect().results[0]
        self.assertEqual("pending", result.status)
        self.assertIn("explicit mapping", result.comparison_note)

    def test_registry_validation_runs_before_fetch(self):
        self.source["paths"] = ["../unsafe"]
        self.write_registry()
        report = self.collect()
        self.assertTrue(report.errors)
        self.assertEqual([], self.transport.fetches)


class FakeIssues:
    def viewer_login(self):
        return monitor.ACTIONS_LOGIN

    def __init__(self):
        self.records = []
        self.notes = []
        self.calls = []
        self.fail_comment = False
        self.fail_after = ""

    def issues(self):
        return copy.deepcopy(self.records)

    def comments(self, number):
        return copy.deepcopy([note for note in self.notes if note["number"] == number])

    def create(self, body):
        self.calls.append("create")
        number = max((record["number"] for record in self.records), default=0) + 1
        self.records.append({"number": number, "body": body, "state": "open", "user": {"login": self.viewer_login()}})
        self.after("create")
        return self.records[-1]

    def lock(self, number):
        self.calls.append("lock")
        next(record for record in self.records if record["number"] == number)["locked"] = True
        self.after("lock")

    def edit(self, number, **fields):
        self.calls.append(tuple(fields))
        record = next(record for record in self.records if record["number"] == number)
        record.update(fields)
        self.after("body" if "body" in fields else "state")
        return record

    def comment(self, number, body):
        if self.fail_comment:
            self.fail_comment = False
            raise monitor.MonitorError("command-failed", "Comment API failed")
        self.calls.append("comment")
        self.notes.append({"number": number, "body": body, "user": {"login": self.viewer_login()}})
        self.after("comment")
        return self.notes[-1]

    def after(self, operation):
        if operation == self.fail_after:
            self.fail_after = ""
            raise monitor.MonitorError("command-failed", "Response lost after remote mutation")


class PublisherTests(unittest.TestCase):
    def setUp(self):
        self.client = FakeIssues()
        self.source = monitor.Source("sample", "source", "https://github.com/example/upstream", "main",
                                     ("watched/",), "a" * 40, "a" * 40, "Keep customizations.")
        self.change = monitor.Change("M", "watched/SKILL.md", "watched/SKILL.md", "1" * 40, "2" * 40, "100644", "100644")
        self.pending = self.report()

    def report(self, new_object="2" * 40):
        change = monitor.Change("M", "watched/SKILL.md", "watched/SKILL.md", "1" * 40, new_object, "100644", "100644")
        return monitor.Report((monitor.Result(self.source, "pending", "b" * 40, (change,)),))

    def publish(self, report=None):
        return monitor.reconcile_issue(report or self.pending, "example/harness", issues=self.client)

    def snapshot(self, index=0):
        return json.loads(monitor.SNAPSHOT.search(self.client.records[index]["body"])[1])

    def clean_report(self):
        return monitor.Report((monitor.Result(self.source, "unchanged", "b" * 40),))

    def test_foreign_and_quoted_monitor_records_do_not_control_publication(self):
        self.publish()
        owned = self.client.records[0].copy()
        self.client.records.extend([
            dict(owned, number=2, user={"login": "unrelated"}),
            dict(owned, number=3, body="Copied tracker for discussion\n" + owned["body"]),
        ])
        self.assertEqual("quiet", self.publish())
        self.publish(self.report("3" * 40))
        notification = self.client.notes.pop()
        self.client.notes.extend([dict(notification, user={"login": "unrelated"}),
                                  dict(notification, body="Copied notification\n" + notification["body"])])
        self.publish(self.report("3" * 40))
        self.assertEqual(notification, self.client.notes[-1])
        self.assertEqual(3, len(self.client.notes))

    def test_configured_monitor_publisher_must_match_authenticated_account(self):
        self.client.viewer_login = lambda: "operator"
        with self.assertRaisesRegex(monitor.MonitorError, "authenticated monitor publisher"):
            self.publish()
        self.assertEqual([], self.client.calls)
        for expected in ("created", "quiet"):
            self.assertEqual(expected, monitor.reconcile_issue(
                self.pending, "example/harness", issues=self.client, monitor_login="Operator"))

    def test_initial_creation_notifies_without_extra_comment(self):
        self.assertEqual("created", self.publish())
        self.assertEqual("quiet", self.publish())
        self.assertEqual(["create"], self.client.calls)
        self.assertEqual([], self.client.notes)
        self.assertEqual(1, self.snapshot()["generation"])

    def test_generation_supports_a_b_a(self):
        self.publish()
        self.publish(self.report("3" * 40))
        self.publish()
        self.assertEqual(3, self.snapshot()["generation"])
        self.assertEqual(2, len(self.client.notes))
        self.assertIn("upstream-notification:2:", self.client.notes[0]["body"])
        self.assertIn("upstream-notification:3:", self.client.notes[1]["body"])
        self.publish()
        self.assertEqual(2, len(self.client.notes))

    def test_comment_failure_retries_after_body_edit(self):
        self.publish()
        self.client.fail_comment = True
        with self.assertRaises(monitor.MonitorError):
            self.publish(self.report("3" * 40))
        self.assertEqual(2, self.snapshot()["generation"])
        self.publish(self.report("3" * 40))
        self.publish(self.report("3" * 40))
        self.assertEqual(1, len(self.client.notes))

    def test_lost_responses_after_each_remote_mutation_converge(self):
        for operation in ("create", "body", "comment", "close", "reopen"):
            with self.subTest(operation=operation):
                self.setUp()
                target = self.pending
                expected_generation = 1
                expected_notes = 0
                expected_state = "open"
                if operation != "create":
                    self.publish()
                if operation in ("body", "comment"):
                    target = self.report("3" * 40)
                    expected_generation = 2
                    expected_notes = 1
                if operation == "close":
                    target = monitor.Report((monitor.Result(self.source, "unchanged", "b" * 40),))
                    expected_generation = 2
                    expected_state = "closed"
                if operation == "reopen":
                    self.client.records[0]["state"] = "closed"
                self.client.fail_after = "state" if operation in ("close", "reopen") else operation
                with self.assertRaisesRegex(monitor.MonitorError, "Response lost"):
                    self.publish(target)
                self.publish(target)
                self.publish(target)
                self.assertEqual(1, len(self.client.records))
                self.assertEqual(expected_generation, self.snapshot()["generation"])
                self.assertEqual(expected_notes, len(self.client.notes))
                self.assertEqual(expected_state, self.client.records[0]["state"])
                self.assertEqual(1, self.client.calls.count("create"))

    def test_adoption_locks_before_publishing_and_recovers_after_lost_response(self):
        def reconcile():
            return monitor.reconcile_batch(self.pending, "example/harness", issues=self.client, adoption=True)

        self.client.fail_after = "lock"
        with self.assertRaisesRegex(monitor.MonitorError, "Response lost"):
            reconcile()
        issue, = self.client.records
        self.assertEqual(issue["body"], monitor.STAGING)
        self.assertTrue(issue["locked"])
        reconcile()
        self.assertEqual(self.client.calls, ["create", "lock", ("body",)])
        self.assertEqual(self.snapshot()["generation"], 1)
        self.assertEqual(reconcile(), ("quiet", 1))
        issue.update(state="closed", locked=False)
        self.assertEqual(reconcile(), ("reopened", 1))
        self.assertEqual(self.client.calls[-2:], ["lock", ("state",)])
        self.assertTrue(issue["locked"])

    def test_manual_closed_pending_issue_reopens_without_repeat_comment(self):
        self.publish()
        self.client.records[0]["state"] = "closed"
        self.assertEqual("reopened", self.publish())
        self.assertEqual("open", self.client.records[0]["state"])
        self.assertEqual([], self.client.notes)

    def test_clean_closes_and_recurrence_creates_a_new_issue(self):
        self.publish()
        self.publish(self.report("3" * 40))
        self.publish(self.clean_report())
        self.assertEqual("closed", self.client.records[0]["state"])
        historical = copy.deepcopy(self.client.records[0])
        notes = copy.deepcopy(self.client.notes)
        calls = list(self.client.calls)
        self.publish(self.clean_report())
        self.assertEqual(calls, self.client.calls)
        self.assertEqual("created", self.publish())
        self.assertEqual("quiet", self.publish())
        self.assertEqual(historical, self.client.records[0])
        self.assertEqual(notes, self.client.notes)
        self.assertEqual([(1, "closed"), (2, "open")],
                         [(record["number"], record["state"]) for record in self.client.records])
        self.assertEqual(1, self.snapshot(1)["generation"])

    def test_lost_create_and_close_responses_with_history_converge(self):
        for operation in ("create", "close"):
            with self.subTest(operation=operation):
                self.setUp()
                self.publish()
                self.publish(self.clean_report())
                historical = copy.deepcopy(self.client.records[0])
                target = self.pending
                if operation == "close":
                    self.publish()
                    target = self.clean_report()
                self.client.fail_after = "state" if operation == "close" else "create"
                with self.assertRaisesRegex(monitor.MonitorError, "Response lost"):
                    self.publish(target)
                self.publish(target)
                self.assertEqual("quiet", self.publish(target))
                self.assertEqual(historical, self.client.records[0])
                self.assertEqual(2, len(self.client.records))
                self.assertEqual(2, self.client.calls.count("create"))
                self.assertEqual("closed" if operation == "close" else "open", self.client.records[1]["state"])
                self.assertEqual(2 if operation == "close" else 1, self.snapshot(1)["generation"])

    def test_clean_open_issue_is_closed_after_a_failed_close_request(self):
        self.publish()
        self.publish(self.clean_report())
        historical = copy.deepcopy(self.client.records[0])
        self.publish()
        edit = self.client.edit

        def fail_close(number, **fields):
            if fields.get("state") == "closed":
                raise monitor.MonitorError("command-failed", "Close request failed")
            return edit(number, **fields)

        with patch.object(self.client, "edit", side_effect=fail_close):
            with self.assertRaisesRegex(monitor.MonitorError, "Close request failed"):
                self.publish(self.clean_report())
        self.assertEqual("open", self.client.records[1]["state"])
        self.assertEqual("unchanged", self.snapshot(1)["sources"][0]["status"])
        self.assertEqual("closed", self.publish(self.clean_report()))
        self.assertEqual("quiet", self.publish(self.clean_report()))
        self.assertEqual(historical, self.client.records[0])
        self.assertEqual(2, len(self.client.records))

    def test_closed_unknown_and_error_issues_are_unfinished(self):
        reports = [monitor.Report((monitor.Result(self.source, "unknown", error="timeout"),)),
                   monitor.Report((), ("Registry unavailable",))]
        for report in reports:
            with self.subTest(report=report):
                self.setUp()
                self.publish(report)
                self.client.records[0]["state"] = "closed"
                self.assertEqual("reopened", self.publish(report))
                self.assertEqual(1, len(self.client.records))
                self.assertEqual("open", self.client.records[0]["state"])

    def test_outage_preserves_pending_and_repeat_is_quiet(self):
        self.publish()
        offline = monitor.Report((monitor.Result(self.source, "unknown", error="timeout", detail="raw error A"),))
        self.publish(offline)
        self.assertEqual([monitor.asdict(self.change)], self.snapshot()["sources"][0]["changes"])
        self.assertIn("Previous pending changes remain unresolved", self.client.records[0]["body"])
        calls = list(self.client.calls)
        noisy = monitor.Report((monitor.Result(self.source, "unknown", error="timeout", detail="raw error B"),))
        self.publish(noisy)
        self.assertEqual(calls, self.client.calls)
        self.assertEqual("open", self.client.records[0]["state"])

    def test_legacy_watch_paths_preserve_the_queue_across_an_outage(self):
        self.publish()
        legacy = self.snapshot()
        legacy["sources"][0]["paths"] = ["./watched//"]
        self.client.records[0]["body"] = monitor.issue_body(legacy, monitor.fingerprint(legacy), 1)
        self.assertEqual("quiet", self.publish())
        self.assertEqual(1, self.snapshot()["generation"])

        offline = monitor.Report((monitor.Result(self.source, "unknown", error="timeout"),))
        self.publish(offline)
        self.assertEqual(2, self.snapshot()["generation"])
        self.assertEqual([monitor.asdict(self.change)], self.snapshot()["sources"][0]["changes"])
        self.assertEqual("quiet", self.publish(offline))

    def test_new_watermark_drops_old_proposals_during_outage(self):
        self.publish()
        source = monitor.Source("sample", "source", self.source.repository, "main", ("watched/",), "c" * 40, "a" * 40, "Notes.")
        self.publish(monitor.Report((monitor.Result(source, "unknown", error="timeout"),)))
        self.assertEqual([], self.snapshot()["sources"][0]["changes"])

    def test_ref_change_drops_old_proposals_during_outage(self):
        self.publish()
        source = monitor.Source("sample", "source", self.source.repository, "other", ("watched/",),
                                self.source.reviewed, self.source.incorporated, "Notes.")
        self.publish(monitor.Report((monitor.Result(source, "unknown", error="timeout"),)))
        self.assertEqual([], self.snapshot()["sources"][0]["changes"])

    def test_invalid_registry_preserves_previous_proposals(self):
        self.publish()
        self.publish(monitor.Report((), ("Registry unavailable",)))
        source = self.snapshot()["sources"][0]
        self.assertEqual([monitor.asdict(self.change)], source["changes"])
        self.assertEqual("registry-invalid", source["error"])
        self.assertEqual("open", self.client.records[0]["state"])

    def test_registry_removal_drops_old_proposals(self):
        self.publish()
        self.publish(monitor.Report(()))
        self.assertEqual([], self.snapshot()["sources"])
        self.assertEqual("closed", self.client.records[0]["state"])

    def test_unknown_without_pending_never_closes(self):
        self.publish(monitor.Report((monitor.Result(self.source, "unknown", error="timeout"),)))
        self.assertEqual("open", self.client.records[0]["state"])

    def test_duplicate_marked_issues_fail(self):
        self.publish()
        self.client.records.append(dict(self.client.records[0], number=2))
        with self.assertRaises(monitor.MonitorError) as raised:
            self.publish()
        self.assertEqual("duplicate-issues", raised.exception.code)

    def test_duplicate_unfinished_issues_fail_even_when_one_is_closed(self):
        self.publish()
        self.client.records.append(dict(self.client.records[0], number=2, state="closed"))
        before = copy.deepcopy(self.client.records)
        with self.assertRaises(monitor.MonitorError) as raised:
            self.publish()
        self.assertEqual("duplicate-issues", raised.exception.code)
        self.assertEqual(before, self.client.records)

    def test_multiple_completed_issues_do_not_block_publication(self):
        self.publish()
        self.publish(self.clean_report())
        self.client.records.append(dict(self.client.records[0], number=2))
        history = copy.deepcopy(self.client.records)
        self.assertEqual("created", self.publish())
        self.assertEqual(history, self.client.records[:2])
        self.assertEqual((3, "open", 1),
                         (self.client.records[2]["number"], self.client.records[2]["state"],
                          self.snapshot(2)["generation"]))

    def test_invalid_closed_history_fails_before_publication(self):
        self.publish()
        clean = monitor.compact(self.clean_report(), {})
        calls = list(self.client.calls)
        for body in (monitor.MARKER, monitor.issue_body(clean, "0" * 64, 1)):
            with self.subTest(body=body):
                self.client.records = [self.client.records[0], {"number": 2, "state": "closed", "body": body, "user": {"login": monitor.ACTIONS_LOGIN}}]
                with self.assertRaises(monitor.MonitorError) as raised:
                    self.publish()
                self.assertEqual("invalid-snapshot", raised.exception.code)
                self.assertEqual(calls, self.client.calls)

    def test_invalid_snapshot_fails(self):
        self.client.records = [{"number": 1, "state": "open", "body": monitor.MARKER, "user": {"login": monitor.ACTIONS_LOGIN}}]
        with self.assertRaisesRegex(monitor.MonitorError, "invalid snapshot"):
            self.publish()

    def test_malformed_nested_snapshot_fails_without_key_error(self):
        self.publish()
        snapshot = self.snapshot()
        snapshot["sources"] = [{}]
        self.client.records[0]["body"] = monitor.MARKER + "\n<!-- upstream-snapshot:" + json.dumps(snapshot) + " -->"
        with self.assertRaisesRegex(monitor.MonitorError, "invalid snapshot"):
            self.publish()

    def test_issue_size_limit_is_explicit(self):
        self.publish()
        with patch.object(monitor, "ISSUE_LIMIT", 10):
            with self.assertRaisesRegex(monitor.MonitorError, "body limit"):
                self.publish(self.report("3" * 40))
        self.assertEqual(1, self.snapshot()["generation"])

    def test_large_snapshot_retries_preserve_the_published_generation_and_pending_files(self):
        self.publish()
        first = self.snapshot()
        changes = tuple(monitor.Change("M", f"watched/file-{i}", f"watched/file-{i}", "1" * 40, "2" * 40,
                                       "100644", "100644") for i in range(400))
        report = monitor.Report((monitor.Result(self.source, "pending", "b" * 40, changes),))
        self.client.fail_after = "comment"
        with self.assertRaisesRegex(monitor.MonitorError, "Response lost"):
            self.publish(report)
        self.assertEqual(first, self.snapshot())
        self.assertEqual("updated", self.publish(report))
        number_of_notes = len(self.client.notes)
        self.assertEqual(len({n["body"] for n in self.client.notes}), number_of_notes)
        self.assertEqual("quiet", self.publish(report))
        self.assertEqual(number_of_notes, len(self.client.notes))

        unavailable = monitor.Report((monitor.Result(self.source, "unknown", error="fetch-failed"),))
        self.publish(unavailable)
        _, snapshot = monitor.select_issue(self.client, {self.client.viewer_login()})
        item = snapshot["sources"][0]
        self.assertEqual(("unknown", "b" * 40), (item["status"], item["observed_revision"]))
        self.assertEqual([monitor.asdict(change) for change in changes], item["changes"])
        self.publish(self.clean_report())
        self.assertEqual("closed", self.client.records[0]["state"])
        self.assertEqual("quiet", self.publish(self.clean_report()))

    def test_unrelated_head_is_quiet(self):
        self.publish()
        result = self.pending.results[0]
        moved = monitor.Report((monitor.Result(result.source, "pending", "c" * 40, result.changes),))
        self.assertEqual("quiet", self.publish(moved))
        self.assertEqual(["create"], self.client.calls)

    def test_api_errors_propagate(self):
        with patch.object(self.client, "issues", side_effect=monitor.MonitorError("command-failed", "API unavailable")):
            with self.assertRaisesRegex(monitor.MonitorError, "API unavailable"):
                self.publish()

    def test_pagination_includes_closed_issues_and_comments(self):
        api = monitor.GitHub("example/harness")
        with patch.object(api, "request", side_effect=[[{"number": n} for n in range(100)], [{"number": 101}]]) as request:
            self.assertEqual(101, len(api.issues()))
            self.assertIn("state=all", request.call_args_list[0].args[1])
            self.assertIn("page=2", request.call_args_list[1].args[1])
        with patch.object(api, "request", return_value={"unexpected": True}):
            with self.assertRaises(monitor.MonitorError):
                api.comments(1)

    def test_large_comment_history_fits_the_bounded_gh_transport(self):
        with tempfile.TemporaryDirectory() as temp:
            gh = Path(temp) / "gh.py"
            gh.write_text("""
import json, sys
from urllib.parse import parse_qs, urlsplit
query = parse_qs(urlsplit(sys.argv[-1]).query)
size, page = int(query["per_page"][0]), int(query["page"][0])
first = (page - 1) * size
records = [{"id": i, "body": "x" * (60000 if i >= 100 else 10)}
           for i in range(first, min(first + size, 220))]
print(json.dumps(records))
""")
            with fixture_commands(gh_script=gh):
                notes = monitor.GitHub("example/harness").comments(1)
            self.assertEqual(list(range(220)), [row["id"] for row in notes])


class CliTests(RepositoryFixture):
    def cli(self, *args, env=None, script=None):
        launcher = SCRIPTS / "tests/fixtures/upstream_cli_launcher.py"
        return subprocess.run([sys.executable, str(launcher), str(script or SCRIPTS / "monitor_upstream.py"), *args],
                              cwd=self.root, env=env, text=True, capture_output=True)

    def test_required_output_and_help_are_clear(self):
        result = self.cli("--help")
        self.assertEqual(0, result.returncode)
        self.assertIn("--issue-repo", result.stdout)
        result = self.cli()
        self.assertEqual(2, result.returncode)
        self.assertNotIn("Traceback", result.stderr)

    def test_invalid_registry_still_produces_reports(self):
        (self.harness / "registry" / "skills.json").write_text("invalid")
        output = self.root / "reports"
        result = self.cli("--root", str(self.harness), "--output-dir", str(output))
        self.assertEqual(1, result.returncode)
        self.assertTrue(json.loads((output / "report.json").read_text())["errors"])
        self.assertTrue((output / "report.md").exists())
        self.assertNotIn("Traceback", result.stderr)

    def test_subprocess_reads_git_and_writes_read_only_report_from_other_cwd(self):
        self.write("watched/SKILL.md", "changed\n")
        self.commit()
        scripts = self.harness / "scripts"
        scripts.mkdir()
        shutil.copy(SCRIPTS / "monitor_upstream.py", scripts)
        shutil.copy(SCRIPTS / "check.py", scripts)
        tools = self.root / "bin"
        tools.mkdir()
        real_git = shutil.which("git")
        wrapper = tools / "git.py"
        wrapper.write_text("import subprocess, sys\na=sys.argv[1:]\n"
                           f"a=[{str(self.upstream)!r} if x=='https://example.invalid/upstream' else x for x in a]\n"
                           "if 'fetch' in a:\n i=a.index('fetch'); a[i:i]=['-c','protocol.file.allow=always']\n"
                           f"sys.exit(subprocess.call([{real_git!r}]+a))\n")
        env = dict(os.environ, UPSTREAM_TEST_GIT_SCRIPT=str(wrapper))
        before = (self.harness / "registry" / "skills.json").read_bytes()
        output = self.root / "reports"
        result = self.cli("--output-dir", str(output), env=env, script=scripts / "monitor_upstream.py")
        diagnostic = (output / "report.json").read_text() if (output / "report.json").exists() else result.stderr
        self.assertEqual(0, result.returncode, diagnostic)
        data = json.loads((output / "report.json").read_text())
        self.assertEqual("pending", data["results"][0]["status"])
        self.assertIn("+changed", (output / "report.md").read_text())
        self.assertEqual(before, (self.harness / "registry" / "skills.json").read_bytes())
        self.assertNotIn("Issue reconciliation", result.stdout)

    def test_protected_output_path_is_rejected(self):
        result = self.cli("--root", str(self.harness), "--output-dir", str(self.harness / "registry"))
        self.assertEqual(1, result.returncode)
        self.assertIn("Reports must be outside", result.stderr)
        self.assertFalse((self.harness / "registry" / "report.json").exists())
        self.assertNotIn("Traceback", result.stderr)

    def test_issue_writes_are_reserved_for_the_target_monitor_workflow_on_main(self):
        tools = self.root / "bin"
        tools.mkdir()
        gh = tools / "gh.py"
        called = self.root / "gh-called"
        gh.write_text(f"from pathlib import Path\nPath({str(called)!r}).touch()\nraise SystemExit(1)\n")
        (self.harness / "registry" / "skills.json").write_text("invalid")
        for ref in ("", "example/harness/.github/workflows/check.yml@refs/heads/main",
                    "example/harness/.github/workflows/monitor-upstream.yml@refs/heads/topic",
                    "other/harness/.github/workflows/monitor-upstream.yml@refs/heads/main"):
            with self.subTest(workflow_ref=ref):
                env = dict(os.environ, UPSTREAM_TEST_GH_SCRIPT=str(gh), GITHUB_WORKFLOW_REF=ref)
                result = self.cli("--root", str(self.harness), "--output-dir", str(self.root / "report"),
                                  "--issue-repo", "example/harness", env=env)
                self.assertEqual(1, result.returncode)
                self.assertFalse(called.exists(), result.stderr)
                self.assertIn("gh workflow run monitor-upstream.yml --repo example/harness --ref main", result.stderr)

    def test_fake_gh_publishes_errors_with_full_newlines_and_keeps_failure(self):
        (self.harness / "registry" / "skills.json").write_text("invalid")
        tools = self.root / "bin"
        tools.mkdir()
        capture = self.root / "api-payload.json"
        wrapper = tools / "gh.py"
        wrapper.write_text("import json,sys\nfrom pathlib import Path\n"
                           "a=sys.argv[1:]\n"
                           "if 'graphql' in a: print(json.dumps({'data':{'viewer':{'login':'example'}}}))\n"
                           "elif a[a.index('--method')+1]=='GET': print('[]')\n"
                           "else:\n payload=json.loads(Path(a[a.index('--input')+1]).read_text())\n"
                           f" Path({str(capture)!r}).write_text(json.dumps(payload))\n"
                           " print(json.dumps(dict(payload,number=1,state='open')))\n")
        env = dict(os.environ, UPSTREAM_TEST_GH_SCRIPT=str(wrapper),
                   GITHUB_WORKFLOW_REF="example/harness/.github/workflows/monitor-upstream.yml@refs/heads/main")
        result = self.cli("--root", str(self.harness), "--output-dir", str(self.root / "report"),
                          "--issue-repo", "example/harness", env=env)
        self.assertEqual(1, result.returncode)
        self.assertIn("Issue reconciliation created", result.stdout)
        body = json.loads(capture.read_text())["body"]
        self.assertIn("\n# External skill updates\n", body)
        self.assertIn("Registry error", body)
        self.assertIn(monitor.MARKER, body)
        self.assertTrue((self.root / "report" / "report.json").exists())
        self.assertNotIn("Traceback", result.stderr)

    def test_fake_gh_failure_retains_report_and_fails_without_traceback(self):
        self.source["paths"] = ["../unsafe"]
        self.write_registry()
        tools = self.root / "bin"
        tools.mkdir()
        wrapper = tools / "gh.py"
        wrapper.write_text("import sys\nsys.stderr.write('API unavailable')\nraise SystemExit(1)\n")
        env = dict(os.environ, UPSTREAM_TEST_GH_SCRIPT=str(wrapper),
                   GITHUB_WORKFLOW_REF="example/harness/.github/workflows/monitor-upstream.yml@refs/heads/main")
        result = self.cli("--root", str(self.harness), "--output-dir", str(self.root / "report"),
                          "--issue-repo", "example/harness", env=env)
        self.assertEqual(1, result.returncode)
        self.assertIn("API unavailable", result.stderr)
        self.assertTrue((self.root / "report" / "report.json").exists())
        self.assertNotIn("Traceback", result.stderr)


class CommandTests(unittest.TestCase):
    def test_stderr_diagnostic_is_retained(self):
        with self.assertRaisesRegex(monitor.MonitorError, "fixture transport failure"):
            monitor.run([sys.executable, "-c", "import sys; sys.stderr.write('fixture transport failure'); sys.exit(1)"])

    def test_limits_and_timeout(self):
        with self.assertRaisesRegex(monitor.MonitorError, "evidence limit"):
            monitor.run([sys.executable, "-c", "print('x'*1000)"], limit=10)
        for consume in (None, lambda stream: stream.read()):
            with self.subTest(consume=consume), self.assertRaisesRegex(monitor.MonitorError, "time limit"):
                monitor.run([sys.executable, "-c", "import time; time.sleep(2)"], timeout=0.1, read_stdout=consume)


if __name__ == "__main__":
    unittest.main()
