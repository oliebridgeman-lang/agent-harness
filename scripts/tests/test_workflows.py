"""Pin the CI structure that makes the repository checks a merge and release gate.

The workflows are read as text without a YAML parser. The reader supports the
layout the files use: block mappings, `- ` step items, and block or flow lists.
An unsupported layout fails with a message that names what is missing.

Not pinned, because a line test cannot resist deliberate sabotage: shell tricks
such as heredocs or `exec`, environment overrides such as NPM_CONFIG_SCRIPT_SHELL,
and `working-directory` or `timeout-minutes` edits on gate steps.
"""

from pathlib import Path
import re
import unittest


DIRECTORY = Path(__file__).resolve().parents[2] / ".github/workflows"
KEY = re.compile(r"""^(["']?)([\w.-]+)\1\s*:(?:\s+(.*))?$""")
CONTINUE_ON_ERROR = re.compile(r"""continue-on-error["']?\s*:""")
STATUS_FUNCTION = re.compile(r"\b(always|cancelled|failure)\s*\(")
QUOTED = re.compile(r"\"[^\"]*\"|'[^']*'")
NEUTRALISED = re.compile(r"[|;]|(?<![&>])&(?![&>\d])|\bset\s+\+|(?:^|[;&|(])\s*(?:!|(?:exit|true|false|trap)\b)", re.M)
ARGUMENT = re.compile(r'^(?:-v|-b|--notes-file|"\$\w+")$')
REDIRECT = re.compile(r"\d?>>?&\d|&?\d?>>?\s*[\w./-]+")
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
PRESENT = {"release.yml": {"select": ["python3 scripts/check_release.py --new-since"]}}
RELEASE_NEEDS = {"select", "check", "statechart"}
RELEASE_USES = {
    "check": "./.github/workflows/check.yml",
    "statechart": "./.github/workflows/statechart.yml",
}


def neutralised(run):
    return NEUTRALISED.search(QUOTED.sub('""', run))


def unknown_arguments(tail):
    return [token for token in REDIRECT.sub(" ", tail).split() if not ARGUMENT.match(token)]


def strip_comment(line):
    quote = None
    for i, char in enumerate(line):
        if quote:
            quote = None if char == quote else quote
        elif char in "'\"":
            quote = char
        elif char == "#" and (i == 0 or line[i - 1].isspace()):
            return line[:i]
    return line


