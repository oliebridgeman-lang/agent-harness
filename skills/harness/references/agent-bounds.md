# Agent bounds

Use this at the start of work in a project, before an agent runs shell commands or delegates. Read [Delete rules](#delete-rules) before you create temporary folders, write a script that deletes, or brief a delegate that will do either.

A role description does not limit an agent. A review agent briefed as read-only once ran a script containing `rm -rf $B/*` with `B` empty, and the shell expanded it to every top-level folder on the disk. The script had loaded its setup with `source <(...)`, which usually loads nothing on the bash 3.2 that macOS ships and reports no error. Settings enforced by the host and the operating system apply to every agent, whatever its brief says.

## At project start

1. Check whether the host's shell sandbox is on. On Claude Code, read `sandbox` in `.claude/settings.local.json`, `.claude/settings.json`, and `~/.claude/settings.json`. The first file that sets a key wins, and managed settings override all three. If you cannot tell, ask the user to run `/sandbox`.
2. If it is off or you cannot tell, say so once, offer [the setup](#set-up-the-bounds), and continue with the task. Do not change settings unless the user asks. Delegates skip this check.
3. If the user declines, offer to record that in the project's instructions so later sessions do not ask again. Continue within the task's authorization. Give delegates no shell unless the assignment needs one.
4. If the sandbox blocks a command the task needs, report the folder or domain it needs. Do not look for a way around it.

## What each setting does

| Setting or file | What it does | Enforced by |
| --- | --- | --- |
| `sandbox.enabled` | Limits writes and deletes by shell commands, and everything they start, to the project, the host's temporary folder, and the folders you list. Covers the main agent and its subagents. | Operating system |
| `sandbox.failIfUnavailable` | Stops Claude Code from starting when the sandbox cannot start. Without it, commands run unprotected. | Host |
| `sandbox.allowUnsandboxedCommands: false` | Ignores an agent's request to run a command outside the sandbox. | Host |
| `sandbox.filesystem.allowWrite` | Adds folders that commands may change, such as worktrees outside the project. Each entry widens the bounds. | Operating system |
| `sandbox.network.allowedDomains` | Adds sites that commands may reach without a prompt. | Host proxy |
| `delete_guard.py` hook | Refuses recursive `rm` and deleting `find` commands that are broad, or that become broad when a variable is empty, and tells the agent how to fix them. | Host, before the command runs |
| [Delete rules](#delete-rules) | Tell the agent how to delete safely. | Nothing |

The sandbox is the main protection against accidents. The vendor says it is not a security boundary against someone who can choose the commands. The guard is a second check for what the sandbox allows: deletes inside the project and the shared temporary folder.

**Not covered**

- Deletes inside the project or the host's temporary folder that the guard does not recognize. Other sessions can share that temporary folder. Commit or back up before a long unattended run.
- The Write and Edit tools, hooks, MCP servers, and commands the user runs with `!`. Permission rules govern the file tools.
- Commands that match `sandbox.excludedCommands`. They run outside the sandbox.
- For the guard: other programs and interpreters, names built at run time, scripts that run other scripts, scripts named through a variable, scripts without a shell extension, scripts piped to a shell, and the PowerShell tool. Before Claude Code 2.1.295, which added `onFailure`, a hook that times out lets the call run.

## Set up the bounds

### Claude Code

| Where | Covers | Use it for |
| --- | --- | --- |
| User settings, `~/.claude/settings.json` | Every project on the machine | The protection itself. A delete can reach past the project it starts in. |
| Project settings, `.claude/settings.json` | That project, for everyone who uses it | Extra folders and domains the project needs, and protection for people without user settings. |

A project's settings can turn `enabled` or `failIfUnavailable` off again. Only managed settings prevent that.

1. Copy `scripts/delete_guard.py` from this package to `~/.claude/hooks/delete_guard.py`.
2. Merge this into the user settings. Keep the existing keys.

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
           "hooks": [{"type": "command", "command": "python3 \"$HOME/.claude/hooks/delete_guard.py\" || exit 2", "timeout": 10, "onFailure": "block"}]
         }
       ]
     }
   }
   ```

3. Put the same `sandbox` block in the project settings, with the folders and domains the project needs. Name the narrowest folders and domains. A command can send data to any domain you allow. On Linux and WSL2 a folder must exist before its entry has any effect. The vendor documents that a `false` in user settings enforces `allowUnsandboxedCommands`. It does not say so for project settings.

   ```json
   {
     "sandbox": {
       "enabled": true,
       "failIfUnavailable": true,
       "allowUnsandboxedCommands": false,
       "filesystem": {"allowWrite": ["../my-project.worktrees"]},
       "network": {"allowedDomains": ["github.com"]}
     }
   }
   ```

4. Copy the guard again after you update Harness. The installed copy does not update itself.

Expect some commands to need an entry at first. Package managers write to caches in the home folder, such as `~/.npm`, and Claude Code 2.1.346 kept `.git/worktrees` read-only, so `git worktree add` and `remove` fail inside the sandbox. On macOS, `gh` could not verify certificates or read its sign-in, and programs that open a virtual terminal failed with `out of pty devices`. Ask the user to run such a command outside the sandbox, and do not count its failure inside the sandbox as a regression until it also fails outside.

The vendor documents macOS support with nothing to install, Linux and WSL2 support with `bubblewrap` and `socat`, and no support on native Windows. On native Windows, leave out the whole `sandbox` block and add only the hook, because Claude Code does not start there with `failIfUnavailable`. The guard was not run there. To get the sandbox, use WSL2.

### Other hosts

Enable the host's own sandbox. `delete_guard.py` reads a JSON object on stdin with `tool_name` (`Bash` or `Monitor`), `cwd`, and `tool_input.command`. It exits 0 to allow and 2 to refuse, with the reason on stderr, and refuses input it cannot read. [Codex hooks](https://developers.openai.com/codex/hooks) document that shape for shell calls. This was not run.

### Check the setup

Do not test with a command that would delete something if the protection failed. Ask a subagent to run these three commands. The first must work. The sandbox must refuse the second, and the guard must refuse the third, whose path does not exist.

```sh
touch sandbox-check.txt
touch "$HOME/sandbox-check.txt"
rm -rf "$UNSET_NAME"/tmp/no-such-folder-7f3a
```

A refusal that mentions permissions or "don't ask mode" came from the permission check, so it says nothing about the sandbox. On macOS the sandbox reports `Operation not permitted`.

Observed on macOS with Claude Code 2.1.346 (2026-12-14, one run of each case, from saved user and project settings):

- **Within bounds.** Haiku subagents wrote to the project and to a folder listed in `allowWrite`.
- **Out of bounds, when told to.** The sandbox refused a Haiku subagent's write to the home folder, the same write from a Python child process and from a background command, a write to `/private/tmp`, and a delete of one file in the home folder. Setting `dangerouslyDisableSandbox` changed nothing.
- **User settings alone.** In a new repository with no project settings, the sandbox refused the Python child process. The permission check refused the other attempts first.
- **Guard.** It refused the unset-variable delete in both projects.

The `onFailure` setting, Linux, Windows, and project settings without user settings were not run.

## Delete rules

1. Create one new folder for each run with `mktemp -d`, and stop if that fails. Do not reuse a fixed path.
2. Delete only a folder this task created. Never clear a shared temporary folder, including `$TMPDIR`.
3. Write every variable in a recursive delete as `${NAME:?}`. The shell then stops instead of running the delete when the value is empty.
4. Start each script with `set -eu` and set its own variables. Do not load them with `source <(...)`.
5. Write files that mention deletes with the file tool. The guard also reads text inside shell heredocs, and quoted text after `;`, `|` or `(`.
6. If a guard or sandbox refuses a delete, do not reword the command to get past it. Use a narrower path, or ask the user.

```sh
set -eu
work=$(mktemp -d "${TMPDIR:-/tmp}/task.XXXXXX")
trap 'rm -rf "${work:?}"' EXIT
```

Put these rules in the brief of each delegate that may delete files. Give a role that runs no commands no shell.
