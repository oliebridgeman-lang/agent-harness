# Install and update skills

Use Node 22.20 or newer, npm/npx, and Git. The examples use Skills CLI 1.7.0 and Codex. Choose a skill from the [catalog](skills.md) or list the current collection:

```sh
npx skills@1.7.0 add oliebridgeman-lang/agent-harness --list
```

## Pin a release in a project

Run inside the consuming project. This example installs `grill-me` from the [published v0.1.0 release](https://github.com/jaki95/agent-harness/releases/tag/v0.1.0).

```sh
npx skills@1.7.0 add 'jaki95/agent-harness#v0.1.0' --skill grill-me --agent codex --copy
```

Tagged releases come from upstream `jaki95/agent-harness` and keep the `disable-model-invocation` setting that this fork removes (see [Install Harness](#install-harness)).

Commit the installed files and `skills-lock.json`. The CLI uses symlinks by default. Use `--copy` for independent project files.

**Upgrade or roll back.** Select a [published tag](https://github.com/jaki95/agent-harness/releases), substitute it for `v0.1.0` in the same command, and review the project diff. A project update preserves the installed tag:

```sh
npx skills@1.7.0 update grill-me --project
```

## Follow main

For a personal install that follows reviewed changes, run:

```sh
npx skills@1.7.0 add 'oliebridgeman-lang/agent-harness#main' --skill grill-me --agent codex --global
npx skills@1.7.0 update grill-me --global
```

For a project install, omit `--global` on `add` and use `--project` on `update`. Edit skills in the source repository. An update can replace edits made to installed copies.

## Install Harness

To get the bundled playbooks and scripts, select `harness` alone. Invoke it with `$harness` in Codex.

```sh
npx skills@1.7.0 add 'oliebridgeman-lang/agent-harness#main' --skill harness --agent codex --global
```

Harness looks up companion skills by name in the host catalog and reports any missing skill. For its full selection from this collection, use the same names for installation and updates. Run in Bash or Zsh:

```bash
harness_skills=(
  harness unslop technical-writing
  deslop no-comments interrogate
  show-me-your-work figure-it-out benchmark-checklist
  how why architect
  arena swarm control-ui
  control-cli principle-laziness-protocol principle-foundational-thinking
  principle-redesign-from-first-principles principle-attack-the-premise principle-subtract-before-you-add
  principle-minimize-reader-load principle-outcome-oriented-execution principle-experience-first
  principle-exhaust-the-design-space principle-build-the-lever principle-model-the-domain
  principle-boundary-discipline principle-type-system-discipline principle-make-operations-idempotent
  principle-migrate-callers-then-delete-legacy-apis principle-separate-before-serializing-shared-state principle-prove-it-works
  principle-fix-root-causes principle-sequence-verifiable-units principle-test-behavior-not-implementation
  principle-explain-the-number principle-guard-the-context-window principle-never-block-on-the-human
  principle-encode-lessons-in-structure
)
npx skills@1.7.0 add 'oliebridgeman-lang/agent-harness#main' --skill "${harness_skills[@]}" --agent codex --global
npx skills@1.7.0 update "${harness_skills[@]}" --global
```

The [Harness playbook index](../skills/harness/SKILL.md) links to the instructions for each task. Codex requires explicit invocation for Harness and permits implicit invocation for its routed skills. On other hosts, upstream `disable-model-invocation` settings can require explicit selection. On Claude Code 2.1.341 (headless runs, one run per probe), a skill with the setting is absent from the model's skill list and the Skill tool refuses a model-initiated call. A repeat on 2.1.345 gave the same result, and an install from this fork listed them all and the Skill tool loaded one of them. This fork removes the setting from all 46 skills that carry it upstream, so the model can select them in an install from this fork. `registry/skills.json` records the removal for each skill. To make a host apply a skill reliably, see [Enforce skills by host](skill-enforcement.md).

## Check prerequisites for the work you want to do

Installation supplies runtime instructions and bundled helpers. The project and host supply tools, permissions, and accounts.

| Workflow | What to have available |
| --- | --- |
| [Feature](../skills/harness/playbooks/feature.md), [review](../skills/interrogate/SKILL.md), and [investigation](../skills/how/SKILL.md) | Host delegation for independent work. UI and CLI verification need a running project and its browser or terminal driver. Historical investigations use Git and authenticated `gh`. The [Bug fix playbook](../skills/harness/playbooks/bug-fix.md) can use a separately installed `tdd` skill. |
| [Plan and acceptance checks](../skills/harness/references/acceptance-record.md) | Node 22.20+, Git, and the project's declared verification commands. [Isolated verification lanes](../skills/harness/references/isolated-lanes.md) require Linux and Python 3.10+. |
| [Queue recovery](../skills/harness/references/queue-recovery.md) and [unattended audits](../skills/harness/references/audit-registration.md) | Git, Python 3.10+, and authenticated `gh` for PR state. Unattended audits require a supported host scheduler and adapter. The package includes the manual recovery path. |
| [Wayfinder](../skills/wayfinder/SKILL.md) | A host `Skill` tool, `grilling`, `domain-modeling`, `research`, `prototype`, and a tracker configured for Wayfinding operations. Research tickets also need subagents, Git branches, and push access. |
| [Retro](../skills/retro/SKILL.md) | A host `Skill` tool, the separate `writing-for-agents` skill, and access to session evidence. |
| [Statechart](../skills/statechart/SKILL.md) | A TypeScript-capable runtime. TLA+ models use Java and TLC. Lean proofs use Lean 4.34.1 and Lake. Its launcher can obtain tools with mise and network access. Image rendering uses Pele. |
| [Create Formal Verification Skill](../skills/create-formal-verification-skill/SKILL.md) | Use a verifier suited to the property. For TLA+ models, install Statechart alongside the generator. |
| [Maintain Formal Verification Skill](../skills/maintain-formal-verification-skill/SKILL.md) | An existing project-local formal check, its verifier, and Git history for the code it covers. |
| [Agent Instruction Audit](../skills/agent-instruction-audit/SKILL.md) | Git, project build and test tools, isolated agent sessions with context and file-access records, and a separate judge model. |
| [Correct](../skills/correct/SKILL.md) and [Blast Radius](../skills/blast-radius/SKILL.md) | Project history, source, and executable checks. Blast Radius uses Arena for wide reviews and Unslop for its report. |
| [Maintain Verification Skill](../skills/maintain-verification-skill/SKILL.md) | A project-local verification skill with a feature map, a runnable app or CLI, and host delegation. The [generator](../skills/create-verification-skill/SKILL.md) writes to `.agents/skills/verify-<slug>/`. |

The CLI distributes each selected skill's directory. Repository maintenance scripts, the upstream registry, Statechart's test corpus, and review records stay with the source checkout. See the [Skills CLI documentation](https://github.com/vercel-labs/skills/blob/v1.7.0/README.md) for other agent selections.

## Host notes (fork-local)

Version 1, observed on Claude Code 2.1.341 on macOS. Unless a note says otherwise, it comes from headless probes in `dontAsk` mode with one model, project-only settings, and one run per probe. Refusals in that mode may come from the mode, not from a rule. Other hosts, versions, and models are unverified. Recheck the notes after a host upgrade.

- **Read-only roles.** [Harness](../skills/harness/SKILL.md) preserves read-only roles where prescribed, and [Interrogate](../skills/interrogate/SKILL.md) keeps the target checkout read-only. Prefix deny rules do not make a role read-only. With `Bash(touch:*)` denied and `env`, `sh`, and `python3` allowed, `env touch` was refused. `sh -c "touch ..."` and a `python3` one-liner completed without error. A delegate defined with only the Read tool could not write: `No such tool available: Write`. Remove the write tool, the shell, and the interpreters from a role that needs no execution. Only the write-tool removal was tested. A role that must run commands, such as an Interrogate adversary running repros, keeps the shell. For that role, rely on its instructions and on a sandbox or a disposable copy.
- **Acceptance and delegate worktrees.** `acceptance run` fails with "actual worktree is dirty" when `git status --untracked-files=all` lists anything. In one run, a delegate with worktree isolation wrote a file. The host kept that worktree and its branch under `.claude/worktrees/` in the project root, untracked. In a no-model simulation with `git worktree add`, a worktree at that path made `acceptance run` fail. The two results were not run together, so the combined effect is inferred. The [vendor documentation](https://code.claude.com/docs/en/worktrees), read 2026-12-14, says the host can remove a subagent's worktree as soon as it finishes with a clean `git status` and no new commits. Ignored files do not count as work. The default acceptance store would go with it. To keep such a delegate's acceptance evidence, pass the same `--store` folder outside the repository to each of its acceptance commands. `acceptance check` accepts that record only from the same worktree path, so run acceptance again in any other checkout. Before every acceptance run, merge or apply each delegate's branch. Then remove its worktree with the [worktree cleanup playbook](../skills/harness/playbooks/worktree-cleanup.md). Do not add an entry for `.claude/worktrees/` to `.git/info/exclude`. It is persistent and hides later delegate worktrees from the dirty check.
- **Retro.** [Retro](../skills/retro/SKILL.md) reads "session logs on this machine". With persistence on, this host writes them to `~/.claude/projects/<project-slug>/*.jsonl`. The records include the fields `accountUuid` and `organizationUuid`. These field names come from a structure-only scan of earlier persisted sessions; their host version was not recorded. Do not paste raw record lines into a retro. Redaction and retention were not tested.
- **Instruction files.** When a project held both `CLAUDE.md` and `AGENTS.md`, only the `CLAUDE.md` content reached the agent. `AGENTS.md` loaded when it was the only file. In a project with both files, put required rules in `CLAUDE.md`.

## Optional: limit what agents can change

A script once ran a recursive delete with an empty variable and removed files outside its folder. A role description such as "read-only" does not stop that. Harness changes no settings and needs none of this.

For Claude Code, turn on the built-in sandbox in your user settings with `sandbox.enabled`. If tests start local servers, also set `sandbox.network.allowLocalBinding` (macOS). Servers started this way may be reachable from other machines, and a local service without a login could act outside the sandbox. In auto mode, Claude can rerun a blocked command outside the sandbox without asking you. Setting `sandbox.allowUnsandboxedCommands` to `false` prevents that.

```json
{
  "sandbox": {
    "enabled": true
  }
}
```

Two ways to separate delegates:

1. **Everyday: a worktree per delegate**, through the host's own isolation. Delegates share one sandbox. It stops shell commands from changing most files outside the project, but a delegate's script can still change the main checkout and other delegates' worktrees.
2. **Long or risky work: one session per worktree**, for example `claude --worktree <name>`. The sandbox then also blocks shell changes to files in the main checkout and other worktrees. You start each session and combine the results yourself.

The sandbox does not limit Claude's file tools or most reads, and is not enough alone for [fully unattended runs](https://code.claude.com/docs/en/sandbox-environments). Commit often. Worktrees share branches and Git history. Codex has its own sandbox and approvals, which were not tested here.

This section follows the vendor pages on [sandboxing](https://code.claude.com/docs/en/sandboxing) and [worktrees](https://code.claude.com/docs/en/worktrees). One test on macOS (Claude Code 2.1.346, auto mode, sandbox on, `allowUnsandboxedCommands` off, session opened at the repository root) matched both descriptions, and commits worked in both. Deletes, Linux, Windows, local ports, and other permission modes were not tested.
