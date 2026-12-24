#!/usr/bin/env python3
"""Publish an existing PR or request one guarded merge after authorized verification."""

import argparse
from dataclasses import asdict
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.parse import quote, urlparse

sys.dont_write_bytecode = True
from landing_guard import Host, Hold, Journal, receipt_decision, require, verify_acceptance, verify_ledger
from pr_receipt import Collector, ReadError, field, positive_int, positive_timeout


class Publisher:
    def __init__(self, args):
        self.args = args
        self.reader = Collector(args.repo, args.number, args.timeout, 200)

    def git(self, *arguments):
        remaining = self.reader.deadline - time.monotonic()
        if remaining <= 0:
            raise ReadError("global deadline exceeded")
        try:
            result = subprocess.run(["git", *arguments], capture_output=True, text=True,
                                    timeout=remaining, check=False)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ReadError(f"git command failed: {exc}") from exc
        if result.returncode:
            raise ReadError(f"git {arguments[0]} failed: {result.stderr.strip()[:500]}")
        return result.stdout.strip()

    def api(self, endpoint, payload=None):
        arguments = ["api", endpoint, "--method", "GET" if payload is None else "PUT",
                     "-H", "X-GitHub-Api-Version: 2026-03-10"]
        if payload is not None:
            arguments += ["--input", "-"]
        raw = self.reader.command(arguments, None if payload is None else json.dumps(payload).encode())
        try:
            return json.loads(raw)
        except (ValueError, UnicodeError) as exc:
            raise ReadError("invalid JSON response") from exc

    def current(self):
        snapshot = self.reader.snapshot()
        if snapshot.head_sha != self.args.expected_head:
            raise ReadError("published head differs from --expected-head")
        if snapshot.state != "OPEN":
            raise ReadError("PR is not open")
        return snapshot

    def unchanged(self, before):
        after = self.current()
        keys = ("id", "url", "head_ref", "head_repository", "head_url", "head_ssh_url",
                "base_ref", "base_sha")
        if any(getattr(before, key) != getattr(after, key) for key in keys):
            raise ReadError("PR target or base changed before publication")
        return after

    def push(self, before):
        if before.head_repository is None:
            raise ReadError("head repository is unavailable")
        parsed = urlparse(before.head_url)
        if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
                or parsed.query or parsed.fragment or parsed.path.strip("/") != before.head_repository):
            raise ReadError("head repository URL does not match GitHub identity")
        target = before.head_url + ".git"
        if self.args.transport == "ssh":
            target = before.head_ssh_url
            if target != f"git@{parsed.hostname}:{before.head_repository}.git":
                raise ReadError("head repository SSH URL does not match GitHub identity")
        ref = "refs/heads/" + before.head_ref
        self.git("check-ref-format", ref)
        local_head = self.git("rev-parse", "--verify", "HEAD^{commit}")
        remote = self.git("ls-remote", "--refs", target, ref)
        if not remote:
            raise ReadError("published head branch does not exist; refusing branch creation")
        if remote.split() != [self.args.expected_head, ref]:
            raise ReadError("remote head differs from --expected-head")
        if not self.args.allow_rewrite:
            self.git("merge-base", "--is-ancestor", self.args.expected_head, local_head)
        self.unchanged(before)
        self.git("-c", "push.recurseSubmodules=no", "push", "--porcelain", "--no-follow-tags",
                 f"--force-with-lease={ref}:{self.args.expected_head}", target, f"{local_head}:{ref}")
        remote = self.git("ls-remote", "--refs", target, ref)
        after = self.reader.snapshot()
        if (remote.split() != [local_head, ref] or after.head_sha != local_head
                or after.head_ref != before.head_ref or after.head_repository != before.head_repository):
            raise ReadError("push sent but publication not confirmed; inspect before retrying")
        return {**asdict(after), "status": "published"}, 0

    def check_stack(self, before):
        stacks = self.api(f"repos/{self.args.repo}/stacks?pull_request={self.args.number}&per_page=2")
        if not isinstance(stacks, list) or len(stacks) > 1:
            raise ReadError("native stack membership is ambiguous")
        if not stacks:
            return None
        stack = stacks[0]
        members = field(stack, "pull_requests", list)
        numbers = [field(member, "number", int) for member in members]
        if numbers.count(self.args.number) != 1 or len(set(numbers)) != len(numbers):
            raise ReadError("native stack does not identify the requested PR exactly once")
        position = numbers.index(self.args.number)
        for member in members[:position]:
            if (field(member, "merged_at", str, True) is None
                    or field(member, "state", str) != "closed"):
                raise ReadError(f"native stack predecessor #{member['number']} is not merged")
        target = members[position]
        if (field(target, "state", str) != "open" or field(target, "merged_at", str, True) is not None
                or field(field(target, "head", dict), "sha", str) != before.head_sha):
            raise ReadError("native stack head or state differs from PR snapshot")
        return field(stack, "number", int)

    def remaining(self):
        return self.reader.deadline - time.monotonic()

    def patch_id(self, host, before):
        root = host.policy["acceptance"]["repo_path"]
        def run(arguments, data=None):
            require(self.remaining() > 0, "landing-deadline-exceeded")
            try:
                result = subprocess.run(["git", "-C", root, *arguments], input=data, capture_output=True,
                                        timeout=self.remaining(), check=False)
            except (OSError, subprocess.TimeoutExpired) as exc:
                raise Hold("patch-identity-unavailable") from exc
            require(result.returncode == 0 and len(result.stdout) <= 16 * 1024 * 1024,
                    "patch-identity-unavailable")
            return result.stdout
        patch = run(["diff", "--no-ext-diff", "--no-textconv", "--binary", "--full-index",
                     before.base_sha, before.head_sha, "--"])
        output = run(["patch-id", "--stable"], patch).decode("ascii", errors="replace").split()
        require(len(output) == 2 and re.fullmatch(r"[0-9a-f]{40}", output[0]), "patch-identity-unavailable")
        return output[0]

    def queue_policy(self, before):
        branch = quote(before.base_ref, safe="")
        root = f"repos/{self.args.repo}/"
        return (self.api(root + f"rules/branches/{branch}"),
                self.api(root + f"branches/{branch}/protection"))

    def result_for(self, response, before, stack_number=None):
        status = field(response, "status", str)
        details = field(response, "details", dict)
        return {"repository": self.args.repo, "number": self.args.number,
                "head_sha": before.head_sha, "stack_number": stack_number, "status": status, "details": details}

    def validate_request(self, result, before):
        details = result["details"]
        request_id = field(details, "uuid", str)
        require(re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", request_id),
                "merge-request-id-invalid")
        require(all(details.get(key) == value for key, value in {
            "expected_head_sha": before.head_sha, "merge_method": "squash",
            "merge_action": "default", "bypass_rules": False,
        }.items()), "merge-request-options-mismatch")
        return request_id

    def reconcile(self, journal, record, before):
        require(type(record) is dict and type(record.get("decision")) is dict, "request-journal-invalid")
        decision = record["decision"]
        require(decision.get("repository", "").casefold() == self.args.repo.casefold()
                and decision.get("number") == self.args.number and decision.get("head_sha") == before.head_sha,
                "request-journal-scope-mismatch")
        if before.state == "MERGED" and before.merged_at:
            return {**decision, "status": "merged", "reconciled": True}, 0
        request_id = record.get("uuid")
        require(isinstance(request_id, str) and re.fullmatch(
            r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", request_id),
            "merge-request-uncertain")
        endpoint = f"repos/{self.args.repo}/pulls/{self.args.number}/merge-async/{request_id}"
        result = self.result_for(self.api(endpoint), before)
        if result["status"] == "merged":
            after = self.reader.snapshot()
            require(after.state == "MERGED" and after.merged_at and after.head_sha == before.head_sha,
                    "merge-not-confirmed")
            return {**result, "reconciled": True}, 0
        if result["status"] in {"pending", "enqueued"}:
            require(self.validate_request(result, before) == request_id, "merge-request-id-mismatch")
            return {**result, "reconciled": True}, 3
        raise Hold("merge-request-unresolved")

    def merge(self):
        host = Host.load()
        before = self.reader.snapshot()
        require(before.head_sha == self.args.expected_head, "published-head-mismatch")
        journal = Journal(host, before)
        existing = journal.read()
        if existing is not None:
            return self.reconcile(journal, existing, before)
        require(before.state == "OPEN" and not before.draft, "pr-not-open-or-draft")
        stack_number = self.check_stack(before)
        # The native API can merge predecessors and exposes no atomic stack version guard.
        require(stack_number is None, "native-stack-atomicity-unavailable")
        patch_id = self.patch_id(host, before)
        host.authorize(before, patch_id)
        receipt = self.reader.collect()
        acceptance = verify_acceptance(host, before, self.remaining)
        ledger = verify_ledger(host, before, self.reader.deadline)
        rules, protection = self.queue_policy(before)
        decision = receipt_decision(before, receipt, host, ledger, acceptance, rules, protection, patch_id)
        try:
            current = self.unchanged(before)
        except ReadError as exc:
            raise Hold("pr-identity-changed") from exc
        require(not current.draft and current.review_decision == "APPROVED"
                and current.mergeable == "MERGEABLE" and current.merge_state in {"CLEAN", "UNSTABLE"},
                "pr-readiness-changed")
        host.authorize(current, patch_id)
        if not self.args.execute:
            return {**decision, "dry_run": True}, 0
        journal.begin(decision)
        endpoint = f"repos/{self.args.repo}/pulls/{self.args.number}/merge-async"
        payload = {"sha": self.args.expected_head, "merge_method": "squash",
                   "merge_action": "default", "bypass_rules": False}
        response = self.api(endpoint, payload)  # An error leaves the intent in place.
        wait_until = min(self.reader.deadline, time.monotonic() + self.args.wait)
        request_id = None
        while True:
            result = self.result_for(response, before, stack_number)
            status, details = result["status"], result["details"]
            if status == "merged":
                after = self.reader.snapshot()
                if after.state != "MERGED" or not after.merged_at or after.head_sha != before.head_sha:
                    raise ReadError("merge response received but merged PR state not confirmed")
                return result, 0
            if status == "failed":
                raise ReadError("merge failed: " + str(details.get("message", "unknown reason")))
            if status not in {"pending", "enqueued"}:
                raise ReadError("unknown asynchronous merge status")
            observed_id = self.validate_request(result, before)
            require(request_id is None or observed_id == request_id, "merge-request-id-mismatch")
            request_id = observed_id
            journal.update({"decision": decision, "status": status, "uuid": request_id})
            if status == "enqueued":
                return result, 3
            if time.monotonic() >= wait_until:
                return result, 3
            time.sleep(min(1, max(0, wait_until - time.monotonic())))
            if time.monotonic() >= wait_until:
                return result, 3
            response = self.api(endpoint + "/" + request_id)


def wait_seconds(value):
    result = float(value)
    if not math.isfinite(result) or result < 0:
        raise argparse.ArgumentTypeError("must be finite and nonnegative")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ("push", "merge"):
        command = commands.add_parser(name)
        command.add_argument("--repo", required=True)
        command.add_argument("number", type=positive_int)
        command.add_argument("--expected-head", required=True)
        command.add_argument("--timeout", type=positive_timeout, default=60)
        if name == "push":
            command.add_argument("--allow-rewrite", action="store_true")
            command.add_argument("--transport", choices=("ssh", "https"), default="ssh")
        else:
            command.add_argument("--wait", type=wait_seconds, default=10)
            command.add_argument("--execute", action="store_true", help="submit after host-authorized evidence checks")
    args = parser.parse_args(argv)
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", args.repo):
        parser.error("--repo must be OWNER/REPO")
    if not re.fullmatch(r"[0-9a-f]{40}", args.expected_head):
        parser.error("--expected-head must be a full lowercase commit SHA")
    try:
        publisher = Publisher(args)
        if args.action == "merge":
            result, code = publisher.merge()
        else:
            result, code = publisher.push(publisher.current())
    except ReadError as exc:
        print(f"Publication stopped: {exc}", file=sys.stderr)
        print("A write may have been accepted. Inspect current GitHub state before retrying.", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
