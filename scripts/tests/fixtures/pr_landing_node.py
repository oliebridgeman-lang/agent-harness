"""Offline stand-in for the pinned acceptance checker."""

import json
import os
from pathlib import Path
import sys

scenario = json.loads(Path(os.environ["PUBLISH_SCENARIO"]).read_text())
assert sys.argv[2:4] == ["acceptance", "check"]
if "acceptance_error" in scenario:
    print(scenario["acceptance_error"], file=sys.stderr)
    raise SystemExit(1)
print(json.dumps(scenario["acceptance"]))
