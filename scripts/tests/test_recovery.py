from datetime import datetime, timedelta, timezone
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[2] / "skills/harness/scripts/orch.py"
orch = types.ModuleType("recovery_orch")
exec(compile(SCRIPT.read_text(), str(SCRIPT), "exec"), orch.__dict__)


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.store = self.root / "store"
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.forge_file = self.root / "forge.json"
        self.forge_log = self.root / "forge.log"
        self.forge = {"10": {"number": 10, "headRefOid": "a" * 40, "state": "OPEN", "isCrossRepository": False}}
        self.forge_file.write_text(json.dumps(self.forge))
        self.env = dict(os.environ)
        self.reviews = {}
        self.review_count = 0
        self.review_events = {}
        self.forge_delay = 0
        self.call("init")
        self.call("unit", "add", "u1", "--track", "build", "--brief", "briefs/original.md")
        self.call("unit", "set", "u1", "--state", "building", "--pr", "10", "--sha", "a" * 40)
        self.metadata = {"schema_version": 1, "program": "recovery-fixture",
                         "repository": {"name": "fixture/repo", "path": str(self.root)},
                         "authorization": "Implement and merge the declared issue.",
                         "units": [self.unit("u1", "owner-1", "worktree-A")]}
        self.input = self.root / "input.json"
        self.save_checkpoint()

    def unit(self, unit_id, owner_id, scope):
        return {"id": unit_id, "owner_id": owner_id, "work_scope": [scope],
                "brief": "Implement the original request and later correction.",
                "findings": ["The parser failed on empty input."], "evidence": ["reports/reproduction.md"],
                "next_actions": [{"id": "verify-current-head", "kind": "local", "status": "planned", "receipt": None}]}

    def call(self, *arguments, code=0):
        out, err = io.StringIO(), io.StringIO()
        with patch.object(orch, "gh_json", side_effect=self.fake_forge), redirect_stdout(out), redirect_stderr(err):
            result = orch.main(["--store", str(self.store), *arguments, "--json"])
        self.assertEqual(result, code, err.getvalue() + out.getvalue())
        return json.loads(out.getvalue()) if out.getvalue() else err.getvalue()

    def fake_forge(self, arguments, repo):
        if self.forge_delay:
            time.sleep(self.forge_delay)
        with self.forge_log.open("a", encoding="utf-8") as log:
            log.write(json.dumps(arguments) + "\n")
        if arguments[:2] == ["pr", "view"] and arguments[3:5] == ["--repo", "fixture/repo"]:
            rows = json.loads(self.forge_file.read_text())
            row = rows.get(arguments[2])
            if isinstance(row, list):
                rows[arguments[2]] = row[1:]
                self.forge_file.write_text(json.dumps(rows))
                row = row[0] if row else None
            if row is not None:
                return row.copy()
        if arguments[:1] == ["api"]:
            parts = arguments[1].split("/")
            if [part.casefold() for part in parts[:4]] == ["repos", "fixture", "repo", "pulls"] and len(parts) >= 5:
                if len(parts) == 7 and parts[5] == "reviews" and int(parts[6]) in self.reviews:
                    return self.reviews[int(parts[6])].copy()
                if len(parts) == 7 and parts[5] == "reviews":
                    raise orch.ForgeNotFound("fixture review not found")
                rows = json.loads(self.forge_file.read_text())
                row = rows.get(parts[4])
                if len(parts) == 5 and isinstance(row, dict):
                    return {"number": row["number"], "state": row["state"].lower(),
                            "head": {"sha": row["headRefOid"]}, "base": {"sha": "b" * 40,
                            "repo": {"full_name": "fixture/repo"}}, "user": {"id": 1}}
        raise orch.StoreError("fixture forge unavailable")

    def policy(self, pr=10):
        return ["--trusted-reviewer", "2", "--author", f"{pr}=1"]

    def trusted_pickup(self, host=None, pr=10):
        return self.call("pickup", "--host-state", host or self.host_state(), *self.policy(pr))

    def review(self, verdict, head=None, pr=10, supersedes=None, repository="fixture/repo"):
        head = head or "a" * 40
        self.review_count += 1
        review_id = self.review_count
        evidence = f"review-{review_id}.md"
        data = f"Evidence {review_id}: {verdict}".encode()
        (self.store / evidence).write_bytes(data)
        prior = self.review_events.get((pr, head), []) if supersedes is None else supersedes
        claim = {"schema_version": 1, "repository": repository, "pr": pr, "head": head,
                 "base": "b" * 40, "authors": [1], "verdict": verdict,
                 "evidence_sha256": hashlib.sha256(data).hexdigest(), "supersedes": prior[:]}
        state = {"unit-test-verified": "APPROVED", "live-ui-verified": "APPROVED",
                 "verifier-failed": "CHANGES_REQUESTED", "verifier-blocked": "COMMENTED",
                 "type-check-only": "COMMENTED"}[verdict]
        submitted = datetime(2020, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=review_id)
        self.reviews[review_id] = {"id": review_id, "user": {"id": 2, "login": "reviewer"},
                                   "submitted_at": submitted.isoformat(), "commit_id": head, "state": state,
                                   "body": "<!-- harness-verdict-v1 -->\n" + json.dumps(claim)}
        result = self.call("ledger", "record", str(pr), head, verdict, "--evidence", evidence,
                           "--repository", repository, "--base", "b" * 40, "--repo", str(self.root),
                           "--review-id", str(review_id), *self.policy(pr))
        self.assertEqual(result["authority"], "authenticated-review", result)
        self.review_events[(pr, head)] = [result["event_id"]]
        return result

    def save_checkpoint(self, code=0):
        self.input.write_text(json.dumps(self.metadata))
        return self.call("checkpoint", "--input", str(self.input), code=code)

    def host_state(self, state="failed", stopped=True, age=0, owners=None):
        path = self.root / "host.json"
        observed = datetime.now(timezone.utc) - timedelta(seconds=age)
        value = {"schema_version": 1, "observed_at": observed.isoformat(), "owners": owners or [
            {"id": "owner-1", "state": state, "writer_stopped": stopped}]}
        path.write_text(json.dumps(value))
        return str(path)

    def inventory(self):
        return {str(path.relative_to(self.store)): (path.read_bytes() if path.is_file() else None,
                                                   path.stat().st_mtime_ns, path.stat().st_mode)
                for path in self.store.rglob("*")}

    def test_checkpoint_carries_authorization_scope_and_consolidated_brief(self):
        checkpoint = json.loads((self.store / "checkpoint.json").read_text())
        self.assertEqual(checkpoint["authorization"], "Implement and merge the declared issue.")
        self.assertEqual(checkpoint["units"][0]["work_scope"], ["worktree-A"])
        result = self.call("pickup", "--host-state", self.host_state())
        unit = result["units"][0]
        self.assertTrue(unit["same_scope_replacement_allowed"])
        self.assertIn("create fresh owner", unit["next_safe_action"])
        packet = unit["replacement_packet"]
        self.assertEqual(packet["brief"], self.metadata["units"][0]["brief"])
        self.assertEqual(packet["findings"], ["The parser failed on empty input."])
        self.assertEqual(packet["evidence"], ["reports/reproduction.md"])
        self.assertEqual(packet["program"], "recovery-fixture")

    def test_crash_inside_completion_drain_before_reply_preserves_missing_inbox(self):
        pushed = self.call("inbox", "push", "owner-1", "u1", "completed", "--report", "reports/final.md")
        snippet = """import os, pathlib, runpy, sys
module = runpy.run_path(sys.argv[1])
replace = os.replace
def crash_after_move(source, target):
    replace(source, target)
    if pathlib.Path(source).name == 'inbox':
        os._exit(73)
os.replace = crash_after_move
module['main'](['--store', sys.argv[2], 'inbox', 'drain', '--json'])
"""
        result = subprocess.run([sys.executable, "-c", snippet, str(SCRIPT), str(self.store)],
                                env=self.env, text=True, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 73)
        self.assertEqual(result.stdout, "")
        self.assertFalse((self.store / "inbox").exists())
        before = self.inventory()
        state = self.host_state()
        pickup = self.call("pickup", "--host-state", state)
        unit = pickup["units"][0]
        self.assertFalse(unit["same_scope_replacement_allowed"])
        self.assertIn("reconcile retained completion", unit["next_safe_action"])
        pointer = unit["replacement_packet"]["retained_completions"][0]
        self.assertEqual(pointer["filename"], pushed["filename"])
        self.assertEqual(pointer["report"], "reports/final.md")
        self.assertEqual(len(pointer["batch"]), 32)
        self.assertIn("inbox", pickup["changes_since_checkpoint"])
        self.assertEqual(self.call("pickup", "--host-state", state), pickup)
        self.assertEqual(self.inventory(), before)

    def test_open_gate_without_scope_holds_replacement_until_resolved(self):
        self.call("gate", "park", "resume", "--question", "Resume work?", "--options", "yes,no", "--default", "no")
        state = self.host_state()
        held = self.call("pickup", "--host-state", state)["units"][0]
        self.assertFalse(held["same_scope_replacement_allowed"])
        self.assertIn("resume", held["next_safe_action"])
        self.call("gate", "resolve", "resume", "--answer", "Resume within the saved scope.")
        recovered = self.call("pickup", "--host-state", state)["units"][0]
        self.assertTrue(recovered["same_scope_replacement_allowed"])
        self.assertIn("only if the recorded operator answers permit", recovered["next_safe_action"])
        self.assertEqual(recovered["replacement_packet"]["operator_gates"][0]["Answer"], "Resume within the saved scope.")

    def test_scoped_gate_holds_only_its_unit(self):
        self.call("unit", "add", "u2", "--track", "build")
        self.call("unit", "set", "u2", "--state", "building")
        self.metadata["units"].append(self.unit("u2", "owner-2", "worktree-B"))
        self.save_checkpoint()
        args = ("gate", "park", "resume", "--question", "Resume work?", "--options", "yes,no", "--default", "no")
        self.call(*args, "--unit", "missing-unit", code=2)
        self.call(*args, "--unit", "u1")
        owners = [{"id": owner, "state": "stopped", "writer_stopped": True} for owner in ("owner-1", "owner-2")]
        result = self.call("pickup", "--host-state", self.host_state(owners=owners))
        held, independent = result["units"]
        self.assertFalse(held["same_scope_replacement_allowed"])
        self.assertIn("resume", held["next_safe_action"])
        self.assertTrue(independent["same_scope_replacement_allowed"])

    def test_updates_after_checkpoint_survive_pickup_and_batch_replay(self):
        self.call("inbox", "push", "owner-1", "u1", "completed", "--report", "reports/final.md")
        batch = self.call("inbox", "drain")
        self.call("unit", "set", "u1", "--state", "done")
        self.review("unit-test-verified")
        self.assertEqual(self.call("inbox", "drain"), batch)
        result = self.trusted_pickup()
        self.assertEqual(result["units"][0]["verification"], "unit-test-verified")
        self.assertEqual(result["units"][0]["replacement_packet"]["current_unit"]["state"], "done")
        self.assertEqual(result["current_snapshot"]["inbox"]["inbox-claimed"]["batches"], [batch["batch"]])
        self.assertIn("units", result["changes_since_checkpoint"])
        self.assertIn("ledger", result["changes_since_checkpoint"])

    def test_stale_pending_init_and_unknown_host_never_certify_stopped_writer(self):
        for state, stopped, age in (("pending-init", True, 0), ("failed", False, 0),
                                    ("failed", True, 301), ("failed", True, -60), ("running", True, 0)):
            with self.subTest(state=state, stopped=stopped, age=age):
                unit = self.call("pickup", "--host-state", self.host_state(state, stopped, age))["units"][0]
                self.assertFalse(unit["same_scope_replacement_allowed"])
                self.assertIn("do not duplicate dispatch" if state == "running" else "hold or isolate", unit["next_safe_action"])
        before = self.inventory()
        result = self.call("pickup")
        self.assertEqual(result["units"][0]["owner_classification"], "unknown")
        self.assertIn("no host adapter", result["host_error"])
        self.assertEqual(self.inventory(), before)

    def test_fresh_bounded_explicit_host_adapter_and_invalid_output(self):
        adapter = self.root / "host.py"
        log = self.root / "host-request.json"
        adapter.write_text("import datetime, json, pathlib, sys\n"
                           f"pathlib.Path({str(log)!r}).write_text(sys.stdin.read())\n"
                           "print(json.dumps({'schema_version':1, 'observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),"
                           "'owners':[{'id':'owner-1','state':'stopped','writer_stopped':True}]}))\n")
        command = self.root / "host-command.json"
        command.write_text(json.dumps({"read_only": True, "argv": [sys.executable, str(adapter)]}))
        result = self.call("pickup", "--host-command", str(command))
        self.assertTrue(result["units"][0]["same_scope_replacement_allowed"])
        self.assertEqual(json.loads(log.read_text()), {"schema_version": 1, "owner_ids": ["owner-1"]})
        adapter.write_text("print('invalid-json')\n")
        result = self.call("pickup", "--host-command", str(command))
        self.assertEqual(result["units"][0]["owner_classification"], "unknown")
        adapter.write_text("print('x' * (1024 * 1024 + 1))\n")
        result = self.call("pickup", "--host-command", str(command))
        self.assertIn("exceeds 1 MiB", result["host_error"])

    def test_nonreading_host_adapter_times_out_large_request_and_cleans_up(self):
        adapter = self.root / "nonreading-host.py"
        pid_file = self.root / "host.pid"
        adapter.write_text("import os, pathlib, time\n"
                           f"pathlib.Path({str(pid_file)!r}).write_text(str(os.getpid()))\n"
                           "time.sleep(60)\n")
        command = self.root / "host-command.json"
        command.write_text(json.dumps({"read_only": True, "argv": [sys.executable, str(adapter)]}))
        snippet = """import json, runpy, sys, threading, types
module = runpy.run_path(sys.argv[1])
module['read_host_adapter'].__globals__['HOST_ADAPTER_TIMEOUT'] = 0.5
launched = []
launch = module['subprocess'].Popen
def record_process(*args, **kwargs):
    process = launch(*args, **kwargs)
    launched.append(process)
    return process
module['subprocess'].Popen = record_process
before = set(threading.enumerate())
owners, error, _ = module['host_observation'](
    types.SimpleNamespace(host_state=None, host_command=sys.argv[2]),
    {'owner-' + str(index) + '-' + 'x' * 64 for index in range(50000)}, sys.argv[3])
print(json.dumps({'owners': owners, 'error': error,
                  'reaped': launched[0].poll() is not None,
                  'stdin_closed': launched[0].stdin.closed,
                  'stdout_closed': launched[0].stdout.closed,
                  'threads_cleaned': set(threading.enumerate()) == before}))
for process in launched:
    if process.poll() is None:
        process.kill()
        process.wait()
"""
        result = subprocess.run([sys.executable, "-c", snippet, str(SCRIPT), str(command), str(self.root)],
                                text=True, capture_output=True, timeout=4)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        self.assertEqual(json.loads(result.stdout), {
            "owners": {}, "error": "host observation unavailable: host adapter exceeded 0.5 second deadline",
            "reaped": True, "stdin_closed": True, "stdout_closed": True, "threads_cleaned": True})

    def test_changed_or_unknown_published_head_cannot_reuse_saved_verdict(self):
        self.review("unit-test-verified")
        self.save_checkpoint()
        self.forge["10"]["headRefOid"] = "b" * 40
        self.forge_file.write_text(json.dumps(self.forge))
        unit = self.trusted_pickup()["units"][0]
        self.assertTrue(unit["head_changed"])
        self.assertEqual(unit["verification"], "NOT-VERIFIED")
        self.assertEqual(unit["replacement_packet"]["evidence_status"], "stale")
        self.assertIn("verify the current published head", unit["next_safe_action"])
        self.forge_file.write_text("{}")
        unit = self.trusted_pickup()["units"][0]
        self.assertEqual(unit["verification"], "NOT-VERIFIED")
        self.assertFalse(unit["same_scope_replacement_allowed"])
        self.assertEqual(unit["replacement_packet"]["evidence_status"], "unknown")
        calls = [json.loads(line) for line in self.forge_log.read_text().splitlines()]
        self.assertTrue(all(call[:3] == ["pr", "view", "10"] or
                            call[:2] == ["api", "repos/fixture/repo/pulls/10"] or
                            call[:2] == ["api", "repos/fixture/repo/pulls/10/reviews/1"] for call in calls))

    def test_completed_and_merged_units_are_preserved_without_dispatch(self):
        self.call("unit", "set", "u1", "--state", "done")
        unit = self.call("pickup", "--host-state", self.host_state())["units"][0]
        self.assertIn("verify the current published head", unit["next_safe_action"])
        self.assertTrue(unit["same_scope_replacement_allowed"])
        self.assertEqual(unit["replacement_packet"]["current_unit"]["state"], "done")
        self.call("unit", "set", "u1", "--state", "merged")
        self.save_checkpoint()
        self.forge_file.write_text("{}")
        unit = self.call("pickup")["units"][0]
        self.assertTrue(unit["merged"])
        self.assertIn("preserve merged", unit["next_safe_action"])
        self.call("unit", "set", "u1", "--state", "building", "--pr", "11", "--sha", "b" * 40)
        unit = self.call("pickup")["units"][0]
        self.assertFalse(unit["merged"])

    def test_local_merge_claim_cannot_complete_a_pr_the_forge_says_is_unmerged(self):
        self.call("unit", "set", "u1", "--state", "merged")
        self.call("ledger", "record", "10", "a" * 40, "unit-test-verified", "--evidence", "pass")
        for checkpointed in (False, True):
            if checkpointed:
                self.save_checkpoint()
            for state in ("OPEN", "CLOSED"):
                with self.subTest(checkpointed=checkpointed, state=state):
                    self.forge["10"]["state"] = state
                    self.forge_file.write_text(json.dumps(self.forge))
                    unit = self.call("pickup", "--host-state", self.host_state())["units"][0]
                    self.assertFalse(unit["merged"])
                    self.assertFalse(unit["same_scope_replacement_allowed"])
                    self.assertIn("hold; reconcile", unit["next_safe_action"])
                    self.assertIn(state, unit["next_safe_action"])
        self.forge["10"]["state"] = "MERGED"
        self.forge_file.write_text(json.dumps(self.forge))
        self.assertTrue(self.call("pickup")["units"][0]["merged"])

    def test_unconfirmed_unmerged_read_holds_a_checkpointed_merge(self):
        self.call("unit", "set", "u1", "--state", "merged")
        self.call("ledger", "record", "10", "a" * 40, "unit-test-verified", "--evidence", "pass")
        self.save_checkpoint()
        open_pr = self.forge["10"]
        for reads in ([open_pr, None], [open_pr, dict(open_pr, headRefOid="b" * 40)],
                      [dict(open_pr, state="MERGED"), open_pr]):
            with self.subTest(reads=reads):
                self.forge_file.write_text(json.dumps({"10": reads}))
                unit = self.call("pickup", "--host-state", self.host_state())["units"][0]
                self.assertFalse(unit["merged"])
                self.assertFalse(unit["same_scope_replacement_allowed"])
                self.assertIn("hold; reconcile", unit["next_safe_action"])
                self.assertEqual("NOT-VERIFIED", unit["verification"])
                observed = unit["replacement_packet"]["published_pr"]
                self.assertEqual("UNKNOWN", observed["state"])
                self.assertIsNone(observed["sha"])

    def test_done_open_pr_requires_current_head_behavioral_verification(self):
        self.call("unit", "set", "u1", "--state", "done")
        self.review("unit-test-verified")
        self.save_checkpoint()
        cases = (("verifier-failed", "fix or reconcile", True),
                 ("verifier-blocked", "verification is blocked", False),
                 ("type-check-only", "fresh behavioral evidence", True),
                 ("unit-test-verified", "preserve completed work", False),
                 ("live-ui-verified", "preserve completed work", False))
        for head in ("a" * 40, "b" * 40):
            self.forge["10"]["headRefOid"] = head
            self.forge_file.write_text(json.dumps(self.forge))
            for verdict, expected_action, replacement_allowed in cases:
                with self.subTest(head=head, verdict=verdict):
                    receipt = self.review(verdict, head)
                    before = self.inventory()
                    unit = self.trusted_pickup()["units"][0]
                    self.assertEqual(unit["verification"], verdict)
                    self.assertEqual(unit["head_changed"], head == "b" * 40)
                    self.assertIn(expected_action, unit["next_safe_action"])
                    self.assertEqual(unit["same_scope_replacement_allowed"], replacement_allowed)
                    self.assertEqual(unit["replacement_packet"]["current_unit"]["state"], "done")
                    self.assertEqual(unit["replacement_packet"]["current_head_ledger"]["event_id"], receipt["event_id"])
                    self.assertEqual(before, self.inventory())

    def test_done_changed_head_missing_verdict_and_unknown_forge_hold_completion(self):
        self.call("unit", "set", "u1", "--state", "done")
        self.review("unit-test-verified")
        self.save_checkpoint()
        self.forge["10"]["headRefOid"] = "b" * 40
        self.forge_file.write_text(json.dumps(self.forge))
        before = self.inventory()
        unit = self.trusted_pickup()["units"][0]
        self.assertEqual(unit["verification"], "NOT-VERIFIED")
        self.assertIn("fresh behavioral evidence", unit["next_safe_action"])
        self.assertTrue(unit["same_scope_replacement_allowed"])
        self.assertEqual(unit["replacement_packet"]["evidence_status"], "stale")
        self.forge_file.write_text("{}")
        unit = self.call("pickup", "--host-state", self.host_state())["units"][0]
        self.assertEqual(unit["next_safe_action"], "hold; published PR state is unknown")
        self.assertFalse(unit["same_scope_replacement_allowed"])
        self.assertEqual(unit["replacement_packet"]["current_unit"]["state"], "done")
        self.assertEqual(before, self.inventory())

    def test_completed_external_receipt_cannot_override_nonpassing_open_pr(self):
        actions = self.metadata["units"][0]["next_actions"]
        actions[0].update(status="completed", receipt="local-receipt")
        actions.append({"id": "external-publish", "kind": "external", "status": "completed", "receipt": "receipt-1"})
        self.save_checkpoint()
        cases = (("verifier-failed", "fix or reconcile", True),
                 ("verifier-blocked", "verification is blocked", False),
                 ("type-check-only", "fresh behavioral evidence", True),
                 (None, "fresh behavioral evidence", True))
        for verdict, expected_action, replacement_allowed in cases:
            with self.subTest(verdict=verdict):
                head = "b" * 40 if verdict is None else "a" * 40
                self.forge["10"]["headRefOid"] = head
                self.forge_file.write_text(json.dumps(self.forge))
                if verdict:
                    self.review(verdict, head)
                before = self.inventory()
                unit = self.trusted_pickup()["units"][0]
                self.assertIn(expected_action, unit["next_safe_action"])
                self.assertEqual(unit["same_scope_replacement_allowed"], replacement_allowed)
                self.assertEqual(unit["replacement_packet"]["completed_action_receipts"], actions)
                self.assertEqual(before, self.inventory())

    def test_failed_done_unit_still_requires_safe_writer_ownership(self):
        self.call("unit", "set", "u1", "--state", "done")
        self.review("verifier-failed")
        self.save_checkpoint()
        for state, stopped, expected in (("running", False, "observe existing owner"),
                                         ("unknown", False, "previous writer is not confirmed stopped"),
                                         ("failed", False, "previous writer is not confirmed stopped")):
            with self.subTest(state=state):
                before = self.inventory()
                unit = self.trusted_pickup(self.host_state(state, stopped))["units"][0]
                self.assertFalse(unit["same_scope_replacement_allowed"])
                self.assertIn(expected, unit["next_safe_action"])
                self.assertEqual(unit["verification"], "verifier-failed")
                self.assertEqual(before, self.inventory())

    def test_finished_dispatch_leaves_building_unit_recoverable(self):
        self.call("unit", "add", "work", "--track", "build")
        self.call("unit", "set", "work", "--state", "building")
        assignment = self.unit("work", "worker", "worktree-B")
        dispatch = {"id": "send-worker", "kind": "dispatch", "status": "completed", "receipt": "dispatch-1"}
        assignment["next_actions"] = [dispatch]
        self.metadata["units"].append(assignment)
        host = self.host_state(owners=[{"id": "worker", "state": "failed", "writer_stopped": True}])
        for has_pr in (False, True):
            with self.subTest(has_pr=has_pr):
                if has_pr:
                    self.call("unit", "set", "work", "--state", "building", "--pr", "11", "--sha", "a" * 40)
                    self.forge["11"] = dict(self.forge["10"], number=11)
                    self.forge_file.write_text(json.dumps(self.forge))
                    self.call("ledger", "record", "11", "a" * 40, "unit-test-verified", "--evidence", "passing-run")
                self.save_checkpoint()
                unit = self.call("pickup", "--host-state", host)["units"][1]
                self.assertIn("create fresh owner", unit["next_safe_action"])
                self.assertTrue(unit["same_scope_replacement_allowed"])
                self.assertEqual(unit["replacement_packet"]["completed_action_receipts"], [dispatch])
                self.assertEqual(unit["replacement_packet"]["findings"], assignment["findings"])

    def test_done_local_unit_without_pr_preserves_historical_completion(self):
        self.call("unit", "add", "local-unit", "--track", "build")
        self.call("unit", "set", "local-unit", "--state", "done")
        self.metadata["units"].append(self.unit("local-unit", "local-owner", "local-scope"))
        self.save_checkpoint()
        before = self.inventory()
        unit = self.call("pickup")["units"][1]
        self.assertIn("preserve completed work", unit["next_safe_action"])
        self.assertFalse(unit["same_scope_replacement_allowed"])
        self.assertEqual(unit["replacement_packet"]["current_unit"]["state"], "done")
        self.assertEqual(before, self.inventory())

    def test_action_receipts_cannot_regress_or_disappear_and_findings_are_retained(self):
        action = self.metadata["units"][0]["next_actions"][0]
        action.update(status="pending")
        self.save_checkpoint()
        self.metadata["units"][0]["next_actions"] = []
        checkpoint = self.save_checkpoint()
        self.assertEqual(checkpoint["units"][0]["next_actions"][0]["status"], "pending")
        unit = self.call("pickup", "--host-state", self.host_state())["units"][0]
        self.assertFalse(unit["same_scope_replacement_allowed"])
        self.assertIn("reconcile pending action receipts", unit["next_safe_action"])
        action.update(status="completed", receipt="https://fixture.invalid/action/1")
        self.metadata["units"][0]["next_actions"] = [action]
        self.save_checkpoint()
        self.metadata["units"][0]["findings"] = ["The correction also needs UTF-8 input."]
        self.metadata["units"][0]["evidence"] = []
        self.metadata["units"][0]["next_actions"] = []
        checkpoint = self.save_checkpoint()
        self.assertEqual(checkpoint["units"][0]["next_actions"], [action])
        self.assertEqual(len(checkpoint["units"][0]["findings"]), 2)
        self.assertEqual(checkpoint["units"][0]["evidence"], ["reports/reproduction.md"])
        self.metadata["units"][0]["next_actions"] = [{**action, "status": "planned", "receipt": None}]
        before = (self.store / "checkpoint.json").read_bytes()
        self.assertIn("regress a completed", self.save_checkpoint(code=1))
        self.assertEqual((self.store / "checkpoint.json").read_bytes(), before)

    def test_overlapping_active_or_unknown_writer_forces_hold(self):
        self.call("unit", "add", "u2", "--track", "build")
        self.metadata["units"].append(self.unit("u2", "owner-2", "worktree-A"))
        self.save_checkpoint()
        owners = [{"id": "owner-1", "state": "stopped", "writer_stopped": True},
                  {"id": "owner-2", "state": "running", "writer_stopped": False}]
        for observation in (owners, owners[:1]):
            unit = self.call("pickup", "--host-state", self.host_state(owners=observation))["units"][0]
            self.assertFalse(unit["same_scope_replacement_allowed"])
            self.assertEqual(unit["overlapping_unconfirmed_owners"], ["owner-2"])
            self.assertIn("overlapping owners", unit["next_safe_action"])

    def test_former_owners_and_scopes_remain_reserved_until_fresh_stop(self):
        self.call("unit", "add", "u2", "--track", "build")
        self.call("unit", "set", "u2", "--state", "building")
        self.metadata["units"].append(self.unit("u2", "owner-2", "worktree-A"))
        self.save_checkpoint()
        self.metadata["units"][0]["work_scope"] = ["worktree-B"]
        self.save_checkpoint()
        self.metadata["units"][0]["owner_id"] = "owner-3"
        self.save_checkpoint()
        self.metadata["units"][0]["work_scope"] = ["worktree-C"]
        self.save_checkpoint()
        stopped = [{"id": owner, "state": "stopped", "writer_stopped": True}
                   for owner in ("owner-2", "owner-3")]
        for former in ([], [{"id": "owner-1", "state": "running", "writer_stopped": False}],
                       [{"id": "owner-1", "state": "completed", "writer_stopped": False}]):
            with self.subTest(former=former):
                host = self.host_state(owners=stopped + former)
                before = self.inventory()
                units = self.call("pickup", "--host-state", host)["units"]
                self.assertFalse(units[1]["same_scope_replacement_allowed"])
                self.assertIn("owner-1", units[1]["overlapping_unconfirmed_owners"])
                self.assertEqual(before, self.inventory())
        stopped.append({"id": "owner-1", "state": "stopped", "writer_stopped": True})
        units = self.call("pickup", "--host-state", self.host_state(owners=stopped))["units"]
        self.assertTrue(units[1]["same_scope_replacement_allowed"])

    def test_removed_unit_does_not_remove_its_writer_reservation(self):
        self.call("unit", "add", "u2", "--track", "build")
        self.call("unit", "set", "u2", "--state", "building")
        self.metadata["units"].append(self.unit("u2", "owner-2", "worktree-A"))
        self.save_checkpoint()
        self.metadata["units"].pop(0)
        rows = orch.read_table(self.store / "units.tsv", orch.UNIT_FIELDS)
        orch.write_table(self.store / "units.tsv", orch.UNIT_FIELDS, rows[1:])
        self.save_checkpoint()
        host = self.host_state(owners=[{"id": "owner-1", "state": "running", "writer_stopped": False},
                                       {"id": "owner-2", "state": "stopped", "writer_stopped": True}])
        unit = self.call("pickup", "--host-state", host)["units"][0]
        self.assertFalse(unit["same_scope_replacement_allowed"])
        self.assertEqual(unit["overlapping_unconfirmed_owners"], ["owner-1"])

    def test_pending_external_action_reserves_each_scope_until_receipt(self):
        for unit_id, scope in (("u2", "worktree-A"), ("u3", "worktree-B"), ("u4", "other")):
            self.call("unit", "add", unit_id, "--track", "build")
            self.call("unit", "set", unit_id, "--state", "building")
            self.metadata["units"].append(self.unit(unit_id, "owner-1", scope))
        publish = {"id": "publish", "kind": "external", "status": "pending", "receipt": None}
        writer = self.metadata["units"][0]
        writer["next_actions"] = [publish]
        self.save_checkpoint()
        writer["work_scope"] = ["worktree-B"]
        self.save_checkpoint()
        writer["work_scope"] = ["worktree-C"]
        self.save_checkpoint()
        host = self.host_state()
        before = self.inventory()
        units = self.call("pickup", "--host-state", host)["units"]
        self.assertEqual([unit["id"] for unit in units if unit["same_scope_replacement_allowed"]], ["u4"])
        self.assertEqual(before, self.inventory())
        publish.update(status="completed", receipt="published")
        self.save_checkpoint()
        units = self.call("pickup", "--host-state", host)["units"]
        self.assertEqual([unit["id"] for unit in units if unit["same_scope_replacement_allowed"]], ["u1", "u2", "u3", "u4"])

    def test_pending_dispatch_holds_shared_branch_and_releases_after_reconciliation(self):
        for unit_id in ("u2", "u3"):
            self.call("unit", "add", unit_id, "--track", "build")
            self.call("unit", "set", unit_id, "--state", "building")
            self.metadata["units"].append(self.unit(unit_id, "owner-1", f"worktree-{unit_id}"))
        for unit_id in ("u1", "u2"):
            self.call("unit", "set", unit_id, "--state", "building", "--branch", "shared")
        dispatch = {"id": "assign", "kind": "dispatch", "status": "pending", "receipt": None}
        self.metadata["units"][1]["next_actions"].append(dispatch)
        self.save_checkpoint()
        host = self.host_state()
        units = self.call("pickup", "--host-state", host)["units"]
        self.assertEqual([u["id"] for u in units if u["same_scope_replacement_allowed"]], ["u3"])
        self.assertIn("u2", units[0]["next_safe_action"])

        dispatch.update(status="completed", receipt="worker receipt")
        self.call("unit", "set", "u2", "--state", "completed")
        self.save_checkpoint()
        units = self.call("pickup", "--host-state", host)["units"]
        self.assertEqual([u["id"] for u in units if u["same_scope_replacement_allowed"]], ["u1", "u3"])

    def test_refresh_preserves_each_pending_dispatch_original_resources(self):
        writer = self.metadata["units"][0]
        for unit_id, scope, branch in (("old-tree", "worktree-A", ""), ("old-branch", "another-tree", "feature-A"),
                                       ("second-tree", "worktree-B", ""), ("disjoint", "unrelated-tree", "")):
            self.call("unit", "add", unit_id, "--track", "build")
            self.call("unit", "set", unit_id, "--state", "building")
            if branch:
                self.call("unit", "set", unit_id, "--state", "building", "--branch", branch)
            self.metadata["units"].append(self.unit(unit_id, "owner-1", scope))
        self.call("unit", "set", "u1", "--state", "building", "--branch", "feature-A")
        first = {"id": "first", "kind": "dispatch", "status": "pending", "receipt": None}
        second = {**first, "id": "second"}
        writer["next_actions"] = [first]
        legacy = self.save_checkpoint()
        legacy.pop("dispatch_scopes", None)
        (self.store / "checkpoint.json").write_text(json.dumps(legacy))
        units = self.call("pickup", "--host-state", self.host_state())["units"]
        self.assertEqual({u["id"] for u in units if u["same_scope_replacement_allowed"]}, {"second-tree", "disjoint"})

        writer["work_scope"] = ["worktree-B"]
        self.call("unit", "set", "u1", "--state", "building", "--branch", "feature-B")
        writer["next_actions"] = [second]
        self.save_checkpoint()
        writer["work_scope"] = ["worktree-C"]
        self.call("unit", "set", "u1", "--state", "building", "--branch", "feature-C")
        writer["next_actions"] = []
        self.save_checkpoint()
        host = self.host_state()

        def eligible():
            units = self.call("pickup", "--host-state", host)["units"]
            return {u["id"] for u in units if u["same_scope_replacement_allowed"]}

        self.assertEqual(eligible(), {"disjoint"})
        writer["next_actions"] = [{**first, "status": "completed", "receipt": "first receipt"}]
        self.save_checkpoint()
        self.assertEqual(eligible(), {"old-tree", "old-branch", "disjoint"})
        writer["next_actions"] = [{**second, "status": "completed", "receipt": "second receipt"}]
        self.save_checkpoint()
        self.assertEqual(eligible(), {"u1", "old-tree", "old-branch", "second-tree", "disjoint"})

    def test_only_one_replacement_per_shared_writable_scope(self):
        self.call("unit", "add", "u2", "--track", "build")
        self.call("unit", "set", "u2", "--state", "building")
        self.metadata["units"].append(self.unit("u2", "owner-2", "worktree-A"))
        self.save_checkpoint()
        owners = [{"id": owner, "state": "stopped", "writer_stopped": True}
                  for owner in ("owner-1", "owner-2")]
        units = self.call("pickup", "--host-state", self.host_state(owners=owners))["units"]
        self.assertEqual([u["id"] for u in units if u["same_scope_replacement_allowed"]], ["u1"])
        self.assertIn("u1", units[1]["next_safe_action"])

    def test_new_unit_holds_reuse_until_scope_is_checkpointed(self):
        self.call("unit", "set", "u1", "--state", "building", "--branch", "feature/shared")
        self.save_checkpoint()
        self.call("unit", "add", "u2", "--track", "build")
        host = self.host_state()
        for branch in ("feature/shared", "feature/other"):
            with self.subTest(branch=branch):
                self.call("unit", "set", "u2", "--state", "building", "--branch", branch)
                result = self.call("pickup", "--host-state", host)
                self.assertFalse(result["units"][0]["same_scope_replacement_allowed"])
                self.assertIn("u2", result["units"][0]["next_safe_action"])
                self.assertFalse(result["uncheckpointed_units"][0]["same_scope_replacement_allowed"])
        self.metadata["units"].append(self.unit("u2", "owner-2", "worktree-B"))
        self.save_checkpoint()
        result = self.call("pickup", "--host-state", host)
        self.assertTrue(result["units"][0]["same_scope_replacement_allowed"])
        self.assertFalse(result["units"][1]["same_scope_replacement_allowed"])

    def test_changed_branch_needs_new_ownership_and_shared_branches_count_as_scope(self):
        self.call("unit", "set", "u1", "--state", "building", "--branch", "shared")
        self.call("unit", "add", "u2", "--track", "build")
        self.call("unit", "set", "u2", "--state", "building", "--branch", "other")
        self.metadata["units"].append(self.unit("u2", "owner-2", "worktree-B"))
        self.save_checkpoint()
        self.call("unit", "set", "u2", "--state", "building", "--branch", "shared")
        owners = [{"id": owner, "state": "stopped", "writer_stopped": True}
                  for owner in ("owner-1", "owner-2")]
        result = self.call("pickup", "--host-state", self.host_state(owners=owners))
        self.assertFalse(any(unit["same_scope_replacement_allowed"] for unit in result["units"]))
        self.save_checkpoint()
        result = self.call("pickup", "--host-state", self.host_state(owners=owners[:1]))
        self.assertFalse(result["units"][0]["same_scope_replacement_allowed"])
        self.assertEqual(result["units"][0]["overlapping_unconfirmed_owners"], ["owner-2"])

    def test_owner_observation_expires_during_forge_reads(self):
        self.forge_delay = 0.6
        result = self.call("pickup", "--host-state", self.host_state(age=299))
        self.assertFalse(result["units"][0]["same_scope_replacement_allowed"])
        self.assertIn("fresh", result["host_error"])

    def test_resolved_findings_stay_resolved_on_stale_checkpoint_refresh(self):
        finding = self.metadata["units"][0]["findings"][0]
        self.metadata["units"][0]["findings"] = []
        self.metadata["units"][0]["resolved_findings"] = [finding]
        checkpoint = self.save_checkpoint()
        self.assertEqual(checkpoint["units"][0]["findings"], [])
        self.assertEqual(checkpoint["units"][0]["resolved_findings"], [finding])
        self.metadata["units"][0]["findings"] = [finding]
        del self.metadata["units"][0]["resolved_findings"]
        checkpoint = self.save_checkpoint()
        self.assertEqual(checkpoint["units"][0]["findings"], [])
        self.assertEqual(checkpoint["units"][0]["resolved_findings"], [finding])

    def test_abandoned_units_are_not_reassigned_and_release_their_scope(self):
        self.call("unit", "add", "u2", "--track", "build")
        self.call("unit", "set", "u2", "--state", "building")
        self.metadata["units"].append(self.unit("u2", "owner-2", "worktree-A"))
        stopped = [{"id": owner, "state": "stopped", "writer_stopped": True} for owner in ("owner-1", "owner-2")]
        running = [{"id": "owner-1", "state": "running", "writer_stopped": False}, stopped[1]]
        for state in ("abandoned", "zombie-reconciled"):
            with self.subTest(state=state):
                self.call("unit", "set", "u1", "--state", state)
                self.save_checkpoint()
                units = self.call("pickup", "--host-state", self.host_state(owners=stopped))["units"]
                self.assertEqual([u["id"] for u in units if u["same_scope_replacement_allowed"]], ["u2"])
                self.assertIn(state, units[0]["next_safe_action"])
                units = self.call("pickup", "--host-state", self.host_state(owners=running))["units"]
                self.assertIn("observe existing owner", units[0]["next_safe_action"])
                self.assertFalse(units[1]["same_scope_replacement_allowed"])

    def test_unknown_and_held_states_never_dispatch_from_legacy_rows(self):
        host = self.host_state()
        for state in ("abandoned", "zombie-reconciled", "abandonded", "blocked", "needs-human", " ", "future-state", "pending", "needs-verify"):
            with self.subTest(state=state):
                if state in ("abandonded", " ", "future-state"):
                    self.call("unit", "set", "u1", "--state", state, code=1)
                rows = orch.read_table(self.store / "units.tsv", orch.UNIT_FIELDS)
                rows[0]["state"] = state
                orch.write_table(self.store / "units.tsv", orch.UNIT_FIELDS, rows)
                before = self.inventory()
                result = self.call("pickup", "--host-state", host)
                self.assertFalse(result["units"][0]["same_scope_replacement_allowed"])
                self.assertEqual(result, self.call("pickup", "--host-state", host))
                self.assertEqual(before, self.inventory())
        self.call("unit", "set", "u1", "--state", "building")
        self.assertTrue(self.call("pickup", "--host-state", host)["units"][0]["same_scope_replacement_allowed"])
        self.call("gate", "park", "hold", "--unit", "u1", "--question", "Continue?", "--options", "yes,no", "--default", "no")
        self.assertFalse(self.call("pickup", "--host-state", host)["units"][0]["same_scope_replacement_allowed"])

    def test_late_worker_report_cannot_complete_a_failed_unit_in_either_order(self):
        for worker_first in (False, True):
            with self.subTest(worker_first=worker_first):
                self.store = self.root / f"order-{worker_first}"
                self.call("init")
                self.call("unit", "add", "u1", "--track", "build")
                self.call("unit", "set", "u1", "--state", "done", "--pr", "10", "--sha", "a" * 40)
                self.review_events = {}
                self.save_checkpoint()
                def worker():
                    self.call("ledger", "record", "10", "a" * 40, "unit-test-verified", "--evidence", "worker.md", "--verifier", "reviewer")
                if worker_first:
                    worker()
                    self.review("verifier-failed")
                else:
                    self.review("verifier-failed")
                    worker()
                before = self.inventory()
                unit = self.trusted_pickup()["units"][0]
                self.assertEqual(unit["verification"], "verifier-failed")
                self.assertNotIn("complete;", unit["next_safe_action"])
                self.assertEqual(len(unit["replacement_packet"]["ledger_decision"]["events"]), 2)
                self.assertEqual(before, self.inventory())

    def test_conflicts_need_an_explicit_later_independent_recheck(self):
        self.call("unit", "set", "u1", "--state", "done")
        failed = self.review("verifier-failed", supersedes=[])
        passed = self.review("unit-test-verified", supersedes=[])
        unit = self.trusted_pickup()["units"][0]
        self.assertEqual(unit["verification"], "RECONCILE")
        self.assertFalse(unit["same_scope_replacement_allowed"])
        recheck = self.review("unit-test-verified", supersedes=[failed["event_id"], passed["event_id"]])
        unit = self.trusted_pickup()["units"][0]
        self.assertEqual(unit["verification"], "unit-test-verified")
        self.assertIn("preserve completed work", unit["next_safe_action"])
        review = self.reviews[int(recheck["review_id"])]
        review["submitted_at"] = "2019-01-01T00:00:00+00:00"
        unit = self.trusted_pickup()["units"][0]
        self.assertEqual(unit["verification"], "NOT-VERIFIED")
        self.assertFalse(unit["same_scope_replacement_allowed"])

    def test_unrecorded_independent_failure_holds_until_evidence_is_reconciled(self):
        passed = self.review("unit-test-verified", supersedes=[])
        failed = self.review("verifier-failed", supersedes=[])
        rows = orch.read_ledger(self.store)
        orch.write_table(self.store / "ledger.tsv", orch.LEDGER_FIELDS, rows[:1])
        evidence = self.store / failed["evidence"]
        contents = evidence.read_bytes()
        evidence.unlink()

        def record_failure():
            return self.call("ledger", "record", "10", "a" * 40, "verifier-failed", "--evidence", failed["evidence"],
                             "--repository", "fixture/repo", "--base", "b" * 40, "--repo", str(self.root),
                             "--review-id", failed["review_id"], *self.policy())

        def decision():
            return self.trusted_pickup()["units"][0]["replacement_packet"]["ledger_decision"]

        self.assertEqual(record_failure()["authority"], "informational")
        self.assertEqual(decision()["status"], "HOLD")
        evidence.write_bytes(contents)
        self.assertEqual(decision()["status"], "HOLD")
        self.assertEqual(record_failure()["authority"], "authenticated-review")
        self.assertEqual(decision()["verdict"], "RECONCILE")
        self.review("unit-test-verified", supersedes=[passed["event_id"], failed["event_id"]])
        self.assertEqual(decision()["status"], "PASS")

    def test_unavailable_scoped_review_holds_without_trusting_a_bogus_id(self):
        self.review("unit-test-verified", supersedes=[])
        receipt = self.call("ledger", "record", "10", "a" * 40, "verifier-failed", "--evidence", "missing.md",
                            "--repository", "fixture/repo", "--base", "b" * 40, "--repo", str(self.root),
                            "--review-id", "999", *self.policy())
        self.assertEqual(receipt["authority"], "informational")

        def decide():
            return orch.ledger_decision(self.store, "fixture/repo", 10, "a" * 40, "b" * 40, {2}, self.root, {1})

        with patch.object(orch, "gh_json", side_effect=self.fake_forge):
            self.assertEqual(decide()["status"], "PASS")

        def unavailable(arguments, repo):
            if arguments == ["api", "repos/fixture/repo/pulls/10/reviews/999"]:
                raise orch.ForgeReadError("fixture unavailable")
            return self.fake_forge(arguments, repo)

        with patch.object(orch, "gh_json", side_effect=unavailable):
            self.assertEqual(decide()["status"], "HOLD")

        reads = 0

        def moved_patch(arguments, repo):
            nonlocal reads
            value = self.fake_forge(arguments, repo)
            if arguments == ["api", "repos/fixture/repo/pulls/10"]:
                reads += 1
                if reads == 3:
                    value["head"]["sha"] = "c" * 40
            return value

        with patch.object(orch, "gh_json", side_effect=moved_patch):
            self.assertEqual(decide()["status"], "HOLD")

    def test_recorded_authenticated_claim_cannot_disappear_or_change(self):
        self.review("unit-test-verified", supersedes=[])
        failed = self.review("verifier-failed", supersedes=[])
        rows = orch.read_ledger(self.store)
        orch.write_table(self.store / "ledger.tsv", orch.LEDGER_FIELDS, rows[:1])
        evidence = self.store / failed["evidence"]
        contents = evidence.read_bytes()
        evidence.unlink()

        def record(verdict):
            return self.call("ledger", "record", "10", "a" * 40, verdict, "--evidence", failed["evidence"],
                             "--repository", "fixture/repo", "--base", "b" * 40, "--repo", str(self.root),
                             "--review-id", failed["review_id"], *self.policy())

        def decide(forge=None):
            with patch.object(orch, "gh_json", side_effect=forge or self.fake_forge):
                return orch.ledger_decision(self.store, "fixture/repo", 10, "a" * 40, "b" * 40, {2}, self.root, {1})

        self.assertEqual(record("verifier-failed")["authority"], "informational")
        evidence.write_bytes(contents)
        self.assertEqual(record("unit-test-verified")["authority"], "informational")
        self.assertEqual(decide()["status"], "HOLD")
        review_id = int(failed["review_id"])
        original = self.reviews[review_id].copy()
        for change in ({"state": "DISMISSED"}, {"body": "edited"}, {"state": "APPROVED"}):
            with self.subTest(change=change):
                self.reviews[review_id] = {**original, **change}
                self.assertEqual(decide()["status"], "HOLD")
        marker, body = original["body"].split("\n", 1)
        claim = json.loads(body)
        claim["evidence_sha256"] = "f" * 64
        self.reviews[review_id] = {**original, "body": marker + "\n" + json.dumps(claim)}
        self.assertEqual(decide()["status"], "HOLD")
        self.reviews[review_id] = original

        def missing(arguments, repo):
            if arguments == ["api", f"repos/fixture/repo/pulls/10/reviews/{review_id}"]:
                raise orch.StoreError("review not found")
            return self.fake_forge(arguments, repo)

        self.assertEqual(decide(missing)["status"], "HOLD")
        ledger_path = self.store / "ledger.tsv"
        current = ledger_path.read_bytes()
        previous = orch.read_ledger(self.store)
        for row in previous:
            row["review_claim"] = ""
            row["event_id"] = orch.event_identity(row)
        orch.write_table(ledger_path, orch.PREVIOUS_LEDGER_FIELDS, previous)
        self.assertEqual(decide(missing)["status"], "HOLD")
        ledger_path.write_bytes(current)
        self.assertEqual(record("verifier-failed")["authority"], "authenticated-review")
        self.assertEqual(decide()["verdict"], "RECONCILE")

    def test_unverified_forge_attempt_requires_explicit_recording(self):
        self.review("unit-test-verified", supersedes=[])
        failed = self.review("verifier-failed", supersedes=[])
        rows = orch.read_ledger(self.store)
        orch.write_table(self.store / "ledger.tsv", orch.LEDGER_FIELDS, rows[:1])
        args = ("ledger", "record", "10", "a" * 40, "verifier-failed", "--evidence", failed["evidence"],
                "--repository", "fixture/repo", "--base", "b" * 40, "--repo", str(self.root),
                "--review-id", failed["review_id"], *self.policy())
        with patch.object(orch, "read_review_claim", side_effect=orch.ForgeReadError("fixture offline")):
            self.assertEqual(self.call(*args)["authority"], "informational")
        review = self.reviews.pop(int(failed["review_id"]))
        self.assertEqual(self.trusted_pickup()["units"][0]["replacement_packet"]["ledger_decision"]["status"], "HOLD")
        self.reviews[int(failed["review_id"])] = review
        self.assertEqual(self.trusted_pickup()["units"][0]["replacement_packet"]["ledger_decision"]["status"], "HOLD")
        self.assertEqual(self.call(*args)["authority"], "authenticated-review")
        self.assertEqual(self.trusted_pickup()["units"][0]["verification"], "RECONCILE")

    def test_unrelated_and_untrusted_reviews_do_not_block_a_valid_pass(self):
        self.review("unit-test-verified", supersedes=[])
        failed = self.review("verifier-failed", supersedes=[])
        rows = orch.read_ledger(self.store)
        orch.write_table(self.store / "ledger.tsv", orch.LEDGER_FIELDS, rows[:1])
        review_id = int(failed["review_id"])
        original = self.reviews[review_id].copy()
        marker, body = original["body"].split("\n", 1)
        unrelated = json.loads(body)
        unrelated["base"] = "c" * 40
        variants = ({"user": {"id": 99, "login": "outsider"}}, {"commit_id": "c" * 40},
                    {"body": "An ordinary review without a Harness attestation."},
                    {"body": None, "submitted_at": None},
                    {"body": marker + "\n" + json.dumps(unrelated)})
        for change in variants:
            with self.subTest(change=change):
                self.reviews[review_id] = {**original, **change}
                receipt = self.call("ledger", "record", "10", "a" * 40, "verifier-failed", "--evidence", failed["evidence"],
                                    "--repository", "fixture/repo", "--base", "b" * 40, "--repo", str(self.root),
                                    "--review-id", failed["review_id"], *self.policy())
                self.assertEqual(receipt["authority"], "informational")
                self.assertEqual(self.trusted_pickup()["units"][0]["replacement_packet"]["ledger_decision"]["status"], "PASS")

    def test_review_becoming_trusted_requires_explicit_recording(self):
        self.review("unit-test-verified", supersedes=[])
        failed = self.review("verifier-failed", supersedes=[])
        rows = orch.read_ledger(self.store)
        orch.write_table(self.store / "ledger.tsv", orch.LEDGER_FIELDS, rows[:1])
        self.reviews[int(failed["review_id"])]["user"] = {"id": 99, "login": "outsider"}
        args = ("ledger", "record", "10", "a" * 40, "verifier-failed", "--evidence", failed["evidence"],
                "--repository", "fixture/repo", "--base", "b" * 40, "--repo", str(self.root),
                "--review-id", failed["review_id"], *self.policy())
        self.assertEqual(self.call(*args)["authority"], "informational")

        def decide(trusted):
            with patch.object(orch, "gh_json", side_effect=self.fake_forge):
                return orch.ledger_decision(self.store, "fixture/repo", 10, "a" * 40, "b" * 40,
                                            trusted, self.root, {1})

        self.assertEqual(decide({2})["status"], "PASS")
        self.assertEqual(decide({2, 99})["status"], "HOLD")
        self.assertEqual(decide({2})["status"], "PASS")
        self.assertEqual(self.call(*args, "--trusted-reviewer", "99")["authority"], "authenticated-review")
        self.assertEqual(decide({2, 99})["verdict"], "RECONCILE")

    def test_repository_case_does_not_hide_independent_failure(self):
        self.call("unit", "set", "u1", "--state", "done")
        failure = self.review("verifier-failed", repository="Fixture/Repo", supersedes=[])
        passed = self.review("unit-test-verified", repository="fixture/repo", supersedes=[])
        unit = self.trusted_pickup()["units"][0]
        self.assertEqual(unit["verification"], "RECONCILE")
        self.assertNotIn("complete;", unit["next_safe_action"])
        self.assertEqual(len(unit["replacement_packet"]["ledger_decision"]["events"]), 2)
        self.review("unit-test-verified", repository="FIXTURE/REPO", supersedes=[failure["event_id"], passed["event_id"]])
        unit = self.trusted_pickup()["units"][0]
        self.assertEqual(unit["verification"], "unit-test-verified")
        self.assertIn("complete;", unit["next_safe_action"])
        replay = self.call("ledger", "record", "10", "a" * 40, "verifier-failed", "--evidence", failure["evidence"],
                           "--repository", "fixture/repo", "--base", "b" * 40, "--repo", str(self.root),
                           "--review-id", failure["review_id"], *self.policy())
        self.assertEqual(replay["event_id"], failure["event_id"])
        self.assertEqual(len(orch.read_ledger(self.store)), 3)

    def test_trusted_review_requires_forge_identity_evidence_and_exact_patch(self):
        receipt = self.review("unit-test-verified")
        review = self.reviews[int(receipt["review_id"])]
        evidence = self.store / receipt["evidence"]
        original = evidence.read_bytes()
        def decision(**overrides):
            args = {"store": self.store, "repository": "fixture/repo", "pr": 10, "head": "a" * 40,
                    "base": "b" * 40, "trusted_reviewers": {2}, "repo_path": self.root, "authors": {1}}
            args.update(overrides)
            with patch.object(orch, "gh_json", side_effect=self.fake_forge):
                return orch.ledger_decision(**args)
        self.assertEqual(decision()["status"], "PASS")
        for change in ({"repository": "other/repo"}, {"pr": 11}, {"head": "c" * 40}, {"base": "c" * 40},
                       {"authors": {1, 3}}, {"trusted_reviewers": {3}}, {"trusted_reviewers": set()}):
            with self.subTest(change=change):
                self.assertNotEqual(decision(**change)["status"], "PASS")
        evidence.write_bytes(b"altered evidence")
        self.assertNotEqual(decision()["status"], "PASS")
        evidence.unlink()
        self.assertNotEqual(decision()["status"], "PASS")
        evidence.write_bytes(original)
        review["user"] = {"id": 1, "login": "author"}
        self.assertNotEqual(decision(trusted_reviewers={1, 2})["status"], "PASS")
        review["user"] = {"id": 2, "login": "reviewer"}
        review["body"] = review["body"].replace('"schema_version": 1', '"schema_version": 1, "schema_version": 1')
        self.assertNotEqual(decision()["status"], "PASS")

    def test_untrusted_labels_and_missing_proof_are_only_informational(self):
        for arguments in (("--verifier", "reviewer"),
                          ("--review-id", "77", "--repository", "fixture/repo", "--base", "b" * 40,
                           "--repo", str(self.root), *self.policy())):
            with self.subTest(arguments=arguments):
                result = self.call("ledger", "record", "10", "a" * 40, "unit-test-verified", "--evidence", "missing.md", *arguments)
                self.assertEqual(result["authority"], "informational")
        self.call("unit", "set", "u1", "--state", "done")
        unit = self.trusted_pickup()["units"][0]
        self.assertEqual(unit["verification"], "NOT-VERIFIED")
        self.assertNotIn("complete;", unit["next_safe_action"])

    def test_pickup_cli_with_in_process_forge_adapter(self):
        wrapper = self.root / "fixture-cli.py"
        wrapper.write_text("import json, runpy, sys\n"
                           "module = runpy.run_path(sys.argv[1])\n"
                           "def forge(args, repo):\n"
                           "    assert args[:3] == ['pr', 'view', '10'], args\n"
                           "    return {'number': 10, 'headRefOid': 'a' * 40, 'state': 'OPEN', 'isCrossRepository': False}\n"
                           "module['main'].__globals__['gh_json'] = forge\n"
                           "sys.exit(module['main'](sys.argv[2:]))\n")
        command = [sys.executable, str(wrapper), str(SCRIPT), "--store", str(self.store), "pickup", "--host-state", self.host_state(), "--json"]
        before = self.inventory()
        result = subprocess.run(command, text=True, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(json.loads(result.stdout)["units"][0]["same_scope_replacement_allowed"])
        self.assertEqual(before, self.inventory())

    def test_schema_and_corruption_errors_are_actionable(self):
        self.metadata["units"][0]["work_scope"] = []
        self.assertIn("nonempty string list", self.save_checkpoint(code=1))
        checkpoint_path = self.store / "checkpoint.json"
        checkpoint = json.loads(checkpoint_path.read_text())
        checkpoint["snapshot"]["inbox"]["inbox"]["pointers"] = [{"broken": True}]
        checkpoint_path.write_text(json.dumps(checkpoint))
        self.assertIn("checkpoint inbox pointer", self.call("pickup", code=1))

    def test_pickup_does_not_create_a_lock_and_works_while_writer_lock_is_held(self):
        (self.store / ".orch.lock").unlink()
        state = self.host_state()
        before = self.inventory()
        first = self.call("pickup", "--host-state", state)
        self.assertEqual(first, self.call("pickup", "--host-state", state))
        self.assertEqual(self.inventory(), before)
        self.assertFalse((self.store / ".orch.lock").exists())
        if os.name != "nt":
            import fcntl
            with (self.store / ".orch.lock").open("w") as stream:
                fcntl.flock(stream, fcntl.LOCK_EX)
                self.call("pickup", "--host-state", state)


if __name__ == "__main__":
    unittest.main()
