#!/usr/bin/env python3
"""Plain-file orchestration bookkeeping. Requires Python 3.10+; frontier reads use gh."""

import argparse
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from uuid import uuid4


UNIT_FIELDS = ("id", "track", "state", "branch", "pr", "sha", "brief")
LEGACY_LEDGER_FIELDS = ("pr", "sha", "verdict", "evidence", "verifier", "ts")
PREVIOUS_LEDGER_FIELDS = LEGACY_LEDGER_FIELDS + ("event_id", "repository", "base", "review_id", "reviewer_id",
                                                "authors", "evidence_sha256", "supersedes")
LEDGER_FIELDS = PREVIOUS_LEDGER_FIELDS + ("review_claim",)
POINTER_FIELDS = ("ts", "agent", "unit", "status", "report")
VERDICTS = ("live-ui-verified", "unit-test-verified", "type-check-only",
            "verifier-blocked", "verifier-failed")
COMPLETION_STATES = {"done", "completed", "landed", "merged"}
RELEASED_STATES = {"abandoned", "zombie-reconciled"}
UNIT_STATES = COMPLETION_STATES | RELEASED_STATES | {
    "pending", "building", "needs-verify", "blocked", "needs-human"}


class StoreError(Exception):
    pass


class Missing(StoreError):
    pass


class ForgeReadError(StoreError):
    pass


class ForgeNotFound(StoreError):
    pass


class UntrustedReview(StoreError):
    pass


class PatchIdentityError(StoreError):
    pass


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def cell(value):
    result = re.sub(r"[\t\r\n]", " ", str(value))
    return "'" + result if result.startswith(("=", "+", "-", "@")) else result


def required(value, label):
    result = cell(value)
    if not result.strip():
        raise StoreError(f"{label} must not be empty")
    return result


def atomic_write(path, text):
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def read_table(path, fields):
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError as exc:
        raise StoreError(f"store is not initialized at {path.parent}; run orch init") from exc
    if not lines or lines[0] != "\t".join(fields):
        raise StoreError(f"{path.name} has an invalid header")
    result = []
    for line in lines[1:]:
        if not line:
            continue
        values = line.split("\t")
        if len(values) != len(fields):
            raise StoreError(f"{path.name} has a malformed row")
        result.append(dict(zip(fields, values)))
    keys = (("id",) if fields == UNIT_FIELDS else ("event_id",) if fields in (LEDGER_FIELDS, PREVIOUS_LEDGER_FIELDS)
            else ("pr", "sha"))
    if len({tuple(row[key] for key in keys) for row in result}) != len(result):
        raise StoreError(f"{path.name} has duplicate keys")
    if fields in (LEDGER_FIELDS, PREVIOUS_LEDGER_FIELDS, LEGACY_LEDGER_FIELDS) and any(row["verdict"] not in VERDICTS for row in result):
        raise StoreError("ledger.tsv has an invalid verdict")
    return result


def event_identity(row):
    fields = [field for field in LEDGER_FIELDS if field not in ("event_id", "ts")]
    if not row.get("review_claim"):
        fields.remove("review_claim")
    if row.get("reviewer_id"):
        fields.remove("evidence")
    data = {field: row[field] for field in fields}
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def read_ledger(store):
    path = store / "ledger.tsv"
    try:
        header = path.open(encoding="utf-8")
        with header:
            fields = tuple(header.readline().rstrip("\r\n").split("\t"))
    except OSError as exc:
        raise StoreError(f"cannot read ledger.tsv: {exc}") from exc
    if fields not in (LEGACY_LEDGER_FIELDS, PREVIOUS_LEDGER_FIELDS, LEDGER_FIELDS):
        raise StoreError("ledger.tsv has an invalid header")
    rows = read_table(path, fields)
    if fields == LEGACY_LEDGER_FIELDS:
        for row in rows:
            row.update(dict.fromkeys(LEDGER_FIELDS[len(LEGACY_LEDGER_FIELDS):], ""))
            row["event_id"] = event_identity(row)
    elif fields == PREVIOUS_LEDGER_FIELDS:
        for row in rows:
            row["review_claim"] = ""
    if any(row["event_id"] != event_identity(row) for row in rows):
        raise StoreError("ledger.tsv has a damaged event identity")
    return rows


def write_table(path, fields, rows):
    lines = ["\t".join(fields)]
    lines.extend("\t".join(cell(row[field]) for field in fields) for row in rows)
    atomic_write(path, "\n".join(lines) + "\n")


def counts(rows, field):
    result = {}
    for row in rows:
        value = row[field]
        result[value] = result.get(value, 0) + 1
    return dict(sorted(result.items()))


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise StoreError(f"cannot read {path.name}: {exc}") from exc


def frontier(store):
    value = read_json(store / "frontier.json")
    if value == {}:
        return {"generation": 0, "prs": [], "lowestUnmerged": None}
    if not isinstance(value, dict) or type(value.get("generation")) is not int or value["generation"] < 0:
        raise StoreError("frontier.json has an invalid generation")
    rows = value.get("prs")
    if not isinstance(rows, list):
        raise StoreError("frontier.json has invalid PR rows")
    for row in rows:
        if (not isinstance(row, dict) or type(row.get("pr")) is not int or row["pr"] < 1
                or not isinstance(row.get("branches"), str) or not row["branches"]
                or not isinstance(row.get("sha"), str) or not row["sha"]
                or row.get("state") not in ("OPEN", "MERGED", "CLOSED")):
            raise StoreError("frontier.json has an invalid PR row")
    if len({row["pr"] for row in rows}) != len(rows):
        raise StoreError("frontier.json has duplicate PRs")
    lowest = next((row["pr"] for row in rows if row["state"] != "MERGED"), None)
    if value.get("lowestUnmerged") != lowest:
        raise StoreError("frontier.json has an inconsistent lowest unmerged PR")
    return value


_forge_deadline = ContextVar("forge_deadline", default=None)


@contextmanager
def forge_deadline(deadline):
    token = _forge_deadline.set(deadline)
    try:
        yield
    finally:
        _forge_deadline.reset(token)


