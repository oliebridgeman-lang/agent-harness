# Bounded preflight review

`scripts/escalation.py` runs [preflight](preflight.md) before a host starts an agent. It returns local results without model access. A semantic question can produce one request when the host separately authorises disclosure and supplies a trusted transport. The command has no provider transport.

## Host inputs

The host supplies the policy and snapshot bytes, their independently obtained SHA-256 pins, the checkout, and `allowed_checks`. See the [preflight reference](preflight.md) for their formats and execution limits. Obtain pins from a trusted source outside the candidate change. Hashing a candidate file does not establish trust.

The host must observe the current repository, worktree, environment, dependencies and changes on every observation. Return a new snapshot and pin when any of them change. A static file alone cannot establish that the checkout is current. The adapter rechecks observations and pinned check files before disclosure. The host must isolate check execution as described in the preflight reference.

Disclosure uses a separate pinned JSON document. This example shows its shape.

```json
{
  "version": 1,
  "permitted": true,
  "goal": "Review API compatibility",
  "questionId": "api-contract",
  "questionText": "Does the changed API preserve the public contract?",
  "caseIds": ["api-response-contract", "api-error-contract"],
  "checkIds": ["unit"],
  "evidence": [
    {"id": "contract", "checkId": "unit", "stream": "stdout", "snippet": "contract verified"}
  ],
  "maxPacketBytes": 4096,
  "maxReplyBytes": 1024,
  "maxCalls": 1,
  "timeoutMs": 3000
}
```

The host approves the exact goal, question, case IDs, check IDs and snippet text for sharing. The question must match the preflight policy. The nonempty `caseIds` identify the unresolved cases for that question. Each required snippet must appear in the named check's bounded output excerpt. Repeated evidence IDs must have identical definitions. The packet orders case and evidence IDs and includes opaque check pointers. It excludes raw logs, repository paths and unrelated output. If required evidence is absent or the complete packet exceeds the limit, the adapter holds. Set production limits from measured workloads. The values above are fixtures.

`maxCalls` includes calls the host already made. It is independent of check permission. A denied or missing sharing policy, missing transport, exhausted budget or duplicate packet holds the request. A model response cannot pass checks, open gates or authorise a command.

## Command

```sh
python <Harness-package>/scripts/escalation.py \
  --policy <trusted-policy.json> --policy-sha256 <policy-pin> \
  --snapshot <current-snapshot.json> --snapshot-sha256 <snapshot-pin> \
  --repo <checkout> --allow-check unit
```

The command writes a local JSON result. Exit codes are `0` for PASS or a local answer, `1` for FAIL, `2` for HOLD and `3` for REVIEW. `--select-check <id>` resolves an explicit permitted check without executing it. `--lookup-question <id>` returns the exact local policy question without answering it. Neither lookup starts a model. Use `--after-repair` to rerun the full approved suite. If no full suite exists, the command holds. The command can read a trusted prior ledger through `--ledger` and `--ledger-sha256`. Without one it assumes no earlier calls.

## Python interface

`Session.run(observe, *, transport=None, checkpoint=None, after_repair=False)` calls `observe()` for `HostInputs`. The host owns this callback and all pins. `HostInputs` contains `policy`, `policy_pin`, `snapshot`, `snapshot_pin`, `allowed_checks`, `repo`, and optional `sharing` and `sharing_pin`. The first three document bodies are bytes. `allowed_checks` is a tuple of IDs. The adapter runs preflight itself and accepts no caller-supplied verdict.

For a permitted REVIEW, the trusted transport receives UTF-8 packet bytes and keyword arguments `timeout_ms`, `max_reply_bytes` and `retries=0`. It must enforce those limits, avoid retries, and treat packet content as data. It returns a dictionary with `body` bytes and `usage` containing `inputTokens`, `outputTokens` and `retries`. Use `None` for unavailable metrics. A reply is either `{"kind":"explanation","text":"..."}` or `{"kind":"propose-check","checkId":"unit"}`. A proposal is advisory and is never executed. Failed or malformed replies hold without retry.

Before sending, `checkpoint(ledger)` must durably save the pending attempt. The adapter calls it again after the result. It rechecks the host inputs and check bindings after transport and before returning a suggestion. A changed input holds the result and retains the call's usage and checkpoint. A pending attempt may have been sent and must never be retried automatically. Restore the trusted ledger with `Session(ledger)` and serialize concurrent processes around the entire operation. The adapter serializes calls within a session. Set `ledger["initial"]` to the host's prior call count and measured usage before creating a session. Record unknown metrics as `None`. `Session.totals()` reports packet bytes separately from measured tokens. An unknown component makes the corresponding total unknown.

`Session.lookup(observe, check_id=...)` and `Session.lookup(observe, question_id=...)` answer exact local lookups. They execute no checks. After a repair, obtain a fresh snapshot and call `Session.run(..., after_repair=True)`. The adapter runs every declared check in the approved full suite, including when the repair reverts all changes. A remaining question still requires review. No earlier verdict authorises a new head.

The result includes check IDs, failure IDs, reason codes and local evidence pointers with digests. The adapter does not retain raw output. A `check:<id>:<stream>` pointer identifies the stream in that run's local preflight evidence. It is not a file path or permission to read one. Checkpoint storage and transport isolation belong to the host.
