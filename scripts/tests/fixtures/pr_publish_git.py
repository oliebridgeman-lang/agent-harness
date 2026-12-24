"""Run fixture Git commands and move the remote at the requested race point."""

import os
import subprocess
import sys


git = os.environ["PR_TEST_GIT"]
arguments = sys.argv[1:]
if arguments == ["--move"]:
    update = ["-d", "refs/heads/actual-topic"] if os.environ.get("RACE_DELETE") else [
        "refs/heads/actual-topic", os.environ["RACE_HEAD"]]
    subprocess.run([git, "--git-dir", os.environ["RACE_REMOTE"], "update-ref", *update], check=True)
else:
    if "push" in arguments:
        subprocess.run([git, "--git-dir", os.environ["RACE_REMOTE"], "update-ref",
                        "refs/heads/actual-topic", os.environ["RACE_HEAD"]], check=True)
    raise SystemExit(subprocess.call([git, *arguments]))
