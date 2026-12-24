# Publish an existing pull request

Use `pr_publish.py` after the task authorizes the action.
It uses Python 3.10+, Git, authenticated `gh`, and GitHub's GraphQL and REST APIs.
The repository argument identifies the PR's base repository.
GitHub supplies its head repository and branch, including forks.
The helper does not accept a guessed destination branch or remote.

## Push the local commit

Record the published head from a fresh [PR receipt](pr-receipt.md).
Run from the checkout whose committed `HEAD` should replace it:

```sh
python3 <harness>/scripts/pr_publish.py push --repo owner/repo 12 --expected-head <published-sha>
```

The command checks the live PR and existing remote ref, then pushes to that exact ref with an explicit lease on the recorded SHA.
A missing branch, changed head, renamed target, or failed read stops publication.
The lease also rejects deletion or movement between the read and push.
It cannot create the first branch for a new PR.
The local branch name and `origin` do not select the destination.
Uncommitted files are not published.

By default, the local commit must descend from the recorded head, which must be available locally.
Use `--allow-rewrite` only for an authorized rebase or replacement of that PR's history.
It retains the same lease.
Use `--transport https` when Git credentials use HTTPS; the default is SSH.
Both URLs come from GitHub's head repository metadata.
The command confirms the remote ref and the PR head after the push.

## Merge one verified PR

Complete the independent review and patch comparison in [Shipping](../playbooks/shipping.md).
The trusted host must supply the policy and action authority described below.
The default command checks eligibility without submitting a request.

```sh
python3 <harness>/scripts/pr_publish.py merge --repo owner/repo 12 --expected-head <verified-published-sha>
```

Add `--execute` only when the host has granted the merge action for this exact patch.
The command uses the same evidence checks in both modes.
It submits one squash request with the expected head and rule bypass disabled.
It holds every native stack because the API cannot atomically guard stack topology.
An unmerged predecessor is reported before the topology hold.

The command checks the current head and base again before submission.
A protected merge queue is required to enforce checks on the integration result.
The host must independently verify that the queue enforces the pinned checks on merge groups, that bypass is unavailable to the acting identity, and that native stacks are disabled for the target branch.
If the host cannot establish these conditions, automatic landing remains on hold.
The local helper cannot enforce repository protections or prevent another client from merging.

### Trusted host inputs

A trusted launcher supplies `HARNESS_LANDING_HOST` as an absolute directory and the SHA-256 pins `HARNESS_LANDING_POLICY_SHA256` and `HARNESS_LANDING_AUTHORITY_SHA256`.
The directory contains `policy.json` and `authority.json` with exactly the fields accepted by `Host.load` in `landing_guard.py`.
Pins must come from the trusted host through a channel the worker cannot modify.
The host must protect the launcher, installed scripts, executables, acceptance evidence and ledger, and the journal directory from worker writes.
A worker-controlled environment or checkout cannot establish this trust boundary.
The host must stop an in-flight process to revoke authority before its expiry.

Policy version 1 binds the repository and base ref, expiry, independent reviewer IDs, author IDs, required checks and their GitHub app IDs, queue checks and verification expiry, native-stack exclusion, live-proof requirement, acceptance paths and hashes, ledger store, and journal directory.
The acceptance configuration pins the manifest, Node executable and checker implementation.
Use absolute paths and an external journal directory.
The queue check list must equal the required check list.
The host's queue verification must cover the named branch and the acting identity's bypass restrictions.
Authority version 1 binds the policy hash, repository, PR, head, base, stable patch ID, merge action and expiry.
Missing, changed or expired inputs hold the operation.

The helper consumes the acceptance checker result and the AH-6.2 ledger decision, which revalidates the independent forge review and evidence.
Worker approval text, an owner check or a model score cannot grant a verdict or action authority.
The required check must be a successful current-head CheckRun from the pinned app.
A missing or unknown required policy, unresolved thread, missing live proof or changed identity holds the operation.

### Request journal

The host must provide a persistent, private journal directory with one shared namespace for all invocations of the same repository and PR.
An intent is recorded before submission.
A pending or enqueued request is reconciled by its recorded request ID on the next invocation.
A confirmed merged PR completes that operation without another submission.
An interrupted or uncertain intent remains held for trusted operator reconciliation.
Preserve the journal and inspect the forge before any manual recovery.
Do not delete or replace it to force a retry.

The helper waits up to 10 seconds for the request result; `--wait 0` returns immediately.
A pending or enqueued result is not a completed merge.
An existing request conflict stops the command without a fallback or retry.

## Read the result

JSON goes to stdout on a confirmed result.
Exit 0 means the push was confirmed, or the merge result and PR merged state were confirmed.
Exit 3 means the merge request remains pending or enqueued.
Exit 2 means the operation failed or its outcome could not be confirmed.
A failed write response can still follow an accepted write; inspect GitHub before retrying.
`--timeout` bounds each invocation, including reads, Git operations, and the merge wait.

The helper checks evidence and authority at its own action boundary.
It cannot grant permission or control other clients.
Unsupported stack APIs and unknown states stop the operation.
The [read-only receipt](pr-receipt.md) remains separate.

The API contracts are documented in [GitHub's stack endpoints](https://docs.github.com/en/rest/pulls/stacks), [asynchronous merge endpoints](https://docs.github.com/en/rest/pulls/pulls#merge-a-pull-request-asynchronously), and [native stack merge rules](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/merging-stacked-pull-requests).
