# Agent bounds

Use this at the start of work in a project, before an agent runs shell commands or delegates. Read [Delete rules](#delete-rules) before you create temporary folders, write a script that deletes, or brief a delegate that will do either. Read [Parallel delegates in worktrees](#parallel-delegates-in-worktrees) before a delegate commits in a worktree.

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
| `sandbox.filesystem.allowWrite` | Adds folders that commands may change, such as [a clone for parallel delegates](#parallel-delegates-in-worktrees). Each entry widens the bounds. | Operating system |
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

A project's settings can turn `enabled` or `failIfUnavailable` off again. Only managed settings prevent that. Claude Code reads `.claude/settings.json` from the folder where you open it, so open it at the repository root.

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

3. Put the same `sandbox` block in the project settings, with the folders and domains the project needs. Name the narrowest folders and domains. Put entries only you need in `.claude/settings.local.json`. A command can send data to any domain you allow. On Linux and WSL2 a folder must exist before its entry has any effect. The vendor documents that a `false` in user settings enforces `allowUnsandboxedCommands`. It does not say so for project settings.

   ```json
   {
     "sandbox": {
       "enabled": true,
       "failIfUnavailable": true,
       "allowUnsandboxedCommands": false,
       "filesystem": {"allowWrite": ["~/my-project-agents"]},
       "network": {"allowedDomains": ["github.com"]}
     }
   }
   ```

4. Copy the guard again after you update Harness. The installed copy does not update itself.

Expect some commands to need an entry at first. Package managers write to caches in the home folder, such as `~/.npm`. In Claude Code 2.1.346 the sandbox kept `.git/worktrees` of the repository the session was opened in read-only, so `git worktree add`, `remove`, and a commit from a linked worktree failed there. [Parallel delegates in worktrees](#parallel-delegates-in-worktrees) avoids that. On macOS, `gh` could not verify certificates or read its sign-in, and programs that open a virtual terminal failed with `out of pty devices`. Ask the user to run such a command outside the sandbox, and do not count its failure inside the sandbox as a regression until it also fails outside.

The vendor documents macOS support with nothing to install, Linux and WSL2 support with `bubblewrap` and `socat`, and no support on native Windows. On native Windows, leave out the whole `sandbox` block and add only the hook, because Claude Code does not start there with `failIfUnavailable`. The guard was not run there. To get the sandbox, use WSL2.

### Other hosts

Enable the host's own sandbox. `delete_guard.py` reads a JSON object on stdin with `tool_name` (`Bash` or `Monitor`), `cwd`, and `tool_input.command`. It exits 0 to allow and 2 to refuse, with the reason on stderr, and refuses input it cannot read. [Codex hooks](https://developers.openai.com/codex/hooks) document that shape for shell calls. This was not run.

### Parallel delegates in worktrees

Use this before a delegate commits in a worktree with the sandbox on. When the session is open in the project, the sandbox keeps the project's `.git/worktrees` read-only. Commits from its linked worktrees, including those the host creates under `.claude/worktrees/`, stop with `Unable to create '.../.git/worktrees/<name>/index.lock': Operation not permitted`. Adding the worktree folder to `allowWrite` does not open `.git/worktrees`. Use a separate clone, which keeps its own worktree metadata.

1. Check that `~/my-project-agents` is in `sandbox.filesystem.allowWrite` ([setup, step 3](#claude-code)). If it is not, ask the user to add it. Do not edit settings yourself.
2. From the main checkout, create the clone, or reuse it if it exists. Keep it outside the project, where the sandbox can refuse writes to `.git/config` and `.git/hooks`.

   ```sh
   git clone -c user.name="$(git config user.name)" -c user.email="$(git config user.email)" . ~/my-project-agents/clone
   ```

   The `-c` options copy the commit identity, because a clone leaves out local Git settings. First run `git config user.name` and `git config user.email` in the main checkout. If either prints nothing, ask the user. Do not make up an identity.

3. Make one worktree and branch per delegate. Replace `main` with the base branch. The clone's `origin` is the main checkout, so update that branch there first.

   ```sh
   git -C ~/my-project-agents/clone fetch origin
   git -C ~/my-project-agents/clone worktree add --no-track -b ticket-1 ~/my-project-agents/ticket-1 origin/main
   ```

4. Start one delegate and wait for its first commit, even if the task asks for parallel work, so a setup fault stops one delegate and not all of them. Then start the others together. If the commit fails, stop and report it.
5. Brief each delegate with its worktree path. It commits there and does not push.
6. From the main checkout, fetch each finished branch, then remove its worktree. Push and open PRs from the main checkout.

   ```sh
   git fetch ~/my-project-agents/clone ticket-1:ticket-1 &&
     git -C ~/my-project-agents/clone worktree remove ~/my-project-agents/ticket-1
   ```

   The fetch fails if `ticket-1` is checked out in the main checkout, or if the delegate rewrote commits you already fetched. Do not force it.

A clone also leaves out hooks, uncommitted changes, and ignored files such as `.env`. Copy what a delegate needs. `allowWrite` covers shell commands only, so the Write and Edit tools can still need permission for the folder. If the user does not approve the folder, run one ticket at a time in the main checkout.

Observed on macOS with Claude Code 2.1.346 (2026-12-14, one run per session): a Haiku subagent ran a script that made a clone and three worktrees in an allowed folder and committed in all three in parallel. With the session opened at the repository root, a write to the repository's own `.git/worktrees` was refused. With it opened in the folder above, that write was not refused. The fetch and remove commands ran only in a throwaway repository. The Write and Edit tools were not run in this layout.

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
- **Linked worktrees.** In a separate session, parallel agents could not commit in worktrees the host had created under `.claude/worktrees/`. Git failed on `.git/worktrees/<name>/index.lock`. The folder that session was opened in is inferred. A worktree folder listed in `allowWrite` was not run.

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
