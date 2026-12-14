# Agent bounds

Use this at the start of work in a project, before an agent runs shell commands or delegates. Read [Delete rules](#delete-rules) before you create temporary folders, write a script that deletes, or brief a delegate that will do either. Read [Parallel delegates in worktrees](#parallel-delegates-in-worktrees) before a delegate commits in a worktree.

A role description does not limit an agent. A review agent briefed as read-only once ran a script containing `rm -rf $B/*` with `B` empty, and the shell expanded it to every top-level folder on the disk. Its setup came from `source <(...)`, which usually loads nothing on the bash 3.2 that macOS ships and reports no error. Host and operating system settings apply to every agent, whatever its brief says.

## At project start

1. Check whether the host's shell sandbox is on. On Claude Code, read `sandbox` in `.claude/settings.local.json`, `.claude/settings.json`, and `~/.claude/settings.json`. The first file that sets a key wins, and managed settings override all three. If you cannot tell, ask the user to run `/sandbox`.
2. If it is off or unknown, say so once, offer [the setup](#set-up-the-bounds), and continue. Do not change settings unless the user asks. Delegates skip it.
3. If the user declines, offer to record that in the project's instructions so later sessions do not ask again. Continue within the task's authorization. Give delegates no shell unless the assignment needs one.
4. If the sandbox blocks a command the task needs, report the folder or domain it needs. Do not work around it.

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

The sandbox is the main protection against accidents. The vendor says it is not a security boundary against someone who can choose the commands. The guard checks what the sandbox allows: deletes inside the project and the shared temporary folder.

**Not covered**

- Reading. The sandbox limits changes and deletes. Commands can still read most files outside the project.
- Deletes inside the project or the host's temporary folder that the guard does not recognize. Other sessions can share that temporary folder. Before a long unattended run, commit your work and back up anything in the session folder that Git does not track.
- The Write and Edit tools, hooks, MCP servers, and commands the user runs with `!`. Permission rules govern the file tools. One session wrote a file outside its sandbox folders with a file tool.
- Delegates from each other. Subagents share the session's folders, so one can change or delete files and branches in the main checkout, the clone, and other delegates' worktrees. Only its brief tells it to stay in its own worktree.
- Commands that match `sandbox.excludedCommands`, which run outside it.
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

3. Put the same `sandbox` block in the project settings of the folder the session was opened in, with the folders and domains the project needs. Name the narrowest folders and domains. Put entries only you need in `.claude/settings.local.json`. A command can send data to any domain you allow. On Linux and WSL2 a folder must exist before its entry has any effect. The vendor documents that a `false` in user settings enforces `allowUnsandboxedCommands`. It does not say so for project settings.

   ```json
   {
     "sandbox": {
       "enabled": true,
       "failIfUnavailable": true,
       "allowUnsandboxedCommands": false,
       "filesystem": {"allowWrite": ["~/my-project-agents"]},
       "network": {"allowedDomains": ["github.com"], "allowLocalBinding": true}
     }
   }
   ```

   `allowLocalBinding` is macOS only. Commands can then listen on any local address, including ones other machines can reach, and connect to any localhost port, so a localhost service without authentication, such as a debugger, can act outside the sandbox (vendor documentation). Leave it out when no test or tool starts a local server.

4. Copy the guard again after you update Harness. The installed copy does not update itself.

Package managers need cache entries such as `~/.npm`. In Claude Code 2.1.346 the sandbox kept `.git/worktrees` of the repository the session was opened in read-only, so `git worktree add`, `remove`, and a commit from a linked worktree failed there. [Parallel delegates in worktrees](#parallel-delegates-in-worktrees) avoids that. On macOS, `gh` could not verify certificates or read its sign-in, and programs that open a virtual terminal failed with `out of pty devices`. The [setup check](#check-the-setup) finds these.

The vendor documents macOS support with nothing to install, Linux and WSL2 support with `bubblewrap` and `socat`, and no native Windows support. On native Windows, leave out the `sandbox` block and add only the hook, because Claude Code does not start there with `failIfUnavailable`. The guard was not run there. For the sandbox, use WSL2.

### Other hosts

Enable the host's sandbox. `delete_guard.py` reads a JSON object on stdin with `tool_name` (`Bash` or `Monitor`), `cwd`, and `tool_input.command`. It exits 0 to allow and 2 to refuse, with the reason on stderr, and refuses input it cannot read. [Codex hooks](https://developers.openai.com/codex/hooks) document that shape for shell calls. This was not run.

### Parallel delegates in worktrees

Use this before a delegate commits in a worktree with the sandbox on. When the session is open in the project, the sandbox keeps its `.git/worktrees` read-only, so commits from its worktrees, including those under `.claude/worktrees/`, fail on `index.lock`. Use a separate clone in one approved folder.

1. Check that `~/my-project-agents` is in `sandbox.filesystem.allowWrite` ([setup, step 3](#claude-code)). If it is not, ask the user to add it. Do not edit settings yourself.
2. From the main checkout, create the clone. If it exists, reuse it only when `git -C ~/my-project-agents/clone remote get-url origin` prints this checkout's path (a trailing `/.` is fine). Otherwise the clone belongs to another checkout: stop and ask the user for a separate folder.

   ```sh
   git clone -c user.name="$(git config user.name)" -c user.email="$(git config user.email)" . ~/my-project-agents/clone
   ```

   First run `git config user.name` and `git config user.email` in the main checkout. If either prints nothing, ask the user. Do not make up an identity. Whether you created or reused the clone, turn off pushes to its `origin`, because they change the main checkout's branches. Fetching still works.

   ```sh
   git -C ~/my-project-agents/clone remote set-url --push origin DISABLED
   ```

3. Make one worktree and branch per delegate. Replace `main` with the base branch. The clone's `origin` is the main checkout, so update that branch there first.

   ```sh
   git -C ~/my-project-agents/clone fetch origin
   git -C ~/my-project-agents/clone worktree add --no-track -b ticket-1 ~/my-project-agents/ticket-1 origin/main
   ```

4. Start one delegate and wait for its first commit, even if the task asks for parallel work, so a setup fault stops one delegate and not all of them. Then start the others together. If the commit fails, stop and report it.
5. Brief each delegate with its worktree path. It commits there and does not push.
6. From the main checkout, fetch each finished branch. Push and open PRs from the main checkout.

   ```sh
   git fetch ~/my-project-agents/clone ticket-1:ticket-1
   ```

   If the fetch is refused, report it. Do not force it.

7. Keep each worktree until its PR merges or the user abandons the work. Then follow step 10 of [Shipping](../playbooks/shipping.md), and remove the worktree through the clone. Keep the clone for the next task.

   ```sh
   git -C ~/my-project-agents/clone worktree remove ~/my-project-agents/ticket-1
   ```

A clone leaves out hooks, uncommitted changes, and ignored files such as `.env`. If the user does not approve the folder, work one ticket at a time in the main checkout.

### Check the setup

Before delegates start:

1. Confirm which folder the session was opened in, not where the repository is. Project settings go in that folder's `.claude/`.
2. Fetch any model or data the tests download. Then run the project's full test suite once in the sandbox.
3. If agents will push, run `git push --dry-run origin HEAD:refs/heads/sandbox-check` from the main checkout. It creates no branch and does not prove that the server accepts the push.
4. Give the user one list of everything blocked, with the setting each needs. Change settings only if the user asks. Where no setting exists, give the exact command for the user to run in their own terminal.
5. If a changed network setting has no effect, restart the session.

The first delegate's first commit tests committing. Do not make a separate test commit.

Never record a sandbox failure as an expected test error. Its result stays unverified until the command has run outside the sandbox.

Do not test with a command that would delete something if the protection failed. Ask a subagent to run these three commands. The first must work. The sandbox must refuse the second, and the guard must refuse the third, whose path does not exist.

```sh
touch sandbox-check.txt
touch "$HOME/sandbox-check.txt"
rm -rf "$UNSET_NAME"/tmp/no-such-folder-7f3a
```

A refusal that mentions permissions or "don't ask mode" came from the permission check, not the sandbox. On macOS the sandbox reports `Operation not permitted`.

Observed on macOS with Claude Code 2.1.346 (2026-12-14, one run of each case):

- A subagent's script committed from worktrees of a clone in an allowed folder.
- The sandbox refused a subagent's write to the home folder, the same write from a Python child process and from a background command, a write to `/private/tmp`, and a delete of one file in the home folder. `dangerouslyDisableSandbox` changed nothing. The guard refused the unset-variable delete.
- Reported by another session, version not recorded: local binding worked from a project's `.claude/settings.json`. Settings written under the repository were ignored by a session opened in its parent folder.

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
