"""Pin the CI structure that makes the repository checks a merge and release gate.

The workflows are read as text without a YAML parser. The reader supports the
layout the files use: block mappings, `- ` step items, and block or flow lists.
An unsupported layout fails with a message that names what is missing.
"""

from pathlib import Path
import re
import unittest


DIRECTORY = Path(__file__).resolve().parents[2] / ".github/workflows"
KEY = re.compile(r"""^(["']?)([\w.-]+)\1\s*:(?:\s+(.*))?$""")
CONTINUE_ON_ERROR = re.compile(r"""continue-on-error["']?\s*:""")
STATUS_FUNCTION = re.compile(r"\b(always|cancelled|failure)\s*\(")
NEUTRALISED = re.compile(r"[|;]|(?<!&)&(?!&)|^\s*!|\b(exit|true|false|trap)\b|\bset\s+\+", re.M)
MAIN_ONLY = "github.ref == 'refs/heads/main'"

PULL_REQUEST_FILTERS = {
    "check.yml": {},
    "release.yml": {"branches": {"main"}, "paths": {"CHANGELOG.md"}},
    "statechart.yml": {"paths": {
        "skills/statechart/**", "tests/statechart/**", "scripts/test_statechart.py",
        "package.json", ".github/workflows/statechart.yml",
    }},
}
GATE_COMMANDS = {
    "check.yml": {"check": [
        "python3 scripts/check.py",
        "python3 -m unittest discover -s scripts/tests",
        "npm ci --ignore-scripts",
        "npm run test:skills",
    ]},
    "release.yml": {"release": ["python3 scripts/check_release.py", "bash scripts/publish_release.sh"]},
    "statechart.yml": {
        "offline-tests": ["npm run test:statechart"],
        "live-tests": ["node --test --test-reporter=tap tests/statechart/acceptance.test.ts"],
    },
}
RELEASE_NEEDS = {"select", "check", "statechart"}
RELEASE_USES = {
    "check": "./.github/workflows/check.yml",
    "statechart": "./.github/workflows/statechart.yml",
}


class Workflow:
    def __init__(self, name):
        self.name = name
        self.lines = []
        for raw in (DIRECTORY / name).read_text(encoding="utf-8").splitlines():
            text = re.sub(r"(^|\s)#.*$", "", raw).rstrip()
            indent, text = len(text) - len(text.lstrip()), text.strip()
            item = text.startswith("- ")
            if item:
                inner = text[2:]
                indent, text = indent + 2 + len(inner) - len(inner.lstrip()), inner.strip()
            if text and text != "-":
                self.lines.append((indent, text, item))
        self.top = self.block((None, -1))

    def body(self, entry):
        i = entry[1]
        j = i + 1
        while j < len(self.lines) and (i < 0 or self.lines[j][0] > self.lines[i][0]):
            j += 1
        return range(i + 1, j)

    def entries(self, rng):
        rng = list(rng)
        base = self.lines[rng[0]][0] if rng else 0
        found = {}
        for i in rng:
            match = KEY.match(self.lines[i][1])
            if match and self.lines[i][0] == base:
                found[match[2]] = (match[3] or "", i)
        return found

    def block(self, entry):
        return self.entries(self.body(entry))

    def need(self, mapping, key, where):
        if key not in mapping:
            raise AssertionError(f"{self.name}: no `{key}` in {where}. Fix: restore it, or extend the reader in test_workflows.py if the layout changed.")
        return mapping[key]

    def scalar(self, entry):
        rest = entry[0]
        sep = "\n" if rest[:1] == "|" else " "
        rest = re.sub(r"^[|>][+-]?", "", rest).strip() if rest[:1] in ("|", ">") else rest
        return sep.join(filter(None, [rest] + [self.lines[j][1] for j in self.body(entry)]))

    def values(self, entry):
        if entry[0]:
            text = self.scalar(entry)
            items = text.strip("[]").split(",") if text.startswith("[") else [text]
        else:
            items = [self.lines[j][1] for j in self.body(entry)]
        return {item.strip().strip("'\"") for item in items if item.strip()}

    def jobs(self):
        jobs = self.block(self.need(self.top, "jobs", "the top level"))
        return {name: self.block(entry) for name, entry in jobs.items()}

    def steps(self, job):
        if "steps" not in job:
            return []
        rng = list(self.body(job["steps"]))
        items = [j for j in rng if self.lines[j][2]]
        base = min((self.lines[j][0] for j in items), default=0)
        starts = [j for j in items if self.lines[j][0] == base] + [rng[-1] + 1 if rng else 0]
        return [self.entries(range(a, b)) for a, b in zip(starts, starts[1:])]

    def gate_runs(self, job, command):
        runs = [self.scalar(step["run"]) for step in self.steps(self.jobs()[job]) if "run" in step]
        pattern = re.compile(re.escape(command) + r"(?![\w./=-])")
        return [run for run in runs if any(pattern.match(line.strip()) for line in run.split("\n"))]


