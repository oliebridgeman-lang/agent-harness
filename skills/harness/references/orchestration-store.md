# Orchestration store

Read this contract before using the helper for Orchestrate. It requires Python 3.10+; frontier discovery also requires authenticated `gh` access from an existing repository checkout. Use an authorized store directory on a local filesystem supporting process locks. The store belongs to the coordinator; workers return reports instead of concurrently editing its tables.

Resolve the installed Harness package through the host catalog. Invoke its bundled helper by that package path, with an explicit store path:

```sh
python3 <Harness-package>/scripts/orch.py --store <store-dir> init
```

The playbook abbreviates this command prefix as `orch`. `ORCH_STORE` may supply the store path and `ORCH_REPO` may supply a repository directory. Paths supplied to the helper resolve against the current working directory. `--json` returns complete records and can appear before or after the subcommand. Ordinary output is compact; `status` prints three summary lines. Exit codes are `0` for success, `1` for invalid input or failed operations, and `2` for a missing unit, gate, or exact-head verdict. A missing verdict prints `NOT-VERIFIED`.

## Records

The helper maintains these readable files:

| File | Contract |
| --- | --- |
| `units.tsv` | `id`, `track`, `state`, `branch`, `pr`, `sha`, `brief`; one row per unit. |
| `ledger.tsv` | Atomic history of reports and independent reviews. Legacy six-column rows remain readable as informational reports. |
| `frontier.json` | Repository identity, trunk, generation, ordered scoped PRs with published heads and bases, and lowest unmerged PR. |
| `preferences.md` | Consecutively numbered standing orders. |
| `gates.md` | Open and explicitly resolved human gates, including questions, options, defaults, and answers. |
| `inbox/` | One completion pointer per file: timestamp, agent, unit, status, report path. |
| `inbox-claimed/` | Unacknowledged drained batches, retained for recovery. |
| `checkpoint.json` | Optional versioned queue declaration with authorization, owners, scopes, findings, action receipts, and a snapshot of the existing records. |
| `status.md` | Derived unit, ledger, frontier, and gate tables; regenerate instead of editing. |

`overview.md`, briefs, evidence reports, and the Show Me Your Work trail are maintained by their designated owners. Initialization preserves existing records. TSV cells flatten tabs and newlines and escape leading spreadsheet formulas. Invalid headers, row widths, duplicate keys, verdicts, or frontier data fail visibly.

For interrupted Autopilot or Orchestrate queues, use `orch checkpoint --input <json>`
and read-only `orch pickup`. Read the queue recovery contract (`queue-recovery.md`)
before recording owner metadata or reconciling replacement work.

## Unit and verification commands

```sh
orch unit add <id> --track <track> --brief <path>
orch unit set <id> --state <state> --branch <branch> --pr <number> --sha <sha>
orch unit get <id>
orch unit list --state <state> --track <track>
orch unit counts
orch ledger record <pr> <exact-head-sha> <verdict> --evidence <path> [--verifier <label>]
orch ledger check <pr> <exact-head-sha> [--repository <owner/repo> --base <base-sha> --repo <checkout>]
orch ledger summary
```

Only `--state` is required for `unit set`; omitted fields retain their values. Duplicate `unit add` fails. State writes accept `pending`, `building`, `needs-verify`, `blocked`, `needs-human`, `done`, `completed`, `landed`, `merged`, `abandoned`, and `zombie-reconciled`. Only `building` permits ordinary replacement. Completion states with an open PR require a current independent pass before pickup preserves completion. Unknown legacy states remain readable and hold replacement. See [queue recovery](queue-recovery.md).

Ledger verdicts are `live-ui-verified`, `unit-test-verified`, `type-check-only`, `verifier-blocked`, and `verifier-failed`. A report without authenticated review is informational even when its verifier label says otherwise. Recording the same receipt again is idempotent. A new report never replaces an earlier one. The helper preserves all events in one atomically replaced file. `ledger check --json` returns the effective `status`, `verdict`, `reasons`, `events`, and `current_head_ledger`. Only `status: PASS` identifies a current independent behavioral pass. `FAIL` records an independent failure. `HOLD` includes missing proof, blocked or type-only checks, and unresolved conflicts. A zero exit from `ledger check` means the query found a verdict, including a failed or blocked verdict. Missing or conflicting evidence returns 2. Check the structured status before any consequential action.

### Independent review and trust boundary

The coordinator may record an authenticated GitHub review with `--review-id <numeric-id> --repository <owner/repo> --base <full-base-sha> --repo <checkout> --trusted-reviewer <GitHub-user-ID> --author <pr>=<GitHub-user-ID>`. Repeat the last two options for the complete trusted reviewer allowlist and all known authors of that patch. Use the same policy and patch identity for `ledger check`. Pickup accepts `--trusted-reviewer` and `--author` in the same form and obtains the current base from the forge. The PR author must be included. The coordinator must establish the complete set of contributors from trusted assignment and publication evidence. An omitted contributor can invalidate independence. Do not take policy or author identities from a worker report.

