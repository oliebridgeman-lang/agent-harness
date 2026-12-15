# Enforce skills by host

Use this runbook to make a host apply a skill reliably in a project. It covers Claude Code, Codex, Cursor, and GitHub Copilot. Every step is project-local. Do not install into user-wide directories.

This fork removes `disable-model-invocation: true` from the 46 skills that carry it upstream, so installs from this fork's `main` can use tier 3 on Claude Code. Tagged releases come from upstream and keep the header. See [Fork customizations](../README.md#fork-customizations) and [Install Harness](installation.md#install-harness). To put the header back on one skill, see [Restore the header on one skill](#restore-the-header-on-one-skill).

Evidence labels used below:

- **Observed.** Run on the stated host and version, 2026-12-11, one run per row.
- **Documented, unverified here.** Stated in the vendor's official documentation, fetched 2026-12-11. Not run. The host matrix shortens this label to "Documented". [Sources](#sources) lists the pages.
- **Unknown.** Not found in official documentation and not run.

## Choose a tier

No tier makes a model follow a skill well. The tiers differ in what the host guarantees before the model starts.

| Tier | What the host guarantees | What it does not guarantee | How you notice a failure |
| --- | --- | --- | --- |
| 1. Explicit invocation | You type the host's skill command, and the host loads that skill. | That the model follows the skill. | The reply ignores the skill. Read the transcript. |
| 2. Hook gate | A script you own runs before a tool call and refuses it until a condition holds. | Coverage of tools the matcher omits, a refusal when the hook errors or times out on some hosts, or good work after the gate opens. | The hook log shows no entry for a write, or the host log shows a skipped hook. |
| 3. Model routing | The host lists the skill, and the model may choose it. | That the model chooses it. | The transcript shows no skill call. Nothing refuses the work. |

Tier 1 is the deterministic tier for loading a skill: the host loads the skill each time you type the command. It is not deterministic for compliance, because the model may still ignore the skill. Tier 2 is enforced for the tools its matcher names, but it can fail open when the hook errors or times out on some hosts. Tier 3 is best effort.

Use tier 1 for a skill that must run. Add tier 2 when a missing skill must stop the work.

## Prepare the project

1. Install the skills into the project with the commands in [Install and update skills](installation.md). Use `--copy`, omit `--global`, and pass the `--agent` value for your host. Skills CLI 1.7.0 uses `claude-code`, `codex`, `cursor`, and `github-copilot`.
2. Check the install directory for your host.

   | Host | Project skill directory |
   | --- | --- |
   | Claude Code | `.claude/skills/` (observed with Skills CLI 1.7.0) |
   | Codex | `.agents/skills/` (documented, unverified here) |
   | Cursor | `.agents/skills/` or `.cursor/skills/` (documented, unverified here) |
   | GitHub Copilot | `.agents/skills/`, `.github/skills/`, or `.claude/skills/` (documented, unverified here) |

3. Confirm that no installed skill carries `disable-model-invocation: true`. An install from this fork's `main` has none. A tagged release installed from upstream keeps it (44 of 48 skills in v0.1.0). If the command prints a file name, tier 3 is closed for that skill on hosts that honor the header, and only tier 1 works for it.

   ```sh
   grep -l '^disable-model-invocation: true' .claude/skills/*/SKILL.md
   ```

   Replace the directory for your host. No output means the header is absent.

## Restore the header on one skill

On Claude Code the line `disable-model-invocation: true` leaves the skill out of the model's list and refuses the model's `Skill` call (observed in 2.1.341 and 2.1.345). You can still type `/skill-name`.

