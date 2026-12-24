# <img src="docs/assets/agent-harness-logo.png" alt="agent-harness" width="480">

Portable agent skills, scripts, and conventions maintained across projects.
Public skills are adapted deliberately, with sources and revisions tracked in [the registry](registry/skills.json).
Project-specific instructions stay in their projects.

**AH-6.2 and AH-6.3 · Separate review snapshot · 23 December 2026**

Keep independent claims when evidence is missing or policy changes. Revalidate previously untrusted reviews. Focused rechecks passed. Confirm all recovery and orchestration cases on this revision. [Current handover](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/assurance-review-2026-12-23/REVIEW-HANDOVER.md)

**[Reproduce this branch in a fresh checkout](REVIEW-SETUP.md)** · [AH-6.2](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/engineering-assurance-2026-12-22/.scratch/issues/tickets/6/6.2.md) · [AH-6.3](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/engineering-assurance-2026-12-22/.scratch/issues/tickets/6/6.3.md) · [Current ticket queue](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/engineering-assurance-2026-12-22/.scratch/issues/ASSURANCE.md) · [All implementation branches](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/engineering-assurance-2026-12-22/.scratch/issues/ASSURANCE-BRANCHES.md) · [Agent checkpoints](https://github.com/oliebridgeman-lang/agent-harness/blob/codex/assurance-review-2026-12-23/REVIEW-HANDOVER.md#agent-checkpoints)

## Install skills

This repository is public. Installation requires Node 22.20 or newer, npm/npx, and Git.
List the available skills, then install a selected skill from `main` inside your target project:

```sh
npx skills@1.7.0 add oliebridgeman-lang/agent-harness --list
npx skills@1.7.0 add 'oliebridgeman-lang/agent-harness#main' --skill grill-me --agent codex
```

See [Installation and upgrades](docs/installation.md) for global installs, release pins, updates, and rollback.

## Use Harness

[Harness](skills/harness/SKILL.md) is the working mode for selective explanations, milestone updates, and task playbooks.
Invoke it with `$harness` in Codex or `/harness` on hosts with skill slash commands.
Routed skills require separate installation. Harness reports missing skills and continues with its own communication rules.

Browse the [skill catalog](docs/skills.md) for writing, review, investigation, design, control, and engineering skills.

## Fork customizations

This repository is a fork of [jaki95/agent-harness](https://github.com/jaki95/agent-harness), pinned to upstream commit `030f557`. It differs from upstream in these ways:

- **Install sources.** The `--list` and `#main` commands use this fork; tagged releases stay on upstream and keep the setting below. Harness also points missing routed skills at this fork. Why: installs from `main` should get the fork's changes, and upstream copies keep the setting below, so Claude Code cannot model-invoke them.
- **Model invocation.** The fork removes `disable-model-invocation: true` from the 46 skills that carry it, so Claude Code can model-invoke them; Harness routes 36 of them. Why: Claude Code 2.1.341 and 2.1.345 hid flagged skills from the model and refused its calls. The removal also affects other hosts that read the field: per vendor documentation (documented, unverified here), Cursor and GitHub Copilot may then use these skills automatically. `scripts/check.py` fails if the setting returns. Recorded per skill in [the registry](registry/skills.json); see [Install Harness](docs/installation.md#install-harness).
- **Host notes.** "Host notes (fork-local)" in [Installation and upgrades](docs/installation.md#host-notes-fork-local) records Claude Code behavior for read-only roles, worktrees, Retro logs and instruction files. Why: the repository did not document these Claude Code behaviors, and each one led to an observed agent mistake, such as treating deny rules as read-only containment.
- **Content and routing checks.** `scripts/check.py` also fails on Harness bold skill names that resolve to no skill, and on skill text with broken links, home paths, credentials or long descriptions. Why: upstream let these pass silently.
- **Guard tests.** Added tests pin the acceptance, PR publish and release guards, and `scripts/tests/test_workflows.py` pins the CI gate structure. Why: those guards could be removed without a failing test.
- **Portability fixes.** Test fixtures resolve temp-root symlinks, the platform-independent `run_lane` tests run on every OS, and the adoption guards in `templates/upstream-operator/upstream-adoption.yml` exit with explicit messages. Why: on macOS the fixtures kept the symlinked temp path while the code returns canonical paths, and bash 3.2 does not stop on a failed bare `[[ ... ]]` guard under `errexit`, so invalid inputs reached the worker. Run on macOS: `scripts/tests` and `npm run test:statechart`. Linux and bash 4.1 or later were not rerun.
- **Gate scope.** The [Check the repository](#check-the-repository) section names the CI reference environment and treats an unconfirmed local failure as a regression. Why: a local pass on one OS is not the merge gate.
- **CI.** GitHub Actions has not run on this fork, by operator decision; enabling only `check.yml` is a deferred follow-up. Why: the fork has no CI result to cite, so changes were verified on macOS only, and Ubuntu and Windows are unverified.
- **Skill enforcement guide.** [Enforce skills by host](docs/skill-enforcement.md) says which assurance each of Claude Code, Codex, Cursor, and GitHub Copilot gives (explicit invocation, hook gate, or model routing) and how to configure it in a project. Why: the removed header lets Claude Code route to skills, but routing is best effort, and no document said how to make a host apply a skill reliably.
- **Optional protection guidance.** [Optional: limit what agents can change](docs/installation.md#optional-limit-what-agents-can-change) suggests the host sandbox and a worktree per delegate, and `skills/harness/SKILL.md` has one matching bullet. Why: an agent script deleted files outside its folder, and the earlier project-start check and delete guard obstructed ordinary work.
- **Cleanup and acceptance errors.** At the end of a task, Harness removes the worktrees and temporary files that the task created. The acceptance check names the dirty paths and the remedy. Why: delegate worktrees were left behind, and agents hid them with ignore entries to pass the check.
- **Planning tree.** `.scratch/issues/` holds the fork's issue backlog and roadmap. Why: it tracks fork work and is not part of any skill.

## Check the repository

Run from the repository root with Python 3.10 or newer:

```sh
python3 scripts/check.py
python3 -m unittest discover -s scripts/tests
```

For Skills CLI compatibility, use Node 22.20 or newer:

```sh
npm ci --ignore-scripts
npm run test:skills
```

The CLI test uses temporary fixtures and project-local installations.

CI runs these four commands on `ubuntu-latest` with Python 3.10 and Node 22 ([workflow](.github/workflows/check.yml)). That environment is the reference for the gate. Report a local failure on another operating system anyway. Until you confirm it on the CI environment or against a recorded baseline, treat it as a regression. The rules in [AGENTS.md](AGENTS.md) and the skill text depend on the agent and on review, unless a check enforces them. `scripts/check.py` enforces only some skill-text rules. [adapting-skills.md](docs/adapting-skills.md) and [registry.md](docs/registry.md) state what the checker does not validate.

For Statechart changes, run `npm run test:statechart` on Linux with Python 3.10+ and Node 22.20+. It tests the CLI, TLA+ statecharts, and Lean proof charts against recorded fixtures. It runs offline and needs no Java installation. The upstream test corpus lives in [tests/statechart/test](tests/statechart/test/). Keep upstream test updates there and runtime updates in [skills/statechart/scripts](skills/statechart/scripts/). For the upstream test command, run `npm install --ignore-scripts --no-package-lock` and `npm test` from `tests/statechart/`. PR CI also runs `node --test tests/statechart/acceptance.test.ts` against real tools. To reproduce it, set `LEAN_SYSROOT` to Lean 4.34.1 and `TLA2TOOLS` to the TLC 1.7.4 jar, with Java on PATH.

## Maintain the collection

Runtime content lives in `skills/`. Sources and customizations live in `registry/skills.json`.
Use these guides for maintenance:

- [Adapt a skill](docs/adapting-skills.md).
- [Track upstream sources](docs/registry.md).
- [Monitor external skill updates](docs/monitoring-upstream.md).
- [Set up issue-driven adoption and follow an approval through merge](docs/upstream-operator.md).
- [Keep shared assets portable](docs/portability.md).
- [Version and release the collection](docs/versioning.md).
- [Agent maintenance instructions](AGENTS.md).
