# Upstream investigation backlog

**Snapshot date:** 2026-12-21

This branch records the proposed upstream capability reuse, federation and dependency governance investigation from the [Assessing Upstream Repositories conversation](chatgpt-conversation://6b267ffa-e9dc-83eb-8e75-39ed33cf0e13). The [roadmap](ROADMAP.md) tracks one cross-cutting P1 investigation and seven separately deliverable repository reviews.

## Structure

- `tickets/upstream/anthropics/1.0.md` — parent investigation and shared assurance/decision contract.
- `tickets/upstream/anthropics/1.1.md` through `1.7.md` — repository-specific investigations in priority order.
- Keep each future evidence record beside its ticket (for example, `1.1-evidence.md`), with pinned source locators and reproducible receipts. Update the roadmap row when evidence changes its status or next action.

The numbering uses the AH-UP prefix to distinguish this backlog from the 44-ID AH roadmap in the existing grouped snapshot (`codex/grouped-issues-2026-12-07`, commit `6f5b370`, `.scratch/issues/ROADMAP.md`). References to AH IDs in these tickets point to that snapshot; its priorities, dependencies and evidence limits still apply.

## Baseline and scope

The ticket branch starts at the same upstream source baseline as the grouped snapshot, `030f5576d74015dfbf952b9951cb5282572e12c4` (jaki95/agent-harness, PR #62). The historical evaluation pin and Gate 0 hold in AH-0.7 are separate and must be carried forward for any comparison. The branch base is a reproducible planning reference; establish the agreed evaluation pin and host versions before drawing comparative conclusions.

The seven public repository READMEs were opened on 2026-12-21 to establish their advertised contents and candidate paths. Their moving-head pages are preliminary source discovery. Each ticket requires immutable source revisions and actual code/manifest/license inspection before conclusions. There are no new runtime dependencies, skills, registry entries, host installations, approved experiments or monitoring subscriptions implied by these tickets.

Use the parent's six investigation questions and evidence contract for every source review. Static review may proceed against frozen snapshots. Any controlled execution must meet the existing AH-0.7 readiness conditions, preserve approved isolation and human authority, and receive its own run approval. Source adaptations and tooling changes require a separate owner decision.