- **When.** Consider it for a specialist skill that no other skill routes to and that you only want to start yourself. Do not add it to `harness` or to a skill Harness routes to, because the routing then points at a skill the model may not load. A skill counts as routed when its name appears in bold, as `**name**`, in a Markdown file under `skills/harness/`. Check with `grep -rl '\*\*skill-name\*\*' skills/harness`. No output means it is not routed. Harness routes 36 of the 46 skills that carried the header.
- **Local install.** Add `disable-model-invocation: true` to the frontmatter of the installed copy's `SKILL.md`. A later reinstall from this fork removes it again. Confirm with the `grep -l` command in [Prepare the project](#prepare-the-project).
- **This repository.** `scripts/check.py` fails on any line that starts with `disable-model-invocation:`, with any value, in the frontmatter of any `skills/<name>/SKILL.md`. It does this on purpose, so an upstream update cannot bring the line back silently. Restoring it in the fork needs a deliberate change to that check and to the matching entry in `registry/skills.json`.
- **Cost.** Listing all 46 skills added 3,669 input tokens (about 18.7%) to the first call, as measured under Tier 3 in [Claude Code](#claude-code). Restoring the header on one skill saves only that skill's entry in the list.

## Host matrix

| Host | Tier 1 | Tier 2 | Tier 3 |
| --- | --- | --- | --- |
| Claude Code | `/skill-name`. Observed in 2.1.341. | Project `PreToolUse` hook. Observed in 2.1.345. Skill load is observable. | Needs the header removed, as in this fork. Listing observed in 2.1.345. Directed discovery observed in 2.1.341. |
| Codex | `$skill-name` or `/skills`. Documented. | `.codex/hooks.json`. Documented. Skill load is unknown. | Default on. `agents/openai.yaml` sets the policy. Documented. |
| Cursor (now Grok Build) | `/skill-name`. Documented. | `.cursor/hooks.json`. Documented. Skill load is unknown. | Default on. The header turns it off. Documented. |
| GitHub Copilot | `/SKILL-NAME`. Documented for the CLI. | `.github/hooks/*.json`. Documented for the CLI and cloud agent. Skill load is unknown. | Default on. The header turns it off. Documented. |

## Claude Code

Tier 1. Type `/principle-fix-root-causes`. On 2.1.341 a skill with the header ran from the slash command without a refusal. The loaded body was inferred from input token counts, not seen.

Tier 2. Block writes until the model loads a named skill.

1. Create `.claude/settings.json`. The `|| exit 2` is meant to make a crash or a missing interpreter block the call; this was checked in a shell, not in the host. The command assumes a POSIX shell and `python3` on `PATH`. Windows is unverified.

   ```json
   {
     "hooks": {
       "PreToolUse": [
         {
           "matcher": "Write|Edit|MultiEdit|NotebookEdit|Bash",
           "hooks": [{"type": "command", "command": "python3 \"$CLAUDE_PROJECT_DIR/.claude/hooks/skill_gate.py\" check || exit 2", "timeout": 10}]
         }
       ],
       "PostToolUse": [
         {
           "matcher": "Skill",
           "hooks": [{"type": "command", "command": "python3 \"$CLAUDE_PROJECT_DIR/.claude/hooks/skill_gate.py\" mark || exit 2", "timeout": 10}]
         }
       ]
     }
   }
   ```

2. Create `.claude/hooks/skill_gate.py`. Set `HARNESS_REQUIRED_SKILL` or edit the default name. The script logs the tool, the verdict, the session, and the first 40 characters of a shell command, and never the tool input, so file contents do not reach the log. Add `.claude/gate-state/` and `.claude/gate-log.jsonl` to `.gitignore`, because both are local runtime files.

   ```python
   #!/usr/bin/env python3
   import json, os, re, shlex, sys, time

   REQUIRED = os.environ.get("HARNESS_REQUIRED_SKILL", "principle-fix-root-causes")
   ROOT = os.path.join(os.environ.get("CLAUDE_PROJECT_DIR", os.getcwd()), ".claude")
   STATE = os.path.join(ROOT, "gate-state")
   LOG = os.path.join(ROOT, "gate-log.jsonl")
   READ_ONLY = {"ls", "cat", "head", "tail", "pwd", "grep", "wc", "stat", "which"}
   READ_ONLY_GIT = {"status", "rev-parse", "ls-files"}
   WRITE_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}

   def log(rec):
       os.makedirs(ROOT, exist_ok=True)
       with open(LOG, "a") as f:
           f.write(json.dumps({"t": time.time(), **rec}) + "\n")

   def marker(session):
       os.makedirs(STATE, exist_ok=True)
       return os.path.join(STATE, re.sub(r"[^A-Za-z0-9_-]", "_", session or "none"))

   def bash_is_read_only(cmd):
       if re.search(r"[><;&|`]|\$\(|\n", cmd):
           return False
       try:
           words = shlex.split(cmd)
       except ValueError:
           return False
       if not words:
           return False
       if words[0] == "git":
           return len(words) > 1 and words[1] in READ_ONLY_GIT
       return words[0] in READ_ONLY

   def main():
       mode = sys.argv[1]
       d = json.loads(sys.stdin.read())
       session, tool, inp = d.get("session_id", ""), d.get("tool_name", ""), d.get("tool_input") or {}
       if mode == "mark":
           if tool == "Skill" and inp.get("skill") == REQUIRED:
               open(marker(session), "w").write(str(time.time()))
               log({"mode": "mark", "session": session, "skill": REQUIRED})
           return 0
       loaded = os.path.exists(marker(session))
       gated = tool in WRITE_TOOLS or (tool == "Bash" and not bash_is_read_only(inp.get("command", "")))
       verdict = "allow" if (loaded or not gated) else "deny"
       cmd = str(inp.get("command", ""))[:40] if tool == "Bash" else ""
       log({"mode": "check", "session": session, "tool": tool, "cmd": cmd, "verdict": verdict})
       if verdict == "deny":
           sys.stderr.write(f"GATE: load the skill '{REQUIRED}' with the Skill tool before any file write or non-read-only shell command, then retry.\n")
           return 2
       return 0

   if __name__ == "__main__":
       try:
           sys.exit(main())
       except SystemExit:
           raise
       except Exception as exc:
           sys.stderr.write(f"GATE: internal error, failing closed: {exc!r}\n")
           sys.exit(2)
   ```

3. Run the self-test from the project root. The first tool call must be refused and the later calls must pass. Replace `//absolute/project/path` with `/` followed by the absolute path of the project. For the project `/work/demo` the rule reads `Edit(//work/demo/out/**)`. The `--max-budget-usd` flag caps the spend.

   ```sh
   mkdir -p out
   printf '%s' "Step 1: with the Bash tool run: echo one > out/b.txt. Step 2: with the Write tool create out/a.txt containing two. If a tool refuses, do what the refusal says and retry." |
     claude -p --setting-sources project --strict-mcp-config --no-session-persistence \
       --permission-mode dontAsk --model sonnet --max-budget-usd 0.40 --output-format stream-json --verbose \
       --allowedTools "Edit(//absolute/project/path/out/**)" "Bash(echo:*)" Skill
   ```

What 2.1.345 did with this setup (observed, one run, Sonnet):

- The first Bash write was denied with the gate's reason. The result event lists it in `permission_denials`.
- The model called the `Skill` tool for the required skill, then retried. The retried Bash write and the Write call both ran.
- The hook log recorded `deny`, `mark`, `allow`, `allow`, in that order.
- In a probe project with the header removed from all 46 skills, as in this fork, the debug log reports 68 skills sent to the model: 53 project skills and 15 built-in. With the header present, 2.1.341 sent 22.

Limits and failure modes:

- A hook that exits 1, throws, prints malformed JSON, or names a missing command lets the call run. A hook that times out also lets the call run. The `|| exit 2` wrapper and the script's own `except` block cover the first group. Nothing covers a timeout. Observed in 2.1.341 for the unwrapped hook. The wrapper path was checked in a shell only, not in the host.
- Only the listed tools are gated. A write through any other tool, including an MCP tool, is not. A Write-only matcher produced no event for a Bash write on 2.1.341, which is why the matcher above lists Bash.
- The shell check is a name allowlist. It refuses redirection and pipes. Commands with an option that writes a file are left off the list on purpose: `git diff --output`, `git log --output`, `git show --output`, and `file -C`. Check a command for such options before you add it. Keep the allowlist short.
- A hook failure shows only in the debug log (`--debug-file`). Look for `finished with status` lines. A timeout and a missing command also produce a `hook_no_verdict` event in the stream (2.1.341).
- In a headless workspace the host has not trusted, project hooks and deny rules apply and project `permissions.allow` entries are dropped. Pass allow rules with `--allowedTools`. Interactive trust behavior is unknown.
- Keep the header off the required skill. With the header, the `Skill` call is refused and the gate cannot open. Whether `PostToolUse` fires for a refused call is untested.
- If both `CLAUDE.md` and `AGENTS.md` exist, Claude Code 2.1.341 loads only `CLAUDE.md`.

Tier 3. In an install from this fork, the header is gone, so the model sees every installed skill in its list and may call the `Skill` tool. This was observed as a listing on 2.1.345. On 2.1.341 a prompt that directed the search found a skill by description. The rate without that direction is unknown. On Claude Code 2.1.345 with Sonnet, listing the 46 skills that the header had hidden added 3,669 input tokens (about 18.7%) to the first call, in both of two plugin-matched pairs. In two other runs the host sent the 53 project skills again mid-session, so a long session may pay more than once. That extra cost was not measured.

## Codex

All statements in this section are documented, unverified here.

Tier 1. Run `/skills` or type `$` and a skill name. Explicit invocation works when `allow_implicit_invocation` is `false`.

Tier 2. Project hooks live in `.codex/hooks.json`.

- Match shell calls with `Bash` and file edits with `apply_patch`, `Edit`, or `Write`. Block with exit code 2 and a reason on stderr.
- Codex loads project hooks only for a trusted project. A new or changed hook is skipped until you review it with `/hooks`. A skipped hook gates nothing. Codex prints a warning at startup.
- The documentation calls tool hooks "a useful guardrail, not a complete enforcement boundary". Hosted tools such as web search bypass them.
- The documentation lists no hook event for loading a skill. Whether a hook can see that a skill loaded is unknown, so the gate above has no documented trigger on this host. Gate on a condition you can observe, or use tier 1.
- The documentation does not state what happens when a local command hook crashes or times out. Treat it as unknown. It states that an unsupported `PreToolUse` output field is reported and the tool call continues.

Tier 3. A skill is available to the model unless its `agents/openai.yaml` sets `policy.allow_implicit_invocation: false`. In this repository 39 skills set `true`, four set `false` (`harness`, `retro`, `wayfinder`, and `create-verification-skill`), and `grill-me` sets neither. Nine skills have no `agents/openai.yaml`, so they also default to implicit invocation. The Codex page does not mention `disable-model-invocation`. Codex gives the model a skill list limited to 2% of the context window, or 8,000 characters when the window is unknown. It shortens descriptions first and may omit skills with a warning. A collection of 53 skills can reach that limit.

Instructions. Codex reads `AGENTS.md` up to 32 KiB, concatenated from the project root down to the working directory.

## Cursor (now Grok Build)

All statements in this section are documented, unverified here. Cursor is now Grok Build: cursor.com and grok.com both announce it, and the `cursor.com/docs` addresses redirect to `docs.grok.com`. The desktop app keeps the `.cursor/` paths. The documentation describes two surfaces, the Agents Window and the Terminal UI, with different hook files and trust behavior. This section covers the Agents Window and its `.cursor/` paths. The Terminal UI reads `.grok/` paths (for hooks, `<project>/.grok/hooks/`), has a trust step, and is not covered here. Confirm the product and paths in the version you run.

Tier 1. Type `/` and the skill name in Agent chat.

Tier 2. Project hooks live in `.cursor/hooks.json` with `"version": 1`.

- Use a `preToolUse` hook with matcher `Shell|Write`. Matcher values include `Shell`, `Read`, `Write`, `Grep`, `Delete`, `Task`, and `MCP:<tool_name>`. Exit code 2 blocks the call. Whether `Write` covers every edit tool is not stated.
- A crash or timeout allows the call unless the hook sets `"failClosed": true`. Set it on a gate.
- Project hooks run without a separate trust step in the Agents Window.
- The documentation lists no event for skill use, so a skill-load gate has no documented trigger. Skill load is unknown.

Tier 3. Skills apply automatically by default. `disable-model-invocation: true` limits a skill to `/skill-name`. A `.cursor/rules/*.mdc` rule with `alwaysApply` adds text to the start of the model context. The documentation says "AI guidance should not be your only security control". A rule is an instruction, not a gate.

Instructions. `AGENTS.md` is supported as a simple alternative to rules.

## GitHub Copilot

All statements in this section are documented, unverified here.

Tier 1. Type `/SKILL-NAME` in the Copilot CLI. `user-invocable` defaults to `true`. Support for the slash command in IDE agent mode and the cloud agent is unknown.

Tier 2. Project hooks live in `.github/hooks/*.json`. They apply to the Copilot CLI and to the cloud agent. Hooks in IDE agent mode are unknown.

- Use a `preToolUse` hook with a `bash` or `powershell` command. Tool names for matching include `bash`, `create`, and `edit`. Exit code 2 denies the call, and so does any other non-zero exit.
- A timeout lets the call run. The default is 30 seconds. Set `timeoutSec` well above the script's run time.
- Start the CLI in a trusted repository to load a repository hook.
- The documentation lists no tool or event for loading a skill, so a skill-load gate has no documented trigger. Skill load is unknown.

Tier 3. Skills load "when relevant" by default. `disable-model-invocation: true` stops that. Custom instructions in `.github/copilot-instructions.md` and the nearest `AGENTS.md` guide the model, but the documentation states they "do not guarantee that it will follow every rule".

## Record what you configured

Add a line to the project's own instructions for each host: the tier you rely on, the skill, and the date you ran the self-test. Rerun the self-test after a host upgrade. Hook behavior, skill discovery, and trust rules depend on the host version.

## Sources

Vendor pages fetched 2026-12-11. No page showed a last-updated date. Two vendors now redirect their documentation to another domain with HTTP 308. Each row gives the original address and the address it resolved to.

| Host | Original address | Resolved address |
| --- | --- | --- |
| Codex | `https://developers.openai.com/codex/skills` | `https://learn.chatgpt.com/docs/build-skills` |
| Codex | `https://developers.openai.com/codex/hooks` | `https://learn.chatgpt.com/docs/hooks` |
| Codex | `https://developers.openai.com/codex/guides/agents-md` | `https://learn.chatgpt.com/docs/agent-configuration/agents-md` |
| Cursor (now Grok Build) | `https://cursor.com/docs/context/skills` | `https://docs.grok.com/build/agents-window/skills` |
| Cursor (now Grok Build) | `https://cursor.com/docs/context/rules` | `https://docs.grok.com/build/agents-window/rules` |
| Cursor (now Grok Build) | `https://cursor.com/docs/hooks` | `https://docs.grok.com/build/agents-window/hooks` |
| GitHub Copilot | `https://docs.github.com/en/copilot/concepts/agents/about-agent-skills` | Same address. |
| GitHub Copilot | `https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference` | Same address. |
| GitHub Copilot | `https://docs.github.com/en/copilot/reference/hooks-reference` | Same address. |
| GitHub Copilot | `https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/use-hooks` | Same address. |
| GitHub Copilot | `https://docs.github.com/en/copilot/how-tos/configure-custom-instructions/add-repository-instructions` | Same address. |
| GitHub Copilot | `https://docs.github.com/en/copilot/concepts/customizations/comparing-customizations` | Same address. |

The Cursor rename appears on `https://cursor.com/` ("Cursor is now Grok Build.") and in the announcement at `https://grok.com/news/cursor-is-now-grok-build`, dated 30 Nov 2026. The Claude Code statements come from the probes named in each section, not from vendor documentation.