class WorkflowTests(unittest.TestCase):
    def test_pull_request_trigger_has_no_unexpected_filter(self):
        for name in PULL_REQUEST_FILTERS:
            with self.subTest(workflow=name):
                workflow = Workflow(name)
                triggers = workflow.block(workflow.need(workflow.top, "on", "the top level"))
                pull_request = workflow.need(triggers, "pull_request", "`on:`")
                actual = {key: workflow.values(entry) for key, entry in workflow.block(pull_request).items()}
                self.assertEqual(pull_request[0], "", f"{name}: write `pull_request:` as a block, with filters beneath it")
                self.assertEqual(actual, PULL_REQUEST_FILTERS[name],
                                 f"{name}: the pull_request branch/path filter narrows which PRs run this gate. "
                                 "Fix: remove the filter, or update PULL_REQUEST_FILTERS if the change is intended.")

    def test_no_continue_on_error(self):
        for name in PULL_REQUEST_FILTERS:
            with self.subTest(workflow=name):
                hits = [text for _, text, _ in Workflow(name).lines if CONTINUE_ON_ERROR.search(text)]
                self.assertEqual(hits, [], f"{name}: `continue-on-error` lets a failing gate pass. Fix: delete the key; it accepts no value here.")

    def test_every_gate_command_runs(self):
        for name, jobs in GATE_COMMANDS.items():
            with self.subTest(workflow=name):
                workflow = Workflow(name)
                for job, commands in jobs.items():
                    workflow.need(workflow.jobs(), job, "jobs")
                    for command in commands:
                        self.assertTrue(workflow.gate_runs(job, command),
                                        f"{name}: job `{job}` has no step that starts a line with `{command}`. Fix: restore the step.")

    def test_gate_commands_are_not_neutralised(self):
        for name, jobs in GATE_COMMANDS.items():
            with self.subTest(workflow=name):
                workflow = Workflow(name)
                for job, commands in jobs.items():
                    for command in commands:
                        for run in workflow.gate_runs(job, command):
                            match = NEUTRALISED.search(run)
                            self.assertIsNone(match, f"{name}: the step running `{command}` contains `{match and match[0].strip()}`, "
                                              "which can hide its failure. Fix: run the command alone in its own step.")

    def test_gate_jobs_and_steps_are_unconditional(self):
        for name, gate_jobs in GATE_COMMANDS.items():
            with self.subTest(workflow=name):
                workflow = Workflow(name)
                for job, entries in workflow.jobs().items():
                    conditions = [("job", entries["if"])] if "if" in entries else []
                    if job in gate_jobs:
                        conditions += [("step", step["if"]) for step in workflow.steps(entries) if "if" in step]
                    for level, entry in conditions:
                        text = workflow.scalar(entry)
                        self.assertIsNone(STATUS_FUNCTION.search(text), f"{name}: `{job}` {level} `if: {text}` runs after a failed gate. Fix: remove the status function.")
                        if level == "step" or name != "release.yml":
                            self.fail(f"{name}: {level} `if: {text}` in `{job}` can skip a gate. Fix: delete the `if`.")

    def test_release_waits_for_every_check_and_runs_only_on_main(self):
        workflow = Workflow("release.yml")
        jobs = workflow.jobs()
        release = workflow.need(jobs, "release", "jobs")
        needs = workflow.values(workflow.need(release, "needs", "the release job"))
        self.assertGreaterEqual(needs, RELEASE_NEEDS, f"release.yml: the release job needs {sorted(needs)}. Fix: wait for {sorted(RELEASE_NEEDS)}.")
        condition = workflow.scalar(workflow.need(release, "if", "the release job")).replace('"', "'")
        parts = {part.strip() for part in re.sub(r"^\$\{\{|\}\}$", "", condition.strip()).split("&&")}
        self.assertIn(MAIN_ONLY, parts, f"release.yml: the release job `if` lacks `{MAIN_ONLY}`. Fix: restore the main-only guard.")
        self.assertNotIn("||", condition, "release.yml: `||` in the release job `if` can bypass the main-only guard. Fix: join the guard with `&&` only.")
        for name, path in RELEASE_USES.items():
            used = workflow.scalar(workflow.need(workflow.need(jobs, name, "jobs"), "uses", f"job `{name}`")).strip("'\"")
            self.assertEqual(used, path, f"release.yml: job `{name}` must call {path} so release waits for the real check. Fix: restore `uses`.")

    def test_top_level_permissions_are_read_only(self):
        for name in PULL_REQUEST_FILTERS:
            with self.subTest(workflow=name):
                workflow = Workflow(name)
                permissions = workflow.need(workflow.top, "permissions", "the top level")
                granted = {key: workflow.scalar(entry).strip("'\"") for key, entry in workflow.block(permissions).items()}
                if permissions[0]:
                    granted = {"all": permissions[0]}
                self.assertTrue(granted, f"{name}: empty `permissions:`. Fix: list `contents: read`.")
                writes = {key: value for key, value in granted.items() if value not in ("read", "none", "read-all", "{}")}
                self.assertEqual(writes, {}, f"{name}: top-level permissions grant {writes}. Fix: grant write only in the job that needs it.")


if __name__ == "__main__":
    unittest.main()
