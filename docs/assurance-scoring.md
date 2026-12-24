# Offline assurance scoring

The scorer replays independently graded synthetic receipts without a model or network. Run from the repository root.

```text
python scripts/assurance_score.py evaluations/assurance/scoring/sample-v1.json
python scripts/assurance_score.py evaluations/assurance/scoring/worked-v1.json
python -m unittest scripts.tests.test_assurance_score
python scripts/assurance_corpus.py
```

The published sample results beside the inputs include the SHA-256 of canonical policy, plan and receipts. The corpus names the starting revision and native regression test for each case. Its contract replay and guard-removal mutations exercise the public reference decisions. After integration, `python scripts/assurance_corpus.py --native` also runs those repository tests. Windows alias coverage requires a Windows host and suitable volume. An unavailable platform is blocked.

The frozen policy specifies the cases, comparator versions, repetitions, maximum attempts, resource ceilings, quality thresholds and fixed-corpus comparison. Freeze the trial plan before collecting receipts. Each planned attempt must have exactly one receipt. Each case is one independent task. A task passes when all repetitions eventually pass. First-pass success requires every repetition to pass on its first attempt. Disagreement compares eventual outcomes between repetitions.

Each receipt records direct usage in `modelCalls`, `inputTokens`, `outputTokens`, `cachedTokens` and `priceUsd`. Its `delegatedUsage` records the same fields for all descendant calls, including retries within that attempt. Count each call once. Use explicit zeros when there were no delegated calls and `null` for unknown measurements. Use `null` for the whole object when all delegated usage is unknown. Record elapsed time and human minutes for the whole attempt.

To replay original `offline-v1` receipts that lack `delegatedUsage`, run `python scripts/assurance_score.py <input.json> --migrate-v1`. The migration accepts only the original receipt shape and validates the full trial manifest. It leaves delegated usage unknown and never changes the input file. The report records the source revision under `migration.sourceInputRevision` and the migrated revision under `inputRevision`. Unknown delegated usage makes the comparison inconclusive and prevents token and price savings claims. Supply measured usage in the current receipt format to make a comparison.

All attempts contribute to resource totals, including failures and their delegated calls. Input and output tokens form the total. Cached tokens are a subset of input tokens and are reported separately. The scorer divides total tokens and price by independently accepted tasks. It compares these rates between arms. Missing measurements or zero accepted tasks leave the corresponding rate or savings undefined. Price savings require measured prices for both arms.

The decision applies only to the fixed synthetic corpus. It does not estimate population effects or authorize a live trial. A critical false pass rejects the candidate. A critical false pass in the baseline invalidates the comparison. A resource ceiling, missing required token or call measurement, or disagreement makes the comparison inconclusive. The scorer reports savings only when the quality and evidence requirements permit comparison. Native tests that fail, run zero tests, skip any tests or report an expected failure cannot pass. An expected failure is blocked with reason `native-test-expected-failure` and a nonzero command exit. The worked example has three candidate attempts across two tasks, one eventual success, zero first-pass successes and 600 tokens per accepted task. With zero successes, cost per success is undefined.

No comparator has demonstrably failed a realistic task in this corpus. AH-6.9's live comparison remains paused until a real failure is captured with its original prompt, declared authority, expected behavior and separate hidden controls. Keep the historical B0/B1/B2 protocol separate. A population claim needs a separately approved policy and uncertainty method.