class Workflow:
    def __init__(self, name):
        self.name = name
        self.lines = []
        for raw in (DIRECTORY / name).read_text(encoding="utf-8").splitlines():
            text = strip_comment(raw).rstrip()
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
        for j in starts[:-1]:
            if self.lines[j][1].startswith("{"):
                raise AssertionError(f"{self.name}: step `{self.lines[j][1][:50]}` is a flow mapping, which this reader does not parse. Fix: write the step in block form.")
        return [self.entries(range(a, b)) for a, b in zip(starts, starts[1:])]

    def gate_hits(self, job, command):
        pattern = re.compile(re.escape(command) + r"(?![\w./=-])")
        hits = []
        for step in self.steps(self.need(self.jobs(), job, "jobs")):
            run = self.scalar(step["run"]) if "run" in step else ""
            for line in run.split("\n"):
                match = pattern.match(line.strip())
                if match:
                    hits.append((step, run, line.strip()[match.end():]))
        return hits

    def gate_steps(self, job):
        hits = [hit for command in GATE_COMMANDS[self.name][job] for hit in self.gate_hits(job, command)]
        return [step for i, (step, _, _) in enumerate(hits) if all(step is not other for other, _, _ in hits[:i])]

    def sets_shell(self, entries):
        defaults = entries.get("defaults")
        run = self.block(defaults).get("run") if defaults else None
        return bool(defaults) and ("shell" in defaults[0] or bool(run and ("shell" in run[0] or "shell" in self.block(run))))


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
                        self.assertTrue(workflow.gate_hits(job, command),
                                        f"{name}: job `{job}` has no step that starts a line with `{command}`. Fix: restore the step.")
                for job, snippets in PRESENT.get(name, {}).items():
                    runs = [workflow.scalar(step["run"]) for step in workflow.steps(workflow.jobs()[job]) if "run" in step]
                    for snippet in snippets:
                        self.assertTrue(any(snippet in run for run in runs), f"{name}: job `{job}` no longer runs `{snippet}`. Fix: restore it.")

    def test_gate_commands_are_not_neutralised(self):
        for name, jobs in GATE_COMMANDS.items():
            with self.subTest(workflow=name):
                workflow = Workflow(name)
                for job, commands in jobs.items():
                    for command in commands:
                        for _, run, _ in workflow.gate_hits(job, command):
                            match = neutralised(run)
                            self.assertIsNone(match, f"{name}: the step running `{command}` contains `{match and match[0].strip()}` outside quotes, "
                                              "which can hide its failure (pipes, `;`, `&`, and `true`, `false`, `exit` or `set +` as commands). "
                                              "Fix: run the command alone in its own step, and redirect output with `> file 2>&1` instead of piping it.")

    def test_gate_commands_take_only_known_arguments(self):
        for name, jobs in GATE_COMMANDS.items():
            with self.subTest(workflow=name):
                workflow = Workflow(name)
                for job, commands in jobs.items():
                    for command in commands:
                        for _, _, tail in workflow.gate_hits(job, command):
                            unknown = unknown_arguments(tail)
                            self.assertEqual(unknown, [], f"{name}: `{command}` runs with {unknown}, which can narrow or skip what it checks "
                                             "(`-k`, `-p`, `--help`, `--if-present`). Fix: remove it, or add a flag that keeps the full scope to ARGUMENT in test_workflows.py.")

    def test_output_redirection_keeps_the_gate_status_but_pipes_do_not(self):
        command = "python3 -m unittest discover -s scripts/tests"
        for tail in (" -v > unittest.log 2>&1", " -v >> unittest.log 2>&1", " -v 2> errors.log"):
            with self.subTest(tail=tail):
                self.assertEqual(unknown_arguments(tail), [])
                self.assertIsNone(neutralised(command + tail))
        for tail in (" -v 2>&1 | tee unittest.log", " -v | cat", " -v > unittest.log || true", " -v > unittest.log; exit 0"):
            with self.subTest(tail=tail):
                self.assertTrue(neutralised(command + tail) or unknown_arguments(tail))

    def test_gate_jobs_and_steps_are_unconditional(self):
        for name, gate_jobs in GATE_COMMANDS.items():
            with self.subTest(workflow=name):
                workflow = Workflow(name)
                for job, entries in workflow.jobs().items():
                    conditions = [("job", entries["if"], name != "release.yml" and job in gate_jobs)] if "if" in entries else []
                    if job in gate_jobs:
                        conditions += [("step running a gate command", step["if"], True) for step in workflow.gate_steps(job) if "if" in step]
                    for level, entry, banned in conditions:
                        text = workflow.scalar(entry)
                        self.assertIsNone(STATUS_FUNCTION.search(text), f"{name}: `{job}` {level} `if: {text}` runs after a failed gate. Fix: remove the status function.")
                        self.assertFalse(banned, f"{name}: `{job}` {level} `if: {text}` can skip a gate. Fix: delete the `if`, or move the condition to a step that is not a gate.")

    def test_gate_steps_keep_the_default_shell(self):
        for name, gate_jobs in GATE_COMMANDS.items():
            with self.subTest(workflow=name):
                workflow = Workflow(name)
                self.assertFalse(workflow.sets_shell(workflow.top), f"{name}: `defaults.run.shell` replaces the `bash -e` shell that stops a gate at its first failure. Fix: delete it.")
                for job in gate_jobs:
                    self.assertFalse(workflow.sets_shell(workflow.need(workflow.jobs(), job, "jobs")), f"{name}: job `{job}` sets `defaults.run.shell`, which can drop `-e`. Fix: delete it.")
                    for step in workflow.gate_steps(job):
                        self.assertNotIn("shell", step, f"{name}: a gate step in `{job}` sets `shell:`, which can drop `-e`. Fix: delete it.")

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
