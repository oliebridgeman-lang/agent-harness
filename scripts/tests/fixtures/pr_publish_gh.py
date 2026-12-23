#!/usr/bin/env python3

import json
import os
from pathlib import Path
import subprocess
import sys


scenario = json.loads(Path(os.environ["PUBLISH_SCENARIO"]).read_text())
log = Path(os.environ["PUBLISH_LOG"])
calls = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
arguments = sys.argv[1:]
payload = json.load(sys.stdin) if "--input" in arguments else None
with log.open("a") as stream:
    stream.write(json.dumps({"arguments": arguments, "payload": payload}) + "\n")

if arguments == ["--version"]:
    print("gh fixture")
elif arguments == ["api", "--help"]:
    print("--input")
elif arguments[:2] == ["api", "graphql"] and payload["query"].startswith("query Snapshot("):
    assert payload["variables"]["owner"] == "fixture" and payload["variables"]["name"] == "project"
    count = sum(call.get("payload") is not None and call["payload"].get("query", "").startswith("query Snapshot(") for call in calls)
    snapshots = scenario["snapshots"]
    snapshot = snapshots[min(count, len(snapshots) - 1)]
    if scenario.get("head_from_remote"):
        result = subprocess.run([os.environ["PR_TEST_GIT"], "--git-dir", scenario["remote"], "rev-parse",
                                 "refs/heads/actual-topic"], capture_output=True, text=True)
        if result.returncode == 0:
            snapshot["headRefOid"] = result.stdout.strip()
    print(json.dumps({"data": {"repository": {"nameWithOwner": "fixture/project",
                                              "pullRequest": snapshot}}}))
elif arguments[:2] == ["api", "graphql"]:
    query, variables = payload["query"], payload["variables"]
    def connection(nodes):
        return {"nodes": nodes, "totalCount": len(nodes), "pageInfo": {"hasNextPage": False, "endCursor": None}}
    if query.startswith("query Threads("):
        data = {"repository": {"nameWithOwner": "fixture/project", "pullRequest": {
            "reviewThreads": connection(scenario.get("threads", []))}}}
    elif query.startswith("query Commits("):
        data = {"repository": {"nameWithOwner": "fixture/project", "pullRequest": {
            "commits": connection([{"commit": {"id": "commit_head", "oid": scenario["snapshots"][0]["headRefOid"]}}])}}}
    elif query.startswith("query Checks("):
        head = scenario["snapshots"][0]["headRefOid"]
        checks = scenario.get("checks", [{"__typename": "CheckRun", "id": "run1", "databaseId": 1,
            "name": "ci", "status": "COMPLETED", "conclusion": "SUCCESS", "detailsUrl": None,
            "isRequired": True, "checkSuite": {"commit": {"oid": head}, "app": {"databaseId": 42}}}])
        data = {"node": {"id": "commit_head", "oid": head, "statusCheckRollup": {"contexts": connection(checks)}}}
    else:
        raise AssertionError(query)
    print(json.dumps({"data": data}))
elif arguments[:2] == ["api", "repos/fixture/project/stacks?pull_request=12&per_page=2"]:
    print(json.dumps(scenario.get("stacks", [])))
elif arguments[:2] == ["api", "repos/fixture/project/pulls/12"]:
    print(json.dumps(scenario["pull"]))
elif arguments[:2] == ["api", "repos/fixture/project/pulls/12/reviews/300"]:
    print(json.dumps(scenario["review"]))
elif arguments[:2] == ["api", "repos/fixture/project/rules/branches/main"]:
    print(json.dumps(scenario["rules"]))
elif arguments[:2] == ["api", "repos/fixture/project/branches/main/protection"]:
    print(json.dumps(scenario["protection"]))
elif arguments[:2] == ["api", "repos/fixture/project/pulls/12/merge-async"]:
    assert arguments[arguments.index("--method") + 1] == "PUT"
    if "merge_error" in scenario:
        print(scenario["merge_error"], file=sys.stderr)
        raise SystemExit(1)
    print(json.dumps(scenario["merge_response"]))
elif arguments[:2] == ["api", "repos/fixture/project/pulls/12/merge-async/630b9d5e-3f2a-4f7e-8b0c-2d5f9a8c1e42"]:
    print(json.dumps(scenario["poll_response"]))
else:
    print("unexpected gh invocation: " + repr(arguments), file=sys.stderr)
    raise SystemExit(1)
