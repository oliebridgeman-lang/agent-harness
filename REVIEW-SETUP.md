# AH-6.9 review setup

## Checkout

Keep this setup note open outside the checkout before switching revisions. The pinned revision is the implementation under review. The documentation head contains this note and the README link, and may be a later commit. Run checks on the pinned implementation in a clean checkout.

Review `codex/assurance-ac6` at `9fbb8a41dbb38467223f51adbdd7cf3830695b49`, based on `06f7ca81ecbc1abc9a761e1f4204ebc4ea264d33`.
Keep this topic separate from other assurance branches. The integration branch
was at the base when handed over. No merge or live comparison is approved.

Clone with full history, then pin the reviewed revision.

```sh
git clone --branch codex/assurance-ac6 https://github.com/oliebridgeman-lang/agent-harness.git ah-ac6-review
cd ah-ac6-review
git checkout --detach 9fbb8a41dbb38467223f51adbdd7cf3830695b49
git rev-parse --is-shallow-repository
git rev-parse HEAD
git merge-base --is-ancestor 06f7ca81ecbc1abc9a761e1f4204ebc4ea264d33 HEAD
git diff --stat 06f7ca81ecbc1abc9a761e1f4204ebc4ea264d33 HEAD
git status --short
```

Expect false for shallow history, the pinned SHA, ancestor exit 0 and a clean status.

The previous environment used Windows, Python 3.13.15, Git
2.55.0.windows.3, Git Bash and Node 24.19.0. Record the actual platform and
tool versions for your review.

## Inputs and offline use

`scripts/assurance_score.py` consumes a local JSON document with `policy`,
`plan` and independently graded `receipts`. Freeze the policy and plan before
collection. Record each planned attempt, including failures and retries, with
fixture revision, comparator version, grade, elapsed time and human minutes.
Each receipt includes direct usage and explicit `delegatedUsage` for all
descendants. Usage fields are `modelCalls`, `inputTokens`, `outputTokens`,
`cachedTokens` and `priceUsd`. Record zero for none and null for unknown.

Checked-in synthetic inputs and results live in
`evaluations/assurance/scoring/`. The corpus and native test names are in
`corpus-v1.json`. The original legacy input is
`scripts/tests/fixtures/assurance-worked-v1-legacy.json`. The tests use local
fixtures. No provider credentials, live receipts or host collector are supplied.
Any real measurements and independent grading must come from an authorized host.

From the repository root, replay the checked-in data locally.

```sh
python -B scripts/assurance_score.py evaluations/assurance/scoring/sample-v1.json
python -B scripts/assurance_score.py evaluations/assurance/scoring/worked-v1.json
python -B scripts/assurance_score.py scripts/tests/fixtures/assurance-worked-v1-legacy.json --migrate-v1
python -B scripts/assurance_corpus.py
```

Migration preserves unknown delegated costs and leaves its input unchanged.
It cannot establish savings. The corpus replay uses fixed positive, negative
and missing controls. Native checks additionally require a suitable platform.

## Verify and review

```sh
python -B -m unittest scripts.tests.test_assurance_score -v
python -B scripts/assurance_corpus.py --native
python -B scripts/check.py
python -B -m unittest discover -s scripts/tests -v
```

Use a disposable offline checkout. Native failure, zero tests, skipped tests or
expected failures cannot pass. Windows alias coverage needs a suitable Windows
volume; an unavailable platform is blocked. Compare the replay with the checked-in
results and verify token and price totals per accepted task include delegated
usage and failed attempts. Check unknown usage, zero successes, critical false
passes and budget ceilings.

The handover reported 22 focused tests and independent review passed. Repeat on
this revision and retain results separately from full-suite results, which remain
unverified here. AH-6.9 live comparison stays paused until a real failure is
captured with its original prompt, authority, expected behavior and hidden
controls. Any integration and owner sign-off remain outstanding.
