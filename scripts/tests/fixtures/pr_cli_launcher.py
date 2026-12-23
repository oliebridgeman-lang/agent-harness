"""Run a PR CLI in a child process with test-owned subprocess targets."""

import os
from pathlib import Path
import runpy
import subprocess
import sys


original_popen = subprocess.Popen


def fixture_popen(arguments, *args, **kwargs):
    if isinstance(arguments, (list, tuple)) and arguments:
        if arguments[0] == "gh":
            arguments = [sys.executable, os.environ["PR_TEST_GH_FIXTURE"], *arguments[1:]]
        elif (arguments[0] == os.environ.get("PR_TEST_NODE") and len(arguments) > 1
              and Path(arguments[1]).name == "check-plan.mjs"):
            arguments = [sys.executable, str(Path(__file__).with_name("pr_landing_node.py")), *arguments[1:]]
        elif arguments[0] == "git":
            if os.environ.get("PR_TEST_GIT_RACE"):
                arguments = [sys.executable, os.environ["PR_TEST_GIT_FIXTURE"], *arguments[1:]]
            else:
                arguments = [os.environ["PR_TEST_GIT"], *arguments[1:]]
    return original_popen(arguments, *args, **kwargs)


if __name__ == "__main__":
    script = Path(sys.argv[1]).resolve()
    sys.argv = [str(script), *sys.argv[2:]]
    sys.path.insert(0, str(script.parent))
    subprocess.Popen = fixture_popen
    runpy.run_path(str(script), run_name="__main__")
