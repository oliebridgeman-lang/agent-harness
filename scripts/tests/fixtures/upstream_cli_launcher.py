"""Route upstream CLI tests to test-owned Python programs."""

from contextlib import contextmanager
import os
from pathlib import Path
import runpy
import subprocess
import sys
from unittest.mock import patch


@contextmanager
def fixture_commands(*, gh_script=None, gh_command="gh", git_script=None):
    popen = subprocess.Popen

    def route(arguments, *args, **kwargs):
        if isinstance(arguments, (tuple, list)) and arguments:
            command = os.fspath(arguments[0])
            if command == gh_command:
                if not gh_script:
                    raise AssertionError("Unexpected GitHub CLI invocation")
                arguments = [sys.executable, str(gh_script), *arguments[1:]]
            elif Path(command).name.casefold() in ("gh", "gh.exe"):
                raise AssertionError("Unexpected GitHub CLI executable")
            elif command == "git":
                if not git_script:
                    raise AssertionError("Unexpected Git invocation")
                arguments = [sys.executable, str(git_script), *arguments[1:]]
        return popen(arguments, *args, **kwargs)

    with patch.object(subprocess, "Popen", route):
        yield


if __name__ == "__main__":
    script = Path(sys.argv[1]).resolve()
    sys.argv = [str(script), *sys.argv[2:]]
    sys.path.insert(0, str(script.parent))
    with fixture_commands(gh_script=os.environ.get("UPSTREAM_TEST_GH_SCRIPT"),
                          gh_command=os.environ.get("UPSTREAM_TEST_GH_COMMAND", "gh"),
                          git_script=os.environ.get("UPSTREAM_TEST_GIT_SCRIPT")):
        runpy.run_path(str(script), run_name="__main__")
