---
name: agent-instruction-audit
description: Audit a repository's agent instructions, replace enforceable prose with checks, and use blinded ablation to decide what to keep.
---

# Agent instruction audit

Use for repository-wide audits of agent-facing text. A complete audit needs Git, the project's build and test tools, a runner that can isolate fresh agent sessions and record their context and file access, and a separate judge model. If the runner, judge, or evidence is unavailable, finish the inventory and independently verified enforcement work. Report the experiment as incomplete and leave its candidate cuts pending.

## Inventory and enforce

1. Pin the starting commit and save the full instruction set before editing. Inventory every in-scope `AGENTS.md`, rule, skill file and resource, and agent-facing architecture, spec, or other doc. Include nested instructions and indirect includes. Record each file's relative path, byte size, and discovery path. Classify each distinct claim by source lines.
   - **Restates code or types.** Cite the source of truth and remove the duplicate.
   - **Mechanically enforceable.** Record the intended behavior and the code, type, lint, compiler check, or behavioral test that can enforce it.
   - **Irreducible judgment.** Keep only a concise candidate for the eval. Record the decision it guides.
2. Wire enforcement into the normal project checks before deleting the corresponding prose. Show that each new check rejects a representative violation and passes on valid behavior. Make one common code and check baseline for all conditions. Keep root instructions focused on decisions and constraints that automated checks cannot catch. Preserve required approval boundaries and documentation that people or tooling depend on.

## Preregister the experiment

Pick one or two representative real tasks with clear acceptance criteria and stress cases. Before any trial, save the task prompts, baseline and condition commits, expected context, worker model and settings, judge model, scoring rubric, probe suite, run order, invalid-run criteria, and prune rule.

Build three clean commits from the common baseline. Verify that the diffs between them contain only the instruction text and discovery metadata under test. Keep executable skill resources and all other code and checks identical.

| Condition | Agent-facing text available |
| --- | --- |
| A | Full instruction set captured at the start, including skills and supporting docs |
| B | Concise project domain facts and judgment retained as candidates |
| C | Minimal root instructions only, with zero skills, extra rules, or agent docs |

Use a fixed score scale and define how probe outcomes and judge points combine. A default rule on a 10-point scale is to take the median of three replicates per task and average the task medians with equal weight. Start with C, then compare B and A in that order. Keep a larger set only if it beats the smallest set retained so far by at least 2 points and satisfies the preregistered critical checks. Record any minimum score needed for a valid pruning decision. If the smallest set retained so far scores less than the required margin below the top of the scale, no larger set can win. Preregister a new run with harder tasks, or make no cut based on that comparison.

## Run and grade

1. Run three fresh isolated replicates per task and condition. Match prompts, worker settings, tools, permissions, budgets, and fixtures. Use disposable checkouts and profiles. Keep shared history, external skill catalogs, memory, other conditions, and prior runs out of reach. Save diffs and built artifacts under opaque run IDs.
2. Audit transcripts and available access logs for each run. Record which text the host injected, which skill descriptions it advertised, and which files the worker actually opened, including indirect reads. Mark uncertain exposure as unknown. Log leaks and handle affected runs by the preregistered invalid-run rule. Re-run infrastructure failures under that rule and retain scored task failures.
3. Strip branch names, SHAs, condition labels, run notes, and other experiment identifiers from the judging inputs. Give the separate judge only the task, frozen rubric, and anonymized diffs and built artifacts in randomized order. Run the same frozen probes against each saved output. Freeze scores before revealing the condition mapping.

## Report and prune

Publish the inventory, enforcement evidence, and scorecard with every replicate, probe and judge scores, task medians, exclusions, text bytes, and observed context use where measurable. List files never opened and identify which were injected or advertised. Cite outcomes where extra text helped or hurt. Report the limits of the tasks and distinguish condition-level evidence from evidence about individual instructions.

Apply the preregistered cut to the evaluated text, clean stale links and skill registrations, and rerun the normal checks on the final tree. Keep files required by tooling through its supported configuration. Encode recurring failures as checks. If a group result leaves an individual instruction's value unresolved, record that limit and use a targeted ablation before making a claim about the instruction.