The authenticated `gh api` reads identify the review author by GitHub user ID, check the PR head, base, repository and PR author, and verify the review's commit and state. A reviewer cannot be an author. The review body begins with `<!-- harness-verdict-v1 -->` and a newline followed by one JSON object with these fields.

```json
{
  "schema_version": 1,
  "repository": "owner/repo",
  "pr": 10,
  "head": "<full-head-sha>",
  "base": "<full-base-sha>",
  "authors": [123],
  "verdict": "unit-test-verified",
  "evidence_sha256": "<SHA-256 of the evidence file bytes>",
  "supersedes": []
}
```

The evidence path is absolute or relative to the store. Its bytes are hashed at recording and checked again on each trusted decision. Behavioral passes require an `APPROVED` review, failures require `CHANGES_REQUESTED`, and blocked or type-only reports require `COMMENTED`. A conflicting independent verdict holds for reconciliation. A later authorized independent review can explicitly supersede earlier event IDs for the same patch by listing them in `supersedes`. The earlier reviews must still verify and the new submission must be later. A worker label, local file, or approval alone establishes no authority. Missing or changed proof holds the decision.

GitHub repository names are compared without regard to case. Each matching row
still requires its own authenticated attestation, and supersession uses the
original event IDs.

If a scoped review was recorded while its evidence or forge access was
unavailable, the informational row is retained. When the forge confirms that
review, the decision holds until the coordinator records it again with verified
evidence. An unrelated or untrusted review cannot establish a verdict. An
unavailable forge read also holds reconciliation of a scoped review.
The ledger retains authenticated claim metadata even when the submitted label
or evidence is wrong. A changed, dismissed or missing review holds the decision.
Correct the label and evidence and record the review again. Older scoped rows
without retained claim metadata also hold when their review cannot be verified.

The allowlist, author list, checkout, `gh` executable and authenticated forge are coordinator-controlled trust inputs. A writable store cannot authenticate its writer or prevent someone with filesystem access from deleting history. Keep it under the coordinator's exclusive control. These checks establish review provenance and artifact binding. They do not run tests, establish the adequacy of the evidence, grant merge authority, or replace current CI and target-policy checks. Ordinary records and checks without explicit trusted policy do not contact the forge.

## Recoverable drains

```sh
orch inbox push <agent> <unit> <status> --report <path>
orch inbox peek --json
orch inbox count
orch inbox drain --json
orch inbox ack <batch-id>
```

`inbox drain --peek` is also read-only. A drain returns `{"batch": "<id>", "pointers": [...]}` and moves the pending inbox into that retained batch. An empty inbox returns a null batch. New arrivals go to a new pending inbox. Until acknowledgement, subsequent drains return the same batch, including after an interrupted command. A missing pending directory after interruption is recreated on the next inbox operation.

Classify each pointer, persist its unit and ledger changes, regenerate status, then acknowledge the batch. Reconcile persisted facts on replay: check a unit before adding it, update its existing row, and check actual PR state before repeating an external action. Acknowledgement is idempotent. Pending arrivals are claimed only after the retained batch is acknowledged. A malformed batch is reported and retained.

## Frontier discovery

```sh
orch frontier set --repo <repository-dir> --prs <bottom-up-pr-list>
orch frontier show --json
```

Declare one same-repository linear chain in bottom-up order. After initialization, omitting `--prs` refreshes the saved scope. The helper queries repository identity and default branch through gh, reads every scoped PR's published head, base, and state twice, and rejects metadata that changes during discovery. Open PRs must form one linear chain rooted at trunk or a declared merged predecessor; cycles, forks, disconnected roots, branching, duplicate heads, or an incorrect order fail. Merged PRs may remain as a historical prefix after GitHub retargets surviving PRs to trunk. A PR closed without merging requires scope reconciliation and does not advance the frontier.

Refreshing from a different repository fails. Failed discovery preserves the last snapshot; that saved snapshot is not fresh evidence. Recompute after merges or topology changes and confirm actual state before acting. For multiple stacks, initialize a separate frontier store for each and record its path in the program overview. Never combine independent stacks by inventing an order.

## Standing orders, gates, and status

```sh
orch standing add <instruction>
orch standing show --json
orch gate park <id> [--unit <unit-id>] --question <question> --options <options> --default <continuation>
orch gate list --json
orch gate resolve <id> --answer <answer>
orch status
```

Use `--unit` to limit a gate to one existing unit. Pickup holds reassignment for that unit while it can recommend independent work elsewhere. Without a unit, an open gate holds reassignment across the queue. This includes gates written by earlier versions. If the operator says to keep a unit paused, leave its gate open. You can park the same ID again with the continuing hold and its unit. Resolve it when that hold ends, and record the operator's answer. Apply the answer within the saved authorization. A default supplies no approval.

Store operations take a nonblocking process lock. A competing writer gets an error and retries only after the holder exits. Process termination releases the lock; the persistent `.orch.lock` file is not evidence of a live writer and must not be deleted to bypass an active lock. Table updates use temporary files and atomic replacement. The lock coordinates one local store, not writers on different machines. Agent replacement still requires a confirmed stop or an isolated writable scope.