def gh_json(arguments, repo):
    deadline = _forge_deadline.get()
    timeout = 60 if deadline is None else min(60, deadline - time.monotonic())
    if timeout <= 0:
        raise ForgeReadError("forge read deadline exceeded")
    try:
        result = subprocess.run(["gh", *arguments], cwd=repo, capture_output=True,
                                text=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ForgeReadError(f"gh read failed: {exc}") from exc
    if result.returncode:
        error = result.stderr.strip()
        if "HTTP 404" in error:
            raise ForgeNotFound(f"gh read failed: {error}")
        raise ForgeReadError(f"gh read failed: {error}")
    try:
        return json.loads(result.stdout)
    except ValueError as exc:
        raise ForgeReadError("gh returned invalid JSON") from exc


def resolve_frontier(repo, expected):
    metadata = gh_json(["repo", "view", "--json", "nameWithOwner,defaultBranchRef"], repo)
    if (not isinstance(metadata, dict) or not isinstance(metadata.get("nameWithOwner"), str)
            or not re.fullmatch(r"[^/\s]+/[^/\s]+", metadata["nameWithOwner"])
            or not isinstance(metadata.get("defaultBranchRef"), dict)
            or not isinstance(metadata["defaultBranchRef"].get("name"), str)
            or not metadata["defaultBranchRef"]["name"]):
        raise StoreError("gh returned invalid repository metadata")
    trunk = metadata["defaultBranchRef"]["name"]
    fields = "number,headRefName,baseRefName,headRefOid,state,isCrossRepository"

    def snapshot():
        rows = []
        for pr in expected:
            row = gh_json(["pr", "view", str(pr), "--repo", metadata["nameWithOwner"],
                           "--json", fields], repo)
            if (not isinstance(row, dict) or type(row.get("number")) is not int or row["number"] != pr
                    or row.get("state") not in ("OPEN", "MERGED", "CLOSED")
                    or not isinstance(row.get("headRefName"), str) or not row["headRefName"]
                    or not isinstance(row.get("baseRefName"), str) or not row["baseRefName"]
                    or not isinstance(row.get("headRefOid"), str)
                    or not re.fullmatch(r"[0-9a-fA-F]{40}|[0-9a-fA-F]{64}", row["headRefOid"])
                    or type(row.get("isCrossRepository")) is not bool):
                raise StoreError(f"gh returned invalid metadata for PR {pr}")
            if row["isCrossRepository"]:
                raise StoreError(f"PR {pr} is from a fork; a same-repository chain is required")
            rows.append({key: row[key] for key in fields.split(",")})
        return rows

    rows = snapshot()
    if snapshot() != rows:
        raise StoreError("PR heads or topology changed during discovery; refresh the frontier")
    seen_open = False
    merged_branches = set()
    active = []
    for row in rows:
        if row["state"] == "CLOSED":
            raise StoreError(f"PR {row['number']} closed without merging; reconcile the scope")
        if row["state"] == "MERGED":
            if seen_open:
                raise StoreError("merged PRs must form the historical prefix of the chain")
            merged_branches.add(row["headRefName"])
        else:
            seen_open = True
            active.append(row)
    by_branch = {row["headRefName"]: row for row in active}
    if len(by_branch) != len(active):
        raise StoreError("multiple open PRs share a head branch")
    roots = [row for row in active if row["baseRefName"] not in by_branch]
    children = {}
    for row in active:
        parent = row["baseRefName"]
        if parent in by_branch:
            children.setdefault(parent, []).append(row)
    if active:
        if len(roots) != 1 or any(len(group) != 1 for group in children.values()):
            raise StoreError("PR scope is not one linear chain; split stacks or repair topology")
        root = roots[0]
        if root["baseRefName"] not in {trunk, *merged_branches}:
            raise StoreError("stack root targets a branch outside the declared scope")
        ordered = []
        current = root
        while current is not None:
            if current["number"] in ordered:
                raise StoreError("PR chain contains a cycle")
            ordered.append(current["number"])
            current = next(iter(children.get(current["headRefName"], [])), None)
        if ordered != [row["number"] for row in active]:
            raise StoreError("frontier pin mismatch or disconnected PRs; use bottom-up order")
    return {"repository": metadata["nameWithOwner"], "trunk": trunk,
            "prs": [{"pr": row["number"], "branches": row["headRefName"],
                     "sha": row["headRefOid"], "state": row["state"], "base": row["baseRefName"]}
                    for row in rows]}


@contextmanager
def locked(store):
    store.mkdir(parents=True, exist_ok=True)
    with (store / ".orch.lock").open("a+b") as stream:
        try:
            if os.name == "nt":
                import msvcrt
                stream.seek(0)
                if not stream.read(1):
                    stream.write(b" ")
                    stream.flush()
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise StoreError("store lock is held by another writer; retry after it exits") from exc
        try:
            yield
        finally:
            if os.name == "nt":
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def read_gates(store):
    text = (store / "gates.md").read_text(encoding="utf-8").strip()
    if not text:
        return []
    if not text.startswith("# Gates\n\n## "):
        raise StoreError("gates.md has an invalid heading")
    rows = []
    for block in text[len("# Gates\n\n## "):].split("\n\n## "):
        lines = [line for line in block.splitlines() if line]
        row = {"id": lines[0]}
        for line in lines[1:]:
            match = re.fullmatch(r"- ([^:]+): (.*)", line)
            if not match:
                raise StoreError("gates.md has a malformed gate")
            row[match[1]] = match[2]
        if (not all(key in row for key in ("Status", "Question", "Options", "Default"))
                or row["Status"] not in ("open", "resolved")
                or (row["Status"] == "resolved" and "Answer" not in row)):
            raise StoreError("gates.md has a malformed gate")
        rows.append(row)
    if len({row["id"] for row in rows}) != len(rows):
        raise StoreError("gates.md has duplicate gate IDs")
    return rows


def save_gates(store, rows):
    blocks = []
    for row in rows:
        keys = ["Status", "Question", "Options", "Default"]
        if "Unit" in row:
            keys.append("Unit")
        if row["Status"] == "resolved":
            keys.append("Answer")
        blocks.append(f"## {row['id']}\n\n" + "\n".join(f"- {key}: {row[key]}" for key in keys))
    atomic_write(store / "gates.md", "# Gates\n\n" + "\n\n".join(blocks) + "\n")


def standing(store):
    rows = []
    for line in (store / "preferences.md").read_text(encoding="utf-8").splitlines():
        if not line:
            continue
        match = re.fullmatch(r"([1-9]\d*)\. (.+)", line)
        if not match or int(match[1]) != len(rows) + 1:
            raise StoreError("preferences.md has malformed numbering")
        rows.append({"number": int(match[1]), "line": match[2]})
    return rows


def pointers(directory):
    result = []
    for path in sorted(directory.glob("*.tsv")):
        values = path.read_text(encoding="utf-8").removesuffix("\n").split("\t")
        if len(values) != 5 or any("\n" in value or "\r" in value for value in values):
            raise StoreError(f"inbox pointer {path.name} is malformed")
        result.append(dict(zip(POINTER_FIELDS, values)))
    return result


def markdown_table(fields, rows):
    def escape(value):
        return str(value).replace("\\", "\\\\").replace("|", "\\|")
    lines = ["| " + " | ".join(fields) + " |", "| " + " | ".join("---" for _ in fields) + " |"]
    lines.extend("| " + " | ".join(escape(row.get(field, "")) for field in fields) + " |" for row in rows)
    return "\n".join(lines) if rows else "(none)"


def changes(previous, current):
    if previous is None:
        return "first render"
    if not isinstance(previous, dict):
        return "first render"
    result = []
    for field, label in (("unitStates", "units"), ("ledgerVerdicts", "ledger")):
        before = previous.get(field)
        if not isinstance(before, dict):
            return "first render"
        after = current[field]
        for key in sorted(before.keys() | after.keys()):
            old, new = before.get(key, 0), after.get(key, 0)
            if old != new:
                result.append(f"{label} {key} {old}->{new}")
    if previous.get("frontierGeneration") != current["frontierGeneration"]:
        result.append(f"frontier generation {previous.get('frontierGeneration')}->{current['frontierGeneration']}")
    if previous.get("openGateIds") != current["openGateIds"]:
        result.append(f"open gates: {','.join(current['openGateIds']) or 'none'}")
    return "; ".join(result) or "no derived changes"


def render_status(store):
    units = read_table(store / "units.tsv", UNIT_FIELDS)
    ledger = read_ledger(store)
    current = frontier(store)
    gates = read_gates(store)
    summary = {"unitStates": counts(units, "state"), "ledgerVerdicts": counts(ledger, "verdict"),
               "frontierGeneration": current["generation"],
               "openGateIds": sorted(row["id"] for row in gates if row["Status"] == "open")}
    path = store / "status.md"
    previous = None
    if path.exists():
        match = re.search(r"<!-- orch-summary (.+) -->", path.read_text(encoding="utf-8"))
        if match:
            try:
                previous = json.loads(match[1])
            except ValueError:
                pass
    changed = changes(previous, summary)
    sections = [("Units", UNIT_FIELDS, units), ("Verification ledger", LEDGER_FIELDS, ledger),
                ("Frontier", ("pr", "branches", "sha", "state"), current["prs"]),
                ("Gates", ("id", "Status", "Question", "Options", "Default", "Answer", "Unit"), gates)]
    text = f"# Orchestrate status\n\nGenerated: {now()}\n\n"
    text += "\n\n".join(f"## {name}\n\n{markdown_table(fields, rows)}" for name, fields, rows in sections)
    text += f"\n\n<!-- orch-summary {json.dumps(summary)} -->\n"
    atomic_write(path, text)
    return {"units": units, "ledger": ledger, "frontier": current, "gates": gates,
            "summary": summary, "changed": changed}


def oid(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", value) is not None


def author_policy(values):
    result = {}
    for value in values or []:
        match = re.fullmatch(r"([1-9]\d*)=([1-9]\d*)", value)
        if not match:
            raise StoreError("--author must be PR=GitHub-user-ID")
        result.setdefault(int(match[1]), set()).add(int(match[2]))
    return result


def evidence_digest(store, name):
    path = Path(name)
    if not path.is_absolute():
        path = store / path
    if not path.is_file():
        raise StoreError("evidence file is missing or is not a regular file")
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


def unique_json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise StoreError(f"duplicate JSON key in review attestation: {key}")
        result[key] = value
    return result


def same_repository(left, right):
    return isinstance(left, str) and isinstance(right, str) and left.casefold() == right.casefold()


def pull_identity(repo_path, repository, pr, head, base, authors):
    if (not isinstance(repository, str) or not re.fullmatch(r"[\w.-]+/[\w.-]+", repository)
            or type(pr) is not int or pr < 1 or not oid(head) or not oid(base) or not authors
            or any(type(author) is not int or author < 1 for author in authors)):
        raise PatchIdentityError("trusted verification requires repository, full head/base SHAs and author IDs")
    try:
        row = gh_json(["api", f"repos/{repository}/pulls/{pr}"], repo_path)
    except StoreError as exc:
        raise PatchIdentityError(f"forge PR identity unavailable: {exc}") from exc
    try:
        identity = (row["number"], row["state"], row["head"]["sha"], row["base"]["sha"],
                    row["base"]["repo"]["full_name"], row["user"]["id"])
    except (KeyError, TypeError) as exc:
        raise PatchIdentityError("forge returned incomplete PR identity") from exc
    number, state, actual_head, actual_base, actual_repo, author = identity
    if (type(number) is not int or number != pr or state != "open" or actual_head != head
            or actual_base != base or not isinstance(actual_repo, str)
            or not same_repository(actual_repo, repository) or type(author) is not int
            or author < 1 or author not in authors):
        raise PatchIdentityError("forge PR identity, base or author differs from the requested scope")
    return number, state, actual_head, actual_base, actual_repo.casefold(), author


def read_review_claim(repo_path, repository, pr, head, base, authors, trusted, review_id, verdict=None):
    if not repo_path or not Path(repo_path).is_dir() or not trusted or not authors:
        raise StoreError("trusted verification requires a repository path, reviewer allowlist and author IDs")
    before = pull_identity(repo_path, repository, pr, head, base, authors)
    review = gh_json(["api", f"repos/{repository}/pulls/{pr}/reviews/{review_id}"], repo_path)
    after = pull_identity(repo_path, repository, pr, head, base, authors)
    if before != after:
        raise PatchIdentityError("PR identity changed during review verification")
    try:
        reviewer = review["user"]["id"]
        login = review["user"]["login"]
        if type(review["id"]) is not int or review["id"] != review_id or type(reviewer) is not int or reviewer < 1:
            raise StoreError("forge returned an incomplete review identity")
        if reviewer not in trusted or reviewer in authors:
            raise UntrustedReview("review author is outside the independent reviewer policy")
        if oid(review.get("commit_id")) and review["commit_id"] != head:
            raise UntrustedReview("review belongs to a different head")
        body = review["body"]
        marker = "<!-- harness-verdict-v1 -->\n"
        if body is None or isinstance(body, str) and not body.startswith(marker):
            raise UntrustedReview("review lacks the Harness verdict attestation")
        if not isinstance(body, str):
            raise StoreError("forge returned an incomplete review body")
        submitted = datetime.fromisoformat(review["submitted_at"].replace("Z", "+00:00"))
        claim = json.loads(body[len(marker):], object_pairs_hook=unique_json_object)
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise StoreError("forge returned a malformed review attestation") from exc
    shape(claim, {"schema_version", "repository", "pr", "head", "base", "authors", "verdict",
                  "evidence_sha256", "supersedes"}, "review attestation")
    actual_verdict = claim["verdict"]
    states = {"live-ui-verified": "APPROVED", "unit-test-verified": "APPROVED",
              "verifier-failed": "CHANGES_REQUESTED", "verifier-blocked": "COMMENTED",
              "type-check-only": "COMMENTED"}
    if not isinstance(actual_verdict, str) or actual_verdict not in states:
        raise StoreError("review attestation has an invalid verdict")
    if (type(claim["schema_version"]) is int and claim["schema_version"] == 1
            and type(claim["pr"]) is int and claim["pr"] > 0 and isinstance(claim["repository"], str)
            and re.fullmatch(r"[\w.-]+/[\w.-]+", claim["repository"]) and oid(claim["head"]) and oid(claim["base"])
            and (claim["pr"] != pr or not same_repository(claim["repository"], repository)
                 or claim["head"] != head or claim["base"] != base)):
        raise UntrustedReview("review attestation belongs to a different patch")
    if (review.get("commit_id") != head or review.get("state") != states[actual_verdict]
            or not isinstance(login, str) or not login
            or submitted.utcoffset() is None or submitted.timestamp() > time.time()):
        raise StoreError("review identity, independence, state or submission time is invalid")
    digest = claim["evidence_sha256"]
    if (type(claim["schema_version"]) is not int or claim["schema_version"] != 1
            or type(claim["pr"]) is not int or claim["pr"] != pr or not same_repository(claim["repository"], repository)
            or claim["head"] != head or claim["base"] != base or not isinstance(claim["authors"], list)
            or any(type(author) is not int for author in claim["authors"]) or claim["authors"] != sorted(authors)
            or (verdict is not None and actual_verdict != verdict) or not isinstance(digest, str)
            or not re.fullmatch(r"[0-9a-f]{64}", digest)):
        raise StoreError("review attestation does not match the patch, authors, verdict or evidence")
    refs = claim["supersedes"]
    if (not isinstance(refs, list) or any(not isinstance(ref, str) or not re.fullmatch(r"[0-9a-f]{64}", ref)
                                          for ref in refs) or len(set(refs)) != len(refs)):
        raise StoreError("review attestation has invalid supersession references")
    return {"verdict": actual_verdict, "reviewer_id": str(reviewer), "verifier": login, "evidence_sha256": digest,
            "supersedes": json.dumps(sorted(refs), separators=(",", ":")), "submitted": submitted.timestamp()}


def read_attestation(store, repo_path, repository, pr, head, base, authors, trusted, review_id, evidence, verdict):
    claim = read_review_claim(repo_path, repository, pr, head, base, authors, trusted, review_id, verdict)
    if claim["evidence_sha256"] != evidence_digest(store, evidence):
        raise StoreError("review evidence differs from the authenticated digest")
    return claim


def ledger_decision(store, repository, pr, head, base, trusted_reviewers, repo_path, authors):
    rows = [row for row in read_ledger(store) if row["pr"] == str(pr) and row["sha"] == head]
    result = {"pr": str(pr), "sha": head, "verdict": "NOT-VERIFIED", "status": "HOLD",
              "events": rows, "reasons": [], "current_head_ledger": None, "reconciliation_required": False}
    if not repository or not base or not trusted_reviewers or not authors or not repo_path:
        result["reasons"].append("trusted reviewer policy, patch identity and author IDs are required")
        return result
    candidates = [row for row in rows if same_repository(row["repository"], repository) and row["base"] == base
                  and row["reviewer_id"] and row["review_id"]]
    valid = {}
    for row in candidates:
        try:
            if row["authors"] != json.dumps(sorted(authors), separators=(",", ":")):
                raise StoreError("author policy differs from the attestation")
            attestation = read_attestation(store, repo_path, row["repository"], pr, head, base, authors,
                                           trusted_reviewers, int(row["review_id"]), row["evidence"], row["verdict"])
            if any(attestation[field] != row[field] for field in ("reviewer_id", "verifier", "evidence_sha256", "supersedes")):
                raise StoreError("stored review differs from authenticated forge evidence")
            valid[row["event_id"]] = (row, attestation["submitted"])
        except (StoreError, OSError, ValueError, TypeError) as exc:
            result["reasons"].append(f"event {row['event_id']}: {exc}")
    verified_reviews = {
        row["review_id"]: {"verdict": row["verdict"], "reviewer_id": row["reviewer_id"], "verifier": row["verifier"],
                           "evidence_sha256": row["evidence_sha256"], "supersedes": row["supersedes"], "submitted": submitted}
        for row, submitted in valid.values()}
    for row in rows:
        if (not same_repository(row["repository"], repository) or row["base"] != base or row["reviewer_id"]
                or not row["review_id"]):
            continue
        try:
            saved_claim = json.loads(row["review_claim"]) if row["review_claim"] else None
            if saved_claim and saved_claim not in ({"unverified": True}, {"not_found": True}, {"untrusted": True}) and row["authors"] != json.dumps(sorted(authors), separators=(",", ":")):
                raise PatchIdentityError("recorded review author policy differs from the current policy")
            claim = read_review_claim(repo_path, repository, pr, head, base, authors, trusted_reviewers,
                                      int(row["review_id"]))
            if saved_claim and saved_claim not in ({"unverified": True}, {"not_found": True}, {"untrusted": True}) and claim != saved_claim:
                raise PatchIdentityError("authenticated review changed since recording")
        except (ForgeReadError, PatchIdentityError) as exc:
            result["reasons"].append(f"event {row['event_id']}: cannot reconcile review: {exc}")
        except (StoreError, OSError, ValueError, TypeError) as exc:
            if not ((row["review_claim"] == '{"not_found":true}' and isinstance(exc, ForgeNotFound)) or
                    (row["review_claim"] == '{"untrusted":true}' and isinstance(exc, UntrustedReview))):
                result["reasons"].append(f"event {row['event_id']}: recorded review cannot be revalidated: {exc}")
        else:
            if verified_reviews.get(row["review_id"]) != claim:
                result["reasons"].append(f"event {row['event_id']}: authenticated review requires a verified ledger receipt")
    if result["reasons"]:
        result["reconciliation_required"] = True
        return result
    superseded = set()
    for event_id, (row, submitted) in valid.items():
        for prior in json.loads(row["supersedes"]):
            if prior not in valid or prior == event_id or valid[prior][1] >= submitted or valid[prior][0]["review_id"] == row["review_id"]:
                result["reasons"].append(f"event {event_id} has an unverified or non-earlier supersession")
            else:
                superseded.add(prior)
    if result["reasons"]:
        result["reconciliation_required"] = True
        return result
    remaining = [row for event_id, (row, _) in valid.items() if event_id not in superseded]
    verdicts = {row["verdict"] for row in remaining}
    if not remaining:
        result["reasons"].append("no authenticated independent verdict for this patch")
    elif len(verdicts) != 1:
        result["verdict"] = "RECONCILE"
        result["reconciliation_required"] = True
        result["reasons"].append("conflicting independent verdicts require an explicit later recheck")
    else:
        verdict = next(iter(verdicts))
        result.update(verdict=verdict, current_head_ledger=remaining[-1])
        result["status"] = "PASS" if verdict in ("live-ui-verified", "unit-test-verified") else "FAIL" if verdict == "verifier-failed" else "HOLD"
    return result


def operate(args, store):
    if args.command == "init":
        for name, text in (("units.tsv", "\t".join(UNIT_FIELDS) + "\n"),
                           ("ledger.tsv", "\t".join(LEDGER_FIELDS) + "\n"),
                           ("gates.md", ""), ("preferences.md", ""), ("frontier.json", "{}\n")):
            if not (store / name).exists():
                atomic_write(store / name, text)
        (store / "inbox").mkdir(exist_ok=True)
        (store / "inbox-claimed").mkdir(exist_ok=True)
        return {"store": str(store)}
    if not (store / "units.tsv").exists():
        raise StoreError(f"store is not initialized at {store}; run orch init")
    if args.command == "unit":
        rows = read_table(store / "units.tsv", UNIT_FIELDS)
        if args.action in ("add", "set", "get"):
            unit_id = required(args.id, "unit id")
            row = next((row for row in rows if row["id"] == unit_id), None)
            if args.action == "add":
                if row is not None:
                    raise StoreError(f"unit {unit_id} already exists")
                row = dict.fromkeys(UNIT_FIELDS, "")
                row.update(id=unit_id, track=required(args.track, "track"), state="pending",
                           brief=cell(args.brief or ""))
                rows.append(row)
            elif row is None:
                raise Missing(f"unit {unit_id} not found")
            if args.action == "set":
                if args.state not in UNIT_STATES:
                    raise StoreError(f"unknown unit state {args.state!r}; use a documented state")
                for key in ("state", "branch", "pr", "sha"):
                    value = getattr(args, key)
                    if value is not None:
                        row[key] = required(value, key)
            if args.action != "get":
                write_table(store / "units.tsv", UNIT_FIELDS, rows)
            return row
        if args.action == "counts":
            return counts(rows, "state")
        return [row for row in rows if (args.state is None or row["state"] == cell(args.state))
                and (args.track is None or row["track"] == cell(args.track))]
    if args.command == "ledger":
        rows = read_ledger(store)
        if args.action == "summary":
            return counts(rows, "verdict")
        sha = required(args.sha, "SHA")
        authors = author_policy(args.author).get(args.pr, set())
        trusted = set(args.trusted_reviewer or [])
        if args.action == "check":
            return ledger_decision(store, args.repository, args.pr, sha, args.base, trusted, args.repo, authors)
        value = {"pr": str(args.pr), "sha": sha, "verdict": args.verdict,
                 "evidence": required(args.evidence, "evidence"), "verifier": cell(args.verifier or ""), "ts": now(),
                 "repository": cell(args.repository or ""), "base": cell(args.base or ""), "review_id": str(args.review_id or ""),
                 "reviewer_id": "", "authors": json.dumps(sorted(authors), separators=(",", ":")),
                 "evidence_sha256": "", "supersedes": "[]", "review_claim": ""}
        reason = "no authenticated review supplied"
        if args.review_id:
            try:
                attestation = read_review_claim(args.repo, args.repository, args.pr, sha, args.base, authors,
                                               trusted, args.review_id)
                value["review_claim"] = json.dumps(attestation, sort_keys=True, separators=(",", ":"))
                if attestation["verdict"] != args.verdict:
                    raise StoreError("reported verdict differs from the authenticated review")
                if attestation["evidence_sha256"] != evidence_digest(store, value["evidence"]):
                    raise StoreError("review evidence differs from the authenticated digest")
                for field in ("reviewer_id", "verifier", "evidence_sha256", "supersedes"):
                    value[field] = attestation[field]
                value["review_claim"] = ""
                reason = None
            except (ForgeReadError, PatchIdentityError) as exc:
                value["review_claim"] = '{"unverified":true}'
                reason = str(exc)
            except (StoreError, OSError, ValueError, TypeError) as exc:
                if not value["review_claim"]:
                    value["review_claim"] = ('{"untrusted":true}' if isinstance(exc, UntrustedReview) else
                                             '{"not_found":true}' if isinstance(exc, ForgeNotFound) else '{"unverified":true}')
                reason = str(exc)
        value["event_id"] = event_identity(value)
        existing = next((row for row in rows if row["event_id"] == value["event_id"] or (
            same_repository(row["repository"], value["repository"]) and row["event_id"] == event_identity(
                {**value, "repository": row["repository"]}))), None)
        if existing is None:
            rows.append(value)
            write_table(store / "ledger.tsv", LEDGER_FIELDS, rows)
        else:
            value = existing
        return {**value, "authority": "authenticated-review" if reason is None else "informational", "reason": reason}
    if args.command == "inbox":
        inbox, claimed = store / "inbox", store / "inbox-claimed"
        inbox.mkdir(exist_ok=True)
        claimed.mkdir(exist_ok=True)
        batches = sorted(path for path in claimed.iterdir() if path.is_dir())
        if any(not re.fullmatch(r"[0-9a-f]{32}", path.name) for path in batches):
            raise StoreError("inbox-claimed contains an invalid batch directory")
        if args.action == "push":
            row = {"ts": now(), "agent": required(args.agent, "agent"), "unit": required(args.unit, "unit"),
                   "status": required(args.status, "status"), "report": cell(args.report or "")}
            filename = uuid4().hex + ".tsv"
            atomic_write(inbox / filename, "\t".join(cell(row[key]) for key in POINTER_FIELDS) + "\n")
            return {"pointer": row, "filename": filename}
        if args.action == "ack":
            if not re.fullmatch(r"[0-9a-f]{32}", args.batch):
                raise StoreError("invalid inbox batch ID")
            batch = claimed / args.batch
            if batch.exists():
                shutil.rmtree(batch)
            return {"batch": args.batch, "acknowledged": True}
        if args.action == "drain" and not args.peek:
            if len(batches) > 1:
                raise StoreError("multiple unacknowledged batches; reconcile them before draining")
            if batches:
                return {"batch": batches[0].name, "pointers": pointers(batches[0])}
            pending = pointers(inbox)
            if not pending:
                return {"batch": None, "pointers": []}
            batch = uuid4().hex
            os.replace(inbox, claimed / batch)
            inbox.mkdir()
            return {"batch": batch, "pointers": pending}
        pending = [row for directory in batches + [inbox] for row in pointers(directory)]
        return len(pending) if args.action == "count" else pending
    if args.command == "gate":
        rows = read_gates(store)
        if args.action == "list":
            return [row for row in rows if row["Status"] == "open"]
        gate_id = required(args.id, "gate id")
        if "## " in gate_id:
            raise StoreError("gate ID cannot contain a heading delimiter")
        row = next((row for row in rows if row["id"] == gate_id), None)
        if args.action == "park":
            value = {"id": gate_id, "Status": "open", "Question": required(args.question, "question"),
                     "Options": required(args.options, "options"), "Default": required(args.default, "default")}
            if args.unit is not None:
                unit_id = required(args.unit, "unit id")
                if not any(unit["id"] == unit_id for unit in read_table(store / "units.tsv", UNIT_FIELDS)):
                    raise Missing(f"unit {unit_id} not found")
                value["Unit"] = unit_id
            if row is not None:
                rows.remove(row)
            rows.append(value)
            row = value
        else:
            if row is None:
                raise Missing(f"gate {gate_id} not found")
            row.update(Status="resolved", Answer=required(args.answer, "answer"))
        save_gates(store, rows)
        return row
    if args.command == "standing":
        rows = standing(store)
        if args.action == "show":
            return rows
        row = {"number": len(rows) + 1, "line": required(args.line, "standing order")}
        rows.append(row)
        atomic_write(store / "preferences.md", "".join(f"{row['number']}. {row['line']}\n" for row in rows))
        return row
    if args.command == "frontier":
        old = frontier(store)
        if args.action == "show":
            return old
        repo_arg = args.repo or os.environ.get("ORCH_REPO")
        if not repo_arg or not Path(repo_arg).is_dir():
            raise StoreError("set --repo <existing repository dir> or ORCH_REPO")
        expected = args.prs if args.prs is not None else [row["pr"] for row in old["prs"]]
        if not expected:
            raise StoreError("set --prs <bottom-up PR list> to declare the stack scope")
        discovered = resolve_frontier(Path(repo_arg).resolve(), expected)
        if old.get("repository") and not same_repository(old["repository"], discovered["repository"]):
            raise StoreError("repository does not match the saved frontier; use the correct store")
        rows = discovered["prs"]
        value = {**discovered, "generation": old["generation"] + 1,
                 "lowestUnmerged": next((row["pr"] for row in rows if row["state"] != "MERGED"), None)}
        atomic_write(store / "frontier.json", json.dumps(value, indent=2) + "\n")
        return value
    return render_status(store)


def positive_integer(value):
    if not re.fullmatch(r"[1-9]\d*", value):
        raise argparse.ArgumentTypeError("must be a positive integer")
    return int(value)


def pr_list(value):
    parts = [positive_integer(part) for part in value.split(",")]
    if len(set(parts)) != len(parts):
        raise argparse.ArgumentTypeError("--prs must not contain duplicates")
    return parts


RECOVERY_FIELDS = {"schema_version", "program", "repository", "authorization", "units"}
RECOVERY_UNIT_FIELDS = {"id", "owner_id", "work_scope", "brief", "findings", "evidence", "next_actions"}
TERMINAL_OWNERS = {"completed", "failed", "cancelled", "stopped"}
ACTIVE_OWNERS = {"running", "waiting", "needs-input"}


def shape(value, fields, label):
    if not isinstance(value, dict) or set(value) != set(fields):
        raise StoreError(f"{label} requires exactly {', '.join(sorted(fields))}")


def text_value(value, label):
    if not isinstance(value, str) or not value.strip():
        raise StoreError(f"{label} must be a nonempty string")


def string_list(value, label, nonempty=False):
    if not isinstance(value, list) or (nonempty and not value):
        raise StoreError(f"{label} must be {'a nonempty' if nonempty else 'a'} string list")
    for item in value:
        text_value(item, label)


def writable_scopes(units, snapshot):
    scopes = {unit["id"]: {cell(resource) for resource in unit["work_scope"]} for unit in units}
    if scopes.keys() != {row["id"] for row in snapshot["units"]}:
        raise StoreError("saved checkpoint unit metadata differs from its queue snapshot")
    for row in snapshot["units"]:
        if row["branch"]:
            scopes[row["id"]].add(row["branch"])
    return scopes


def pending_action_scopes(units, scopes, previous, kind):
    reservations = {}
    for unit in units:
        unit_id = unit["id"]
        prior = previous.get(unit_id, {})
        actions = {action["id"]: sorted(scopes[unit_id].union(prior.get(action["id"], [])))
                   for action in unit["next_actions"] if action["kind"] == kind and action["status"] == "pending"}
        if actions:
            reservations[unit_id] = actions
    return reservations


def owner_scope_history(units, scopes, previous):
    owners = {owner: set(resources) for owner, resources in previous.items()}
    for unit in units:
        owners.setdefault(unit["owner_id"], set()).update(scopes[unit["id"]])
    return owners


def recovery_metadata(value):
    shape(value, RECOVERY_FIELDS, "checkpoint input")
    if type(value["schema_version"]) is not int or value["schema_version"] != 1:
        raise StoreError("checkpoint schema_version must be 1")
    for field in ("program", "authorization"):
        text_value(value[field], field)
    shape(value["repository"], {"name", "path"}, "repository")
    for field in ("name", "path"):
        text_value(value["repository"][field], f"repository.{field}")
    if not re.fullmatch(r"[^/\s]+/[^/\s]+", value["repository"]["name"]):
        raise StoreError("repository.name must be owner/repository")
    if not Path(value["repository"]["path"]).is_absolute():
        raise StoreError("repository.path must be an absolute directory path")
    if not isinstance(value["units"], list):
        raise StoreError("units must be a list")
    seen = set()
    for unit in value["units"]:
        shape(unit, RECOVERY_UNIT_FIELDS | ({"resolved_findings"} if isinstance(unit, dict) and "resolved_findings" in unit else set()), "recovery unit")
        unit.setdefault("resolved_findings", [])
        for field in ("id", "owner_id", "brief"):
            text_value(unit[field], f"unit.{field}")
        if unit["id"] in seen:
            raise StoreError("checkpoint has duplicate unit IDs")
        seen.add(unit["id"])
        for field in ("work_scope", "findings", "evidence"):
            string_list(unit[field], f"unit.{field}", nonempty=field == "work_scope")
        string_list(unit["resolved_findings"], "unit.resolved_findings")
        if set(unit["findings"]) & set(unit["resolved_findings"]):
            raise StoreError("unit findings cannot also be explicitly resolved")
        if not isinstance(unit["next_actions"], list):
            raise StoreError("unit.next_actions must be a list")
        action_ids = set()
        for action in unit["next_actions"]:
            shape(action, {"id", "kind", "status", "receipt"}, "next action")
            text_value(action["id"], "action.id")
            if action["id"] in action_ids:
                raise StoreError("unit has duplicate action IDs")
            action_ids.add(action["id"])
            if action["kind"] not in ("local", "dispatch", "external"):
                raise StoreError("action.kind must be local, dispatch, or external")
            if action["status"] not in ("planned", "pending", "completed"):
                raise StoreError("action.status must be planned, pending, or completed")
            if action["receipt"] is not None:
                text_value(action["receipt"], "action.receipt")
            if action["status"] == "completed" and action["receipt"] is None:
                raise StoreError("completed action requires a durable receipt")
    return value


def recovery_snapshot(store):
    inbox = {}
    for name in ("inbox", "inbox-claimed"):
        directory = store / name
        if directory.exists() and not directory.is_dir():
            raise StoreError(f"{name} must be a directory")
        inbox[name] = {"present": directory.is_dir(), "pointers": [], "batches": []}
        if name == "inbox":
            directories = [(None, directory)] if directory.is_dir() else []
        else:
            directories = []
            for batch in sorted(directory.iterdir()) if directory.is_dir() else []:
                if not batch.is_dir() or not re.fullmatch(r"[0-9a-f]{32}", batch.name):
                    raise StoreError("inbox-claimed contains an invalid batch directory")
                directories.append((batch.name, batch))
                inbox[name]["batches"].append(batch.name)
        for batch, target in directories:
            for path, pointer in zip(sorted(target.glob("*.tsv")), pointers(target)):
                inbox[name]["pointers"].append({"filename": path.name, "batch": batch, **pointer})
    return {"units": read_table(store / "units.tsv", UNIT_FIELDS),
            "ledger": read_ledger(store), "frontier": frontier(store),
            "gates": read_gates(store), "standing": standing(store), "inbox": inbox}


def stable_snapshot(store):
    snapshot = recovery_snapshot(store)
    if recovery_snapshot(store) != snapshot:
        raise StoreError("store changed during recovery read; retry after writers settle")
    return snapshot


def validate_saved_snapshot(value):
    shape(value, {"units", "ledger", "frontier", "gates", "standing", "inbox"}, "checkpoint snapshot")
    for field, fields in (("units", UNIT_FIELDS), ("ledger", LEDGER_FIELDS)):
        if not isinstance(value[field], list):
            raise StoreError(f"checkpoint snapshot.{field} must be a list")
        keys = []
        for row in value[field]:
            if field == "ledger" and isinstance(row, dict) and set(row) in (set(LEGACY_LEDGER_FIELDS), set(PREVIOUS_LEDGER_FIELDS)):
                shape(row, tuple(row), f"checkpoint snapshot.{field} row")
            else:
                shape(row, fields, f"checkpoint snapshot.{field} row")
            if any(not isinstance(item, str) for item in row.values()):
                raise StoreError(f"checkpoint snapshot.{field} row must contain strings")
            if field == "ledger" and row["verdict"] not in VERDICTS:
                raise StoreError("checkpoint snapshot has an invalid ledger verdict")
            if field == "units" and row["pr"] and not re.fullmatch(r"[1-9]\d*", row["pr"]):
                raise StoreError("checkpoint snapshot has an invalid unit PR")
            keys.append(row["id"] if field == "units" else row.get("event_id", (row["pr"], row["sha"])))
        if len(set(keys)) != len(keys):
            raise StoreError(f"checkpoint snapshot.{field} has duplicate keys")
    current_frontier = value["frontier"]
    if (not isinstance(current_frontier, dict) or not isinstance(current_frontier.get("prs"), list)
            or type(current_frontier.get("generation")) is not int or current_frontier["generation"] < 0):
        raise StoreError("checkpoint snapshot has an invalid frontier")
    numbers = []
    for row in current_frontier["prs"]:
        if (not isinstance(row, dict) or type(row.get("pr")) is not int or row["pr"] < 1
                or row.get("state") not in ("OPEN", "MERGED", "CLOSED")
                or not isinstance(row.get("sha"), str)):
            raise StoreError("checkpoint snapshot has an invalid frontier PR")
        numbers.append(row["pr"])
    if len(set(numbers)) != len(numbers):
        raise StoreError("checkpoint snapshot frontier has duplicate PRs")
    for field in ("gates", "standing"):
        if not isinstance(value[field], list) or any(not isinstance(row, dict) for row in value[field]):
            raise StoreError(f"checkpoint snapshot.{field} must be an object list")
    shape(value["inbox"], {"inbox", "inbox-claimed"}, "checkpoint snapshot.inbox")
    for bucket in value["inbox"].values():
        shape(bucket, {"present", "pointers", "batches"}, "checkpoint inbox bucket")
        if type(bucket["present"]) is not bool or not isinstance(bucket["pointers"], list):
            raise StoreError("checkpoint inbox bucket has invalid presence or pointers")
        string_list(bucket["batches"], "checkpoint inbox batches")
        for pointer in bucket["pointers"]:
            shape(pointer, {*POINTER_FIELDS, "filename", "batch"}, "checkpoint inbox pointer")
            if any(not isinstance(pointer[field], str) for field in (*POINTER_FIELDS, "filename")):
                raise StoreError("checkpoint inbox pointer fields must be strings")
            if pointer["batch"] is not None and not isinstance(pointer["batch"], str):
                raise StoreError("checkpoint inbox pointer batch must be string or null")


def read_checkpoint(path):
    saved = read_json(path)
    fields = RECOVERY_FIELDS | {"captured_at", "snapshot"}
    if isinstance(saved, dict):
        fields.update(set(saved) & {"dispatch_scopes", "external_scopes", "owner_scopes"})
    shape(saved, fields, "saved checkpoint")
    metadata = recovery_metadata({field: saved[field] for field in RECOVERY_FIELDS})
    text_value(saved["captured_at"], "checkpoint captured_at")
    validate_saved_snapshot(saved["snapshot"])
    scopes = writable_scopes(metadata["units"], saved["snapshot"])
    pending = {}
    for kind in ("dispatch", "external"):
        field = f"{kind}_scopes"
        expected = pending_action_scopes(metadata["units"], scopes, {}, kind)
        previous = saved.get(field, {})
        if field in saved:
            shape(previous, expected, field)
            for unit_id, actions in expected.items():
                shape(previous[unit_id], actions, f"{field}.{unit_id}")
                for resources in previous[unit_id].values():
                    string_list(resources, f"{kind} resources", nonempty=True)
        for unit_id, actions in pending_action_scopes(metadata["units"], scopes, previous, kind).items():
            pending.setdefault(unit_id, {}).update(actions)
    owners = saved.get("owner_scopes", {})
    if "owner_scopes" in saved:
        if not isinstance(owners, dict):
            raise StoreError("owner_scopes must be an object")
        for owner, resources in owners.items():
            text_value(owner, "owner_scopes owner")
            string_list(resources, "owner resources", nonempty=True)
        for unit in metadata["units"]:
            if not scopes[unit["id"]].issubset(owners.get(unit["owner_id"], [])):
                raise StoreError("owner_scopes omits a current owner's resources")
    return saved, metadata, scopes, pending, owner_scope_history(metadata["units"], scopes, owners)


def checkpoint(args, store):
    metadata = recovery_metadata(read_json(Path(args.input)))
    snapshot = stable_snapshot(store)
    if {row["id"] for row in snapshot["units"]} != {row["id"] for row in metadata["units"]}:
        raise StoreError("checkpoint units must match every current units.tsv ID")
    if not same_repository(snapshot["frontier"].get("repository", metadata["repository"]["name"]), metadata["repository"]["name"]):
        raise StoreError("checkpoint repository differs from the saved frontier")
    previous_path = store / "checkpoint.json"
    prior_scopes, prior_owners = {}, {}
    if previous_path.exists():
        _, previous_metadata, _, prior_scopes, prior_owners = read_checkpoint(previous_path)
        previous_repo, current_repo = previous_metadata["repository"], metadata["repository"]
        if (not same_repository(previous_repo["name"], current_repo["name"]) or previous_repo["path"] != current_repo["path"]
                or previous_metadata["program"] != metadata["program"]):
            raise StoreError("checkpoint cannot replace a different program or repository identity")
        old_units = {row["id"]: row for row in previous_metadata["units"]}
        current_ids = {unit["id"] for unit in metadata["units"]}
        if any(action["status"] == "pending" for unit_id, unit in old_units.items() if unit_id not in current_ids
               for action in unit["next_actions"]):
            raise StoreError("checkpoint cannot remove a unit with pending actions; reconcile its receipts")
        for unit in metadata["units"]:
            old = old_units.get(unit["id"])
            if not old:
                continue
            for field in ("findings", "evidence", "resolved_findings"):
                unit[field] = list(dict.fromkeys(old[field] + unit[field]))
            unit["findings"] = [finding for finding in unit["findings"] if finding not in unit["resolved_findings"]]
            new_actions = {row["id"]: row for row in unit["next_actions"]}
            for action in old["next_actions"]:
                new = new_actions.get(action["id"])
                if new is None:
                    unit["next_actions"].append(action)
                elif new["kind"] != action["kind"] or (action["status"] == "completed" and new != action):
                    raise StoreError("checkpoint cannot change action identity or regress a completed receipt")
                elif action["status"] == "pending" and new["status"] == "planned":
                    raise StoreError("checkpoint cannot regress a pending action; reconcile its receipt")
    scopes = writable_scopes(metadata["units"], snapshot)
    owners = owner_scope_history(metadata["units"], scopes, prior_owners)
    value = {**metadata, "captured_at": now(), "snapshot": snapshot,
             "owner_scopes": {owner: sorted(resources) for owner, resources in owners.items()}}
    for kind in ("dispatch", "external"):
        value[f"{kind}_scopes"] = pending_action_scopes(metadata["units"], scopes, prior_scopes, kind)
    atomic_write(store / "checkpoint.json", json.dumps(value, indent=2) + "\n")
    return value


HOST_ADAPTER_TIMEOUT = 10
HOST_MAX_AGE = 300


def read_host_adapter(argv, request, repo):
    deadline = time.monotonic() + HOST_ADAPTER_TIMEOUT
    process = subprocess.Popen(argv, cwd=repo, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL)
    response = queue.Queue()
    sent = queue.Queue()

    def write_request():
        try:
            data = memoryview(json.dumps(request).encode("utf-8"))
            while data:
                data = data[os.write(process.stdin.fileno(), data):]
            process.stdin.close()
            sent.put(None)
        except (OSError, ValueError) as exc:
            sent.put(exc)

    def read_output():
        output = bytearray()
        try:
            while True:
                chunk = os.read(process.stdout.fileno(), 65536)
                if not chunk:
                    response.put(bytes(output))
                    return
                output.extend(chunk)
                if len(output) > 1024 * 1024:
                    response.put(StoreError("host adapter response exceeds 1 MiB"))
                    return
        except (OSError, ValueError) as exc:
            response.put(exc)

    writer = threading.Thread(target=write_request, daemon=True)
    reader = threading.Thread(target=read_output, daemon=True)
    try:
        reader.start()
        writer.start()
        try:
            error = sent.get(timeout=max(0, deadline - time.monotonic()))
            if error is not None:
                raise error
            output = response.get(timeout=max(0, deadline - time.monotonic()))
        except queue.Empty as exc:
            raise StoreError(f"host adapter exceeded {HOST_ADAPTER_TIMEOUT:g} second deadline") from exc
        if isinstance(output, Exception):
            raise output
        try:
            code = process.wait(timeout=max(0, deadline - time.monotonic()))
        except subprocess.TimeoutExpired as exc:
            raise StoreError(f"host adapter exceeded {HOST_ADAPTER_TIMEOUT:g} second deadline") from exc
        if code:
            raise StoreError(f"host adapter failed with exit {code}")
        return json.loads(output)
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
        process.stdout.close()
        if not process.stdin.closed:
            process.stdin.close()
        for worker in (writer, reader):
            if worker.ident is not None:
                worker.join(timeout=1)


def host_observation(args, owner_ids, repo):
    if not args.host_state and not args.host_command:
        return {}, "no host adapter or fresh observation supplied", None
    try:
        if args.host_state:
            value = read_json(Path(args.host_state))
        else:
            command = read_json(Path(args.host_command))
            shape(command, {"read_only", "argv"}, "host adapter declaration")
            if command["read_only"] is not True:
                raise StoreError("host adapter must declare read_only true")
            string_list(command["argv"], "host adapter argv", nonempty=True)
            request = {"schema_version": 1, "owner_ids": sorted(owner_ids)}
            value = read_host_adapter(command["argv"], request, repo)
        shape(value, {"schema_version", "observed_at", "owners"}, "host observation")
        if type(value["schema_version"]) is not int or value["schema_version"] != 1:
            raise StoreError("host schema_version must be 1")
        observed = datetime.fromisoformat(value["observed_at"].replace("Z", "+00:00"))
        if observed.utcoffset() is None or not 0 <= time.time() - observed.timestamp() <= HOST_MAX_AGE:
            raise StoreError(f"host observation must be fresh within {HOST_MAX_AGE} seconds")
        if not isinstance(value["owners"], list):
            raise StoreError("host owners must be a list")
        owners = {}
        for owner in value["owners"]:
            shape(owner, {"id", "state", "writer_stopped"}, "host owner")
            text_value(owner["id"], "host owner.id")
            if owner["id"] not in owner_ids or owner["id"] in owners:
                raise StoreError("host observation contains duplicate or out-of-scope owner")
            if owner["state"] not in TERMINAL_OWNERS | ACTIVE_OWNERS | {"pending-init", "unknown"}:
                raise StoreError("host owner has invalid state")
            if type(owner["writer_stopped"]) is not bool:
                raise StoreError("host owner.writer_stopped must be a boolean")
            owners[owner["id"]] = owner
        return owners, None, observed.timestamp() + HOST_MAX_AGE
    except (StoreError, OSError, ValueError, TypeError, AttributeError, subprocess.TimeoutExpired) as exc:
        return {}, f"host observation unavailable: {exc}", None


def recovery_prs(metadata, snapshot, repo, historical):
    numbers = set()
    for unit in snapshot["units"] + historical["units"]:
        if unit["pr"]:
            if not re.fullmatch(r"[1-9]\d*", unit["pr"]):
                raise StoreError("unit PR must be a positive integer for pickup")
            numbers.add(int(unit["pr"]))
    numbers.update(row["pr"] for row in snapshot["frontier"]["prs"])
    numbers.update(row["pr"] for row in historical["frontier"]["prs"])
    result = {}
    for number in sorted(numbers):
        reads = []
        try:
            for _ in range(2):
                row = gh_json(["pr", "view", str(number), "--repo", metadata["repository"]["name"],
                               "--json", "number,headRefOid,state,isCrossRepository"], repo)
                if (not isinstance(row, dict) or type(row.get("number")) is not int or row["number"] != number
                        or row.get("state") not in ("OPEN", "MERGED", "CLOSED")
                        or not isinstance(row.get("headRefOid"), str)
                        or not re.fullmatch(r"[0-9a-fA-F]{40}|[0-9a-fA-F]{64}", row["headRefOid"])
                        or row.get("isCrossRepository") is not False):
                    raise StoreError("invalid or cross-repository PR observation")
                reads.append(row)
            if reads[0] != reads[1]:
                raise StoreError("published PR changed during pickup; retry with fresh evidence")
            result[number] = {"pr": number, "state": row["state"], "sha": row["headRefOid"], "error": None}
        except StoreError as exc:
            result[number] = {"pr": number, "state": "UNKNOWN", "sha": None, "error": str(exc)}
            for row in reads:
                if row["state"] in ("OPEN", "CLOSED"):
                    result[number]["unconfirmed_state"] = row["state"]
                    break
    return result


def pickup(args, store):
    saved, metadata, scopes, reservations, owner_scopes = read_checkpoint(store / "checkpoint.json")
    current = stable_snapshot(store)
    if not same_repository(current["frontier"].get("repository", metadata["repository"]["name"]), metadata["repository"]["name"]):
        raise StoreError("checkpoint repository differs from current durable frontier")
    repo = Path(metadata["repository"]["path"])
    prs = recovery_prs(metadata, current, repo, saved["snapshot"])
    owners, host_error, host_expires = host_observation(args, set(owner_scopes), repo)
    authors = author_policy(args.author)
    trusted = set(args.trusted_reviewer or [])
    old_prs = {row["pr"]: row for row in saved["snapshot"]["frontier"]["prs"]}
    frontier_merged = {row["pr"] for row in current["frontier"]["prs"] if row["state"] == "MERGED"}
    old_units = {row["id"]: row for row in saved["snapshot"]["units"]}
    live_units = {row["id"]: row for row in current["units"]}
    unreconciled_scopes = [row["id"] for row in current["units"]
                           if row["id"] not in old_units or row["branch"] != old_units[row["id"]]["branch"]]
    action_scopes = {unit_id: scopes[unit_id].union(*actions.values()) for unit_id, actions in reservations.items()}
    retained = [row for bucket in current["inbox"].values() for row in bucket["pointers"]]
    historical = [row for bucket in saved["snapshot"]["inbox"].values() for row in bucket["pointers"]]
    units = []
    for unit in metadata["units"]:
        live = live_units.get(unit["id"])
        old = old_units.get(unit["id"])
        owner = owners.get(unit["owner_id"])
        classification = ("terminal" if owner and owner["state"] in TERMINAL_OWNERS else
                          "active" if owner and owner["state"] in ACTIVE_OWNERS else "unknown")
        stopped = classification == "terminal" and owner["writer_stopped"]
        overlapping = []
        for other, reserved in owner_scopes.items():
            if other == unit["owner_id"] or reserved.isdisjoint(scopes[unit["id"]]):
                continue
            writer = owners.get(other)
            if not writer or writer["state"] not in TERMINAL_OWNERS or not writer["writer_stopped"]:
                overlapping.append(other)
        number = int(live["pr"]) if live and live["pr"] else None
        observed = prs.get(number)
        same_pr = bool(old and live and old["pr"] == live["pr"])
        saved_merged = same_pr and ((old and old["state"] == "merged") or (
            number in old_prs and old_prs[number]["state"] == "MERGED"))
        forge_state = observed["state"] if observed else "UNKNOWN"
        observed_state = observed.get("unconfirmed_state", forge_state) if observed else forge_state
        merged = forge_state == "MERGED" or (saved_merged and observed_state == "UNKNOWN")
        merge_claim = saved_merged or number in frontier_merged or (live and live["state"] == "merged")
        old_sha = (old["sha"] if old else None) or old_prs.get(number, {}).get("sha")
        decision = {"verdict": "NOT-VERIFIED", "status": "HOLD", "reasons": ["no current trusted verification"],
                    "current_head_ledger": None, "events": []}
        if observed and observed["state"] == "OPEN" and trusted and authors.get(number):
            try:
                pull = gh_json(["api", f"repos/{metadata['repository']['name']}/pulls/{number}"], repo)
                base = pull["base"]["sha"]
                decision = ledger_decision(store, metadata["repository"]["name"], number, observed["sha"], base,
                                           trusted, repo, authors[number])
            except (StoreError, OSError, KeyError, TypeError) as exc:
                decision["reasons"] = [f"current patch identity unavailable: {exc}"]
        ledger = decision["current_head_ledger"]
        verification = decision["verdict"]
        changed_head = bool(observed and observed["sha"] and old_sha and observed["sha"] != old_sha)
        pending = [action for action in unit["next_actions"] if action["status"] == "pending"]
        completed = [action for action in unit["next_actions"] if action["status"] == "completed"]
        unit_completions = [row for row in retained if row["unit"] == unit["id"]]
        operator_gates = [gate for gate in current["gates"]
                          if gate.get("Unit") not in live_units or gate["Unit"] == unit["id"]]
        open_gates = [gate for gate in operator_gates if gate["Status"] == "open"]
        replacement_allowed = False
        shared_actions = sorted(unit_id for unit_id, reserved in action_scopes.items()
                                if unit_id != unit["id"] and not reserved.isdisjoint(scopes[unit["id"]]))
        if merged:
            action = "complete; preserve merged result and do not dispatch"
        elif merge_claim and observed_state in ("OPEN", "CLOSED"):
            action = f"hold; reconcile the local merge claim with the observed PR state {observed_state}"
        elif pending:
            action = "hold; reconcile pending action receipts before repeating any action"
        elif unit_completions:
            action = "reconcile retained completion pointers and current durable updates before dispatch"
        elif live is None:
            action = "hold; unit disappeared from current durable queue"
        elif number and (observed is None or observed["state"] == "UNKNOWN"):
            action = "hold; published PR state is unknown"
        elif observed and observed["state"] == "CLOSED":
            action = "hold; reconcile PR closed without merge"
        elif open_gates:
            action = "hold; reconcile open operator gates before dispatch: " + ", ".join(gate["id"] for gate in open_gates)
        elif live["state"] in COMPLETION_STATES and (
                not number or verification in ("unit-test-verified", "live-ui-verified")):
            action = ("preserve completed work and receipts; local completion supplies no independent verification"
                      if not number else "complete; preserve completed work and receipts and do not dispatch")
        elif verification == "RECONCILE" or (decision["reasons"] and decision["events"] and
                                            any(row["reviewer_id"] for row in decision["events"]) and
                                            verification == "NOT-VERIFIED" and trusted):
            action = "hold; reconcile independent verification evidence before dispatch"
        elif number and verification == "verifier-blocked":
            action = "hold; current-head verification is blocked, reconcile the environment before retrying"
        elif classification == "active":
            action = "observe existing owner; do not duplicate dispatch"
        elif live["state"] in RELEASED_STATES:
            action = f"hold; unit is recorded as {live['state']}, do not dispatch"
        elif live["state"] not in {"building"} | COMPLETION_STATES:
            action = f"hold; unit state {live['state']!r} requires an explicit transition to building"
        elif unreconciled_scopes:
            action = "hold; checkpoint current owners and writable scopes for units: " + ", ".join(unreconciled_scopes)
        elif overlapping:
            action = "hold or isolate a new writable scope; overlapping owners are not confirmed stopped"
        elif shared_actions:
            action = "hold; reconcile pending actions or assignments for shared scope and rerun pickup: " + ", ".join(shared_actions)
        elif not stopped:
            action = "hold or isolate a new writable scope; previous writer is not confirmed stopped"
        elif number and verification == "verifier-failed":
            action = "create fresh owner in confirmed stopped scope; fix or reconcile the current-head verification failure with the consolidated packet"
            replacement_allowed = True
        elif number and verification in ("NOT-VERIFIED", "type-check-only"):
            action = "create fresh owner in confirmed stopped scope; verify the current published head with fresh behavioral evidence"
            replacement_allowed = True
        else:
            action = "create fresh owner in confirmed stopped scope with the consolidated packet"
            replacement_allowed = True
        if replacement_allowed:
            action_scopes[unit["id"]] = scopes[unit["id"]]
            if operator_gates:
                action = "only if the recorded operator answers permit reassignment: " + action
        packet = {**unit, "program": metadata["program"], "authorization": metadata["authorization"], "repository": metadata["repository"],
                  "current_unit": live, "previous_unit": old,
                  "operator_gates": operator_gates,
                  "retained_completions": unit_completions,
                  "checkpoint_completions": [row for row in historical if row["unit"] == unit["id"]],
                  "published_pr": observed, "verification": verification,
                  "current_head_ledger": ledger, "ledger_decision": decision,
                  "evidence_status": "unknown" if number and (not observed or observed["state"] == "UNKNOWN") else
                                     "stale" if changed_head and not ledger else "current" if ledger else "unverified",
                  "completed_action_receipts": completed}
        units.append({"id": unit["id"], "owner_id": unit["owner_id"], "owner_classification": classification,
                      "owner_observation": owner, "same_scope_replacement_allowed": replacement_allowed,
                      "overlapping_unconfirmed_owners": sorted(set(overlapping)),
                      "head_changed": changed_head, "verification": verification, "merged": bool(merged),
                      "next_safe_action": action, "replacement_packet": packet})
    if stable_snapshot(store) != current or read_json(store / "checkpoint.json") != saved:
        raise StoreError("store changed during pickup; retry after writers settle")
    if host_expires is not None and time.time() > host_expires:
        raise StoreError("host observation expired during pickup; retry with a fresh observation")
    return {"schema_version": 1, "program": metadata["program"], "authorization": metadata["authorization"],
            "checkpoint_at": saved["captured_at"], "host_error": host_error, "units": units,
            "uncheckpointed_units": [{"current_unit": row, "owner_classification": "unknown",
                                      "same_scope_replacement_allowed": False,
                                      "next_safe_action": "hold; reconcile ownership and scope before assignment"}
                                     for row in current["units"] if row["id"] not in old_units],
            "changes_since_checkpoint": {field: {"checkpoint": saved["snapshot"][field], "current": value}
                                         for field, value in current.items() if saved["snapshot"][field] != value},
            "current_snapshot": current, "published_prs": list(prs.values()),
            "effects": "read-only; no dispatch, acknowledgment, merge, or store writes"}


def parser():
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("--store", default=os.environ.get("ORCH_STORE"))
    result.add_argument("--json", action="store_true")
    commands = result.add_subparsers(dest="command", required=True)
    commands.add_parser("init")
    commands.add_parser("status")
    recovery = commands.add_parser("checkpoint")
    recovery.add_argument("--input", required=True)
    recovery = commands.add_parser("pickup")
    host = recovery.add_mutually_exclusive_group()
    host.add_argument("--host-state")
    host.add_argument("--host-command")
    recovery.add_argument("--trusted-reviewer", type=positive_integer, action="append", default=[])
    recovery.add_argument("--author", action="append", default=[], metavar="PR=ID")
    for command, actions in (("unit", ("add", "set", "get", "list", "counts")),
                             ("ledger", ("record", "check", "summary")),
                             ("inbox", ("push", "drain", "count", "peek", "ack")),
                             ("gate", ("park", "list", "resolve")),
                             ("frontier", ("set", "show")), ("standing", ("show", "add"))):
        children = commands.add_parser(command).add_subparsers(dest="action", required=True)
        for action in actions:
            item = children.add_parser(action)
            if command == "unit":
                if action in ("add", "set", "get"):
                    item.add_argument("id")
                if action in ("add", "list"):
                    item.add_argument("--track", required=action == "add")
                if action == "add":
                    item.add_argument("--brief")
                if action in ("set", "list"):
                    item.add_argument("--state", required=action == "set")
                if action == "set":
                    item.add_argument("--branch")
                    item.add_argument("--pr", type=positive_integer)
                    item.add_argument("--sha")
            elif command == "ledger" and action in ("record", "check"):
                item.add_argument("pr", type=positive_integer)
                item.add_argument("sha")
                item.add_argument("--repository")
                item.add_argument("--base")
                item.add_argument("--repo", help="repository checkout for authenticated forge reads")
                item.add_argument("--trusted-reviewer", type=positive_integer, action="append", default=[])
                item.add_argument("--author", action="append", default=[], metavar="PR=ID")
                if action == "record":
                    item.add_argument("verdict", choices=VERDICTS)
                    item.add_argument("--evidence", required=True)
                    item.add_argument("--verifier")
                    item.add_argument("--review-id", type=positive_integer)
            elif command == "inbox":
                if action == "push":
                    for field in ("agent", "unit", "status"):
                        item.add_argument(field)
                    item.add_argument("--report")
                if action == "drain":
                    item.add_argument("--peek", action="store_true")
                if action == "ack":
                    item.add_argument("batch")
            elif command == "gate" and action != "list":
                item.add_argument("id")
                if action == "park":
                    item.add_argument("--unit", help="limit the gate to this unit")
                for field in (("question", "options", "default") if action == "park" else ("answer",)):
                    item.add_argument("--" + field, required=True)
            elif command == "frontier" and action == "set":
                item.add_argument("--repo")
                item.add_argument("--prs", type=pr_list)
            elif command == "standing" and action == "add":
                item.add_argument("line")
    return result


def compact(value):
    if isinstance(value, dict) and "summary" in value:
        summary = value["summary"]
        return (f"counts: units={len(value['units'])}; states={json.dumps(summary['unitStates'])}; "
                f"ledger={json.dumps(summary['ledgerVerdicts'])}\nchanged: {value['changed']}\n"
                f"gates open: {len(summary['openGateIds'])}")
    if isinstance(value, dict) and "pointers" in value:
        rows = [f"batch={value['batch'] or 'none'}"]
        rows.extend("\t".join(row[key] for key in POINTER_FIELDS) for row in value["pointers"])
        return "\n".join(rows)
    if isinstance(value, list):
        visible = value[:4]
        text = "\n".join(json.dumps(row) for row in visible) or "(none)"
        return text + (f"\n... {len(value) - 4} more; use --json" if len(value) > 4 else "")
    return json.dumps(value)


def main(argv=None):
    try:
        raw = list(sys.argv[1:] if argv is None else argv)
        global_args, rest = [], []
        index = 0
        while index < len(raw):
            argument = raw[index]
            if argument == "--json" or argument.startswith("--store="):
                global_args.append(argument)
            elif argument == "--store":
                global_args.extend(raw[index:index + 2])
                index += 1
            else:
                rest.append(argument)
            index += 1
        args = parser().parse_args(global_args + rest)
        if not args.store or not args.store.strip():
            raise StoreError("set --store <dir> or ORCH_STORE")
        store = Path(args.store).resolve()
        if args.command != "init" and not store.is_dir():
            raise StoreError(f"store is not initialized at {store}; run orch init")
        if args.command == "pickup":
            value = pickup(args, store)
        else:
            with locked(store):
                value = checkpoint(args, store) if args.command == "checkpoint" else operate(args, store)
        print(json.dumps(value, indent=2) if args.json else compact(value))
        return 2 if isinstance(value, dict) and value.get("verdict") in ("NOT-VERIFIED", "RECONCILE") else 0
    except Missing as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except (StoreError, OSError, UnicodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except SystemExit as exc:
        return 0 if exc.code == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
