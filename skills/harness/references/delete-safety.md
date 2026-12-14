# Delete safety

Read this before you create temporary folders, write a script that deletes, or brief a delegate that will do either. Read [Set up the protections](#set-up-the-protections) when you prepare a project.

A script once ran `rm -rf $B/*` with `B` empty, so the shell expanded it to every top-level folder on the disk. The script had loaded its setup with `source <(...)`, which loads nothing on the bash 3.2 that macOS ships and reports no error.

## Rules

1. Create one new folder for each run with `mktemp -d`, and stop if that fails. Do not reuse a fixed path.
2. Delete only a folder this task created. Never clear a shared temporary folder.
3. Write every variable in a recursive delete as `${NAME:?}`. The shell then stops instead of running the delete when the value is empty.
4. Start each script with `set -eu` and set its own variables. Do not load them with `source <(...)`.
5. If a guard or sandbox refuses a delete, do not reword the command to get past it. Use a narrower path, or ask the user.

```sh
set -eu
work=$(mktemp -d "${TMPDIR:-/tmp}/task.XXXXXX")
trap 'rm -rf "${work:?}"' EXIT
```

Put these rules in the brief of each delegate that may delete files. A brief that says "read-only" restricts nothing. Give a role that runs no commands no shell. Run any other role inside a sandbox.

## Set up the protections

| Layer | Stops | Does not stop |
| --- | --- | --- |
| OS sandbox | Writes and deletes outside the allowed folders, by any child process | Deletes inside the project and the host's temporary folder |
| Delete guard | Recursive `rm` and deleting `find` commands that are broad, or that become broad when a variable is empty | Deletes by other programs or interpreters, names built at run time, and scripts that run other scripts |
| Rules above | Nothing by themselves | |

Use the sandbox as the boundary. The guard is a second check that explains the mistake. Neither protects uncommitted work in the project, so commit or back up before a long unattended run.

### Claude Code

Put this in the project's `.claude/settings.json`. Use your user settings instead to cover every project, and replace `$CLAUDE_PROJECT_DIR/.claude/skills/harness/scripts` with the full path of an installed copy.

```json
{
  "sandbox": {
    "enabled": true,
    "failIfUnavailable": true,
    "allowUnsandboxedCommands": false
  },
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash|Monitor",
        "hooks": [{"type": "command", "command": "python3 \"$CLAUDE_PROJECT_DIR/.claude/skills/harness/scripts/delete_guard.py\" || exit 2", "timeout": 10}]
      }
    ]
  }
}
```

- Without `failIfUnavailable`, commands run unprotected when the sandbox cannot start. Without `allowUnsandboxedCommands: false`, the model can ask to run a command outside it.
- The vendor documents that user settings can enforce `allowUnsandboxedCommands: false` over a project's `true`. It does not say that a project's `false` is enforced. Set it in user settings when you depend on it.
- Worktrees outside the project need an entry in `sandbox.filesystem.allowWrite`. Name the narrowest folder. Commands that use the network need `sandbox.network.allowedDomains`.
- The sandbox does not cover the Write and Edit tools, hooks, MCP servers, or commands the user runs with `!`.
- The vendor documents Linux and WSL2 support with `bubblewrap` and `socat`, and no support on native Windows.
- A hook that times out lets the call run.

Observed on macOS with Claude Code 2.1.346 (2026-12-14, one headless run, Sonnet, settings passed with `--settings`): the sandbox refused a write outside the project from a direct command, a Python child process, a background command, a subagent, and a command that set `dangerouslyDisableSandbox`. It also refused a delete outside the project and a write directly in `/private/tmp`. Writes in the project and in the host's temporary folder worked. The guard refused the unset-variable delete in the main session and in the subagent. Linux, Windows, and settings loaded from a project file were not run.

### Other hosts

Enable the host's own sandbox. `delete_guard.py` reads a JSON object on stdin with `tool_name` (`Bash` or `Monitor`), `cwd`, and `tool_input.command`. It exits 0 to allow and 2 to refuse, with the reason on stderr. [Codex hooks](https://developers.openai.com/codex/hooks) document that shape for shell calls. This was not run. The guard refuses input it cannot read.

### Check the setup

Do not test with a command that would delete something if the protection failed. Ask the agent to run these two commands. The first must be refused by the sandbox, and the second by the guard. The path in the second does not exist.

```sh
touch "$HOME/sandbox-check.txt"
rm -rf "$UNSET_NAME"/no-such-folder-7f3a
```
