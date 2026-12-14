"""The guard reads command text. No test here runs a delete."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

GUARD = Path(__file__).resolve().parents[2] / "skills" / "harness" / "scripts" / "delete_guard.py"
HOME = "/Users/someone"
CWD = "/Users/someone/code/project"


def run_guard(command, cwd=CWD, tool="Bash", stdin=None):
    payload = stdin if stdin is not None else json.dumps(
        {"tool_name": tool, "cwd": cwd, "tool_input": {"command": command}})
    return subprocess.run([sys.executable, str(GUARD)], input=payload, text=True, capture_output=True,
                          env={**os.environ, "HOME": HOME, "USERPROFILE": HOME})


class DeleteGuardTests(unittest.TestCase):
    def assert_refused(self, commands, **kwargs):
        for command in commands:
            with self.subTest(command=command):
                result = run_guard(command, **kwargs)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("refused, nothing ran", result.stderr)

    def assert_allowed(self, commands, **kwargs):
        for command in commands:
            with self.subTest(command=command):
                result = run_guard(command, **kwargs)
                self.assertEqual((result.returncode, result.stderr), (0, ""))

    def test_refuses_the_incident_script(self):
        self.assert_refused([
            "cd /private/tmp/s3rev; cat > run2.sh <<'E'\n"
            "source <(sed -n '1,/^mk a child/p' run.sh | sed '$d')\n"
            "echo x>\"$R/child/$NL/t\"; p nl-dirty env\n"
            "rm -rf $B/*; mkn2(){ :; }\nE\nbash run2.sh 2>&1"])

    def test_refuses_paths_that_widen_when_a_variable_is_empty(self):
        self.assert_refused([
            "rm -rf $B/*", 'rm -rf "$B"/*', 'rm -rf "$B/"*', "rm -rf ${B}/usr", "rm -rf ${B:-}/tmp/y",
            "rm -rf $(dirname $X)/*", "rm -fr -- $A$B/etc", "rm -r $1/*", "rm -rf $B*", "rm --recursive $X/var/x", "rm -rf $B/",
            'rm -rf "$(dirname "$(which x)")"/*', 'rm -rf "${B:-${C}}"/*', "rm -rf 2>/dev/null $B/*",
            "rm -rf good $B/*", "rm -rf \\\n  $B/*",
        ])

    def test_refuses_broad_literal_paths(self):
        self.assert_refused([
            "rm -rf /", "rm -rf /*", "rm -rf //", "rm -rf /tmp", "rm -rf /tmp/*", "rm -rf /private/tmp/*",
            "rm -rf /tmp/../*", "rm -rf /{usr,var}", "rm -rf /Applications/Firefox.app", "rm -rf /usr/local/lib",
            "rm -rf ~", "rm -rf ~/", "rm -rf ~/*", "rm -rf $HOME", 'rm -rf "$HOME"/*', "rm -rf ~/Documents",
            "rm -rf /Users/other", "rm -rf /home/other/*", "rm -rf *", "rm -rf ./*", "rm -rf .", "rm -rf ..",
            "rm -rf ../..", f"rm -rf {CWD}", "rm -rf ${HOME:?}/*",
        ])

    def test_refuses_deletes_behind_wrappers(self):
        self.assert_refused([
            "sudo rm -rf /*", "sudo -n rm -rf /*", "/bin/rm -rf /*", "\\rm -rf /*", "X=1 rm -rf /*",
            "true && rm -rf /*", "if x; then rm -rf /*; fi", "(rm -rf /*)", "bash -c 'rm -rf /*'",
            'sh -c "rm -rf $B/*"', "eval 'rm -rf /*'", "find / -delete", "find $B/ -delete",
            "find ~ -type f -exec rm {} +", "echo ok\nrm -rf /*",
            'bash -lc "cd x; rm -rf \\"$B\\"/*"', "timeout -s KILL 10 rm -rf /*", "caffeinate rm -rf /*",
            "trap 'rm -rf $B/*' EXIT", "timeout 10 rm -rf /*", "nice -n 5 rm -rf /*", "sudo -u root rm -rf /*", "find -delete",
        ])

    def test_allows_deleting_a_named_task_folder(self):
        self.assert_allowed([
            "rm -rf build", "rm -rf ./node_modules dist", "rm -rf /tmp/task-123", "rm -rf /private/tmp/task/*",
            'rm -rf "${WORK:?}"/*', 'rm -rf "${WORK:?not set}/cache"', 'rm -rf "$WORK"', "rm -rf build/*",
            "rm -rf ../other/build", "rm -rf ~/code/project/build", "rm -f $B/*", "rm $B/file",
            "find . -name '*.pyc' -delete", "find build -delete", "git rm -r docs/old",
            "rm -rf build # remove /*", "rm -rf build > /dev/null 2>&1", "rm -rf {dist,build}", 'rm -rf "$ROOT/dist"',
            'rm -rf "$PWD/build"', 'rm -rf "$TMPDIR/task"', "find . -type d -empty -delete", "find . -mtime +7 -delete",
            "find . -perm 000 -delete", 'rm -rf "${TMPDIR:-/tmp}/task.$$"',
            "trap 'rm -rf \"${work:?}\"' EXIT", "docker run --rm -r x",
        ])

    def test_allows_text_that_only_mentions_a_delete(self):
        self.assert_allowed([
            "grep -rn 'rm -rf /*' docs", 'git commit -m "rm -rf $B/* is refused"', "echo rm -rf /", "ls /", "true",
        ])

    def test_resolves_relative_paths_from_the_working_directory(self):
        self.assert_refused(["rm -rf usr", "rm -rf tmp"], cwd="/")
        self.assert_refused(["cd / && rm -rf var", "cd /Users && rm -rf someone"])

    def test_uses_the_directory_in_effect_when_the_delete_runs(self):
        self.assert_allowed([
            "rm -rf /tmp/task && mkdir /tmp/task && cd /tmp/task", "cd /tmp/task && make; rm -rf /tmp/task",
            "find build -type d -name cache -exec rm -rf {} +",
        ])
        self.assert_refused(["cd /tmp/task; cd /; rm -rf var", "find / -type d -exec rm -rf {} +"])

    def test_checks_script_files_the_command_runs(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "bad.sh").write_text("set -e\nrm -rf $B/*\n", encoding="utf-8")
            Path(folder, "good.sh").write_text('rm -rf "${B:?}"/*\n', encoding="utf-8")
            self.assert_refused(["bash bad.sh", "./bad.sh", "source bad.sh", "sh -eu bad.sh"], cwd=folder)
            self.assert_refused([f"cd '{folder}' && bash bad.sh"])
            self.assert_allowed(["bash good.sh", "bash missing.sh"], cwd=folder)

    def test_refuses_shared_temporary_and_current_folders_by_variable(self):
        self.assert_refused([
            'rm -rf "$TMPDIR"', 'rm -rf "${TMPDIR:?}"/*', 'rm -rf "${TMPDIR:-/tmp}"/*',
            'rm -rf "$PWD"', 'rm -rf "$(pwd)"', 'rm -rf "${PWD:?}"/*',
        ])

    def test_allows_project_folders_below_system_folders(self):
        for cwd in ("/usr/src/app", "/opt/app"):
            self.assert_allowed(["rm -rf node_modules"], cwd=cwd)
            self.assert_refused(["rm -rf /usr/lib/x", "rm -rf *"], cwd=cwd)

    def test_understands_windows_paths(self):
        self.assert_refused(["rm -rf C:/Users/me", "rm -rf C:/*", "rm -rf /c/Users/me", "rm -rf /mnt/c/Users/me"])
        self.assert_allowed(["rm -rf node_modules", "rm -rf C:/Users/me/code/app/dist"], cwd="C:\\Users\\me\\code\\app")

    def test_finds_script_files_behind_wrappers_and_quotes(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "a b").mkdir()
            for name in ("bad.sh", "a b/bad.sh"):
                Path(folder, name).write_text("rm -rf $B/*\n", encoding="utf-8")
            Path(folder, "build.sh").write_text(
                'ROOT="$(cd "$(dirname "$0")" && pwd)"\nrm -rf "$ROOT/dist"\n', encoding="utf-8")
            self.assert_refused([
                "timeout 60 bash bad.sh", "X=1 bash bad.sh", "nohup bash bad.sh &", "if bash bad.sh; then :; fi",
                "bash -euo pipefail bad.sh", "{ bash bad.sh; }", "/usr/bin/env bash bad.sh", "bash 'a b/bad.sh'", "cd 'a b' && bash bad.sh",
            ], cwd=folder)
            self.assert_allowed(["bash build.sh"], cwd=folder)

    def test_decides_large_input_well_within_the_hook_timeout(self):
        for command in ("cd a\nrm -rf x\n" * 4000, '{"a":"rm x","b":[1,2]},' * 8000, "rm -rf " + "$(" * 4000):
            started = time.monotonic()
            run_guard(command)
            self.assertLess(time.monotonic() - started, 5)

    def test_covers_monitor_and_ignores_other_tools(self):
        self.assert_refused(["rm -rf /*"], tool="Monitor")
        self.assert_allowed(["rm -rf /*"], tool="Write")

    def test_refuses_a_call_it_cannot_read(self):
        for stdin in ("", "not json", '{"tool_name": "Bash"}', '{"tool_name": "Bash", "tool_input": {"command": 1}}'):
            with self.subTest(stdin=stdin):
                self.assertEqual(run_guard("", stdin=stdin).returncode, 2)


if __name__ == "__main__":
    unittest.main()
