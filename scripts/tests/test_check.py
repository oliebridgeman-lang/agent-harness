"""Exercise runtime/maintenance boundaries using temporary harness repositories."""

from datetime import date
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


CHECKER = Path(__file__).resolve().parents[1] / "check.py"


class CheckTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for directory in ("skills", "registry", "reviews"):
            (self.root / directory).mkdir()
        self.index = {"schema_version": 1, "skills": {}}
        self.write_index()

    def write_index(self):
        (self.root / "registry/skills.json").write_text(json.dumps(self.index), encoding="utf-8")

    def run_check(self):
        return subprocess.run(
            [sys.executable, str(CHECKER), "--root", str(self.root)],
            cwd=self.root / "reviews", capture_output=True, text=True, check=False,
        )

    def assert_passes(self):
        result = self.run_check()
        self.assertEqual(result.returncode, 0, result.stderr)

    def assert_fails(self, expected):
        result = self.run_check()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(expected, result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def add_skill(self, sources=None):
        skill = self.root / "skills/example-skill"
        skill.mkdir()
        (skill / "SKILL.md").write_text(
            '---\nname: example-skill\ndescription: "Use for an example task."\n---\n'
            "# Example\nPerform the task and verify the result.\n", encoding="utf-8",
        )
        self.index["skills"]["example-skill"] = {
            "maintenance_notes": "Customized for portable use.",
            "reviewed_on": date.today().isoformat(),
            "sources": [] if sources is None else sources,
        }
        self.write_index()
        return skill

    def source(self, relationship="adapted"):
        return {
            "id": "example-source", "relationship": relationship,
            "repository": "https://example.com/skills.git", "ref": "main",
            "paths": ["skills/example/"],
            "baseline_revision": "a" * 40,
            "last_reviewed_revision": "b" * 40,
            "last_incorporated_revision": "a" * 40 if relationship == "adapted" else None,
        }

    def test_empty_scaffold_passes(self):
        (self.root / "skills/.gitkeep").touch()
        self.assert_passes()

    def test_skill_without_evaluations_passes_from_another_directory(self):
        self.add_skill()
        self.assert_passes()

    def test_plain_upstream_description_passes_without_rewriting(self):
        skill = self.add_skill()
        path = skill / "SKILL.md"
        path.write_text(path.read_text(encoding="utf-8").replace(
            'description: "Use for an example task."',
            "description: Challenge a plan when the user says 'grill me'."), encoding="utf-8")
        self.assert_passes()

    def test_invalid_plain_yaml_description_fails(self):
        skill = self.add_skill()
        path = skill / "SKILL.md"
        original = path.read_text(encoding="utf-8")
        for description in ("Use this: for tasks", "false"):
            with self.subTest(description=description):
                path.write_text(original.replace('"Use for an example task."', description), encoding="utf-8")
                self.assert_fails("plain text or a JSON-quoted string")

    def test_mode_metadata_passes(self):
        skill = self.add_skill()
        path = skill / "SKILL.md"
        path.write_text(path.read_text().replace(
            '\n---\n# Example',
            '\nmode: true\nicon: "crown"\n'
            'color: "yellow"\nreminder: "Apply the selected mode."\n---\n# Example'),
            encoding="utf-8")
        self.assert_passes()

    def test_invalid_mode_metadata_fails(self):
        skill = self.add_skill()
        path = skill / "SKILL.md"
        original = path.read_text()
        for metadata, expected in (
            ('mode: "true"', "mode must be true or false"),
            ('icon: 42', "icon must be a nonempty JSON-quoted string"),
            ('reminder: ""', "reminder must be a nonempty JSON-quoted string"),
            ('mode: true\nmode: false', "duplicate frontmatter field: mode"),
            ('unknown: true', "unsupported frontmatter field: unknown"),
            ('name: duplicate', "unsupported frontmatter field: name"),
        ):
            with self.subTest(metadata=metadata):
                path.write_text(original.replace('\n---\n# Example',
                    f'\n{metadata}\n---\n# Example'), encoding="utf-8")
                self.assert_fails(expected)

    def test_adaptation_with_separate_reviewed_and_incorporated_revisions_passes(self):
        self.add_skill([self.source()])
        self.assert_passes()

    def test_inspiration_without_copied_material_passes(self):
        self.add_skill([self.source("inspired")])
        self.assert_passes()

    def test_multiple_sources_pass(self):
        adapted = self.source()
        inspired = self.source("inspired")
        inspired["id"] = "another-source"
        self.add_skill([adapted, inspired])
        self.assert_passes()

    def test_duplicate_registry_keys_fail_without_traceback(self):
        self.add_skill([self.source()])
        original = json.dumps(self.index)
        for key, duplicate in (
            ("schema_version", '"schema_version": 0, "schema_version":'),
            ("skills", '"skills": {}, "skills":'),
            ("example-skill", '"example-skill": null, "example-skill":'),
            ("repository", '"repository": null, "repository":'),
            ("repository", '"\\u0072epository": null, "repository":'),
        ):
            with self.subTest(duplicate=duplicate):
                text = original.replace(f'"{key}":', duplicate, 1)
                (self.root / "registry/skills.json").write_text(text, encoding="utf-8")
                self.assert_fails(f"invalid registry JSON: duplicate object key {key!r}")

    def test_duplicate_source_ids_fail(self):
        self.add_skill([self.source(), self.source("inspired")])
        self.assert_fails("duplicate source id")

    def test_runtime_skill_without_registry_entry_fails(self):
        self.add_skill()
        self.index["skills"].clear()
        self.write_index()
        self.assert_fails("missing registry entry")

    def test_orphan_registry_entry_fails(self):
        self.add_skill().rename(self.root / "reviews/removed-skill")
        self.assert_fails("registry entry has no runtime skill")

    def test_runtime_maintenance_metadata_fails(self):
        skill = self.add_skill()
        (skill / "provenance.json").write_text("Maintenance data", encoding="utf-8")
        self.assert_fails("belongs outside the runtime skill directory")

    def test_moving_ref_cannot_be_used_as_a_revision(self):
        source = self.source()
        source["last_reviewed_revision"] = "main"
        self.add_skill([source])
        self.assert_fails("last_reviewed_revision must be a full Git commit ID")

    def test_mismatched_name_fails(self):
        skill = self.add_skill()
        path = skill / "SKILL.md"
        path.write_text(path.read_text(encoding="utf-8").replace(
            "name: example-skill", "name: other-skill"), encoding="utf-8")
        self.assert_fails("name must match")

    def test_quoted_upstream_name_must_match_directory(self):
        path = self.add_skill() / "SKILL.md"
        original = path.read_text(encoding="utf-8")
        path.write_text(original.replace("name: example-skill", 'name: "example-skill"'),
                        encoding="utf-8")
        self.assert_passes()
        path.write_text(original.replace("name: example-skill", 'name: "other-skill"'),
                        encoding="utf-8")
        self.assert_fails("name must match")

    def test_malformed_registry_fails_without_traceback(self):
        (self.root / "registry/skills.json").write_text("[]", encoding="utf-8")
        self.assert_fails("registry must contain an object")

    def test_malformed_source_values_fail_without_traceback(self):
        source = self.source()
        source["repository"] = ["invalid"]
        source["paths"] = [1]
        self.add_skill([source])
        self.assert_fails("repository must be an HTTP(S) URL")
        self.assert_fails("paths must be a nonempty list")

    def add_harness(self, body="", playbook=""):
        self.add_skill()
        harness = self.root / "skills/harness"
        (harness / "playbooks").mkdir(parents=True)
        (harness / "SKILL.md").write_text(
            '---\nname: harness\ndescription: "Use for the working mode."\n---\n'
            "# Harness\nRoute to **example-skill** or **tdd** when needed.\n" + body, encoding="utf-8",
        )
        (harness / "playbooks/bug-fix.md").write_text("# Bug fix\nUse **tdd** first.\n" + playbook, encoding="utf-8")
        self.index["skills"]["harness"] = dict(self.index["skills"]["example-skill"])
        self.write_index()
        (self.root / "docs").mkdir()
        (self.root / "docs/installation.md").write_text("Bug fix can use a separate `tdd` skill.\n", encoding="utf-8")

    def test_harness_routing_names_that_resolve_pass(self):
        self.add_harness()
        self.assert_passes()

    def test_unknown_bold_name_in_skill_fails(self):
        self.add_harness(body="Use **nonexistent-skill** here.\n")
        self.assert_fails("skills/harness/SKILL.md:7: **nonexistent-skill** is not an owned skill")

    def test_unknown_bold_name_in_playbook_fails(self):
        self.add_harness(playbook="Use **nonexistent-skill** here.\n")
        self.assert_fails("skills/harness/playbooks/bug-fix.md:3: **nonexistent-skill**")

    def test_typo_of_owned_name_fails(self):
        self.add_harness(body="See **example-skil**.\n")
        self.assert_fails("**example-skil**")

    def test_lowercase_emphasis_fails_and_names_the_remedies(self):
        self.add_harness(playbook="Do **not** skip it.\n")
        result = self.run_check()
        self.assertNotEqual(result.returncode, 0)
        for text in ("**not** is not an owned skill", "fix or remove it", "make it an owned skill", "EXTERNAL_SKILLS",
                     "docs/installation.md", "single asterisks, capitalisation or plain text",
                     "If you cannot confirm the skill exists, do not add it to EXTERNAL_SKILLS; leave the check failing and report it"):
            self.assertIn(text, result.stderr)
        self.assertLess(result.stderr.index("fix or remove it"), result.stderr.index("EXTERNAL_SKILLS"))
        self.assertLess(result.stderr.index("single asterisks"), result.stderr.index("EXTERNAL_SKILLS"))

    def test_capitalised_and_single_asterisk_emphasis_pass(self):
        self.add_harness(playbook="Do **Not** skip it. Do *not* skip it. Do **not.** skip it.\n")
        self.assert_passes()

    def test_documented_external_name_must_stay_documented(self):
        self.add_harness()
        (self.root / "docs/installation.md").write_text("Nothing about it.\n", encoding="utf-8")
        self.assert_fails("external skill tdd must be mentioned in backticks in docs/installation.md")

    def test_bold_names_in_code_are_ignored(self):
        self.add_harness(playbook="```\n**nonexistent-skill**\n```\nInline `**other-skill**` too.\n")
        self.assert_passes()

    def test_typo_inside_a_markdown_fence_fails(self):
        self.add_harness(playbook="```markdown\n- [ ] Read the **swarmm** skill.\n```\n")
        self.assert_fails("skills/harness/playbooks/bug-fix.md:4: **swarmm** is not an owned skill")

    def test_typo_inside_a_python_fence_is_ignored(self):
        self.add_harness(playbook="```python\nprint('**swarmm**')\n```\n")
        self.assert_passes()

    def test_inline_backtick_span_at_line_start_does_not_open_a_fence(self):
        self.add_harness(playbook="```make test``` runs first.\nUse **nonexistent-skill** later.\n")
        self.assert_fails("skills/harness/playbooks/bug-fix.md:4: **nonexistent-skill**")

    def test_four_space_indented_fence_is_prose(self):
        self.add_harness(playbook="    ```\nUse **nonexistent-skill** later.\n")
        self.assert_fails("skills/harness/playbooks/bug-fix.md:4: **nonexistent-skill**")

    def test_line_numbers_ignore_unicode_line_separators(self):
        self.add_harness(playbook="A\u2028B\x0cC\nUse **nonexistent-skill** later.\n")
        self.assert_fails("skills/harness/playbooks/bug-fix.md:4: **nonexistent-skill**")

    def test_bold_names_outside_the_harness_package_are_not_checked(self):
        skill = self.add_skill()
        with (skill / "SKILL.md").open("a", encoding="utf-8") as file:
            file.write("Do **not** skip it.\n")
        self.assert_passes()

    def test_markdown_tokens_skips_code_and_yields_relative_links(self):
        spec = importlib.util.spec_from_file_location("check_module", CHECKER)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        text = ("**one** and `**two**` [a](x.md) [b](https://example.com/y.md) [c](#top)\n"
                "````markdown\n**three** [d](z.md)\n```\n**four**\n````\n"
                "~~~\n**five**\n~~~\n**six** [e](../w.md#part)\n")
        self.assertEqual(list(module.markdown_tokens(text)), [
            (1, "bold", "one"), (1, "link", "x.md"), (3, "bold", "three"), (5, "bold", "four"), (10, "bold", "six"), (10, "link", "../w.md#part")])

    def write_skill_file(self, relative, text, name="example-skill"):
        path = self.root / "skills" / name / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def test_existing_relative_md_links_pass(self):
        skill = self.add_skill()
        (skill / "references").mkdir()
        (skill / "references/rubric.md").write_text("# Rubric\n", encoding="utf-8")
        self.write_skill_file("SKILL.md", (skill / "SKILL.md").read_text(encoding="utf-8")
                              + "See [rubric](references/rubric.md#scoring), [web](https://example.invalid/x.md),\n"
                              "[abs](/docs/x.md), [anchor](#top) and [self](./SKILL.md?plain=1).\n")
        self.assert_passes()

    def test_broken_link_names_file_line_rule_and_fix(self):
        self.add_skill()
        self.write_skill_file("references/guide.md", "# Guide\nSee [rubric](missing.md#part).\n")
        result = self.run_check()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("skills/example-skill/references/guide.md:2: [broken-link] link target missing.md#part does not exist. Fix", result.stderr)

    def test_broken_link_with_a_title_fails(self):
        self.add_skill()
        self.write_skill_file("references/guide.md", '[a](missing.md "A title") and [b](other.md \'t\')\n')
        self.assert_fails("guide.md:1: [broken-link] link target missing.md does not exist")
        self.assert_fails("link target other.md does not exist")

    def test_existing_link_with_a_title_passes(self):
        self.add_skill()
        self.write_skill_file("references/there.md", "# There\n")
        self.write_skill_file("references/guide.md", '[a](there.md "A title") [b](<there.md> \'t\')\n')
        self.assert_passes()

    def test_broken_angle_bracket_link_fails_and_resolves_spaces(self):
        self.add_skill()
        self.write_skill_file("references/has space.md", "# Space\n")
        self.write_skill_file("references/guide.md", "[ok](<has space.md>) [bad](<no such.md>)\n")
        self.assert_fails("guide.md:1: [broken-link] link target no such.md does not exist")

    def test_reference_definition_is_resolved(self):
        self.add_skill()
        self.write_skill_file("references/there.md", "# There\n")
        self.write_skill_file("references/guide.md", "See [x][ok] and [y][bad].\n\n[ok]: there.md\n[bad]: <gone.md> \"t\"\n")
        result = self.run_check()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("guide.md:4: [broken-link] link target gone.md does not exist", result.stderr)
        self.assertNotIn("there.md does not exist", result.stderr)

    def test_links_in_code_are_ignored(self):
        self.add_skill()
        self.write_skill_file("references/guide.md",
                              "Use `[a](missing.md)`.\n```markdown\n[b](missing.md)\n```\n```\n[c]: missing.md\n```\n")
        self.assert_passes()

    def test_link_to_another_skill_resolves(self):
        self.add_skill()
        self.write_skill_file("SKILL.md", (self.root / "skills/example-skill/SKILL.md").read_text(encoding="utf-8")
                              + "See [other](../other/SKILL.md).\n")
        self.assert_fails("[broken-link] link target ../other/SKILL.md does not exist")
        self.write_skill_file("SKILL.md", '---\nname: other\ndescription: "Use for another task."\n---\n# Other\nDo it.\n', name="other")
        self.index["skills"]["other"] = dict(self.index["skills"]["example-skill"])
        self.write_index()
        self.assert_passes()

    def test_home_paths_fail_on_every_platform_spelling(self):
        self.add_skill()
        cases = {
            "macOS": "Logs in /Users/jdoe/work/logs.\n",
            "Linux": "cd /home/jdoe/project\n",
            "Linux personal name": "cd /home/alice/project\n",
            "Windows single backslash": "C:\\Users\\jdoe\\agent-logs\n",
            "Windows doubled backslash": "{\"path\": \"C:\\\\Users\\\\jdoe\\\\agent-logs\"}\n",
            "Windows forward slash": "c:/Users/jdoe/agent-logs\n",
            "no trailing separator": "cd /Users/jdoe\n",
            "sentence end": "Stored under /Users/jdoe.\n",
            "JSON value": "{\"home\": \"/Users/jdoe\"}\n",
            "bare Windows at end of line": "C:\\Users\\jdoe\n",
            "bare Windows in a sentence": "C:\\Users\\jdoe is home\n",
            "file URL": "file:///Users/jdoe/notes.md\n",
            "file URL Windows": "file:///C:/Users/jdoe/notes.md\n",
        }
        for label, text in cases.items():
            with self.subTest(label):
                self.write_skill_file("references/notes.md", "# Notes\n" + text)
                self.assert_fails("references/notes.md:2: [home-path] names a user home directory")

    def test_home_path_in_a_non_markdown_file_fails(self):
        self.add_skill()
        self.write_skill_file("scripts/run.py", "ROOT = '/Users/jdoe/repo/'\n")
        self.assert_fails("skills/example-skill/scripts/run.py:1: [home-path]")

    def test_placeholder_ci_and_relative_home_paths_pass(self):
        self.add_skill()
        self.write_skill_file("references/notes.md", "\n".join((
            "/Users/<you>/work/ and /home/<user>/work/ and C:\\Users\\<you>\\work",
            "/Users/user/work/ /home/username/ /Users/Shared/ /home/example/x C:\\Users\\Public\\x",
            "/home/runner/work/repo/ and /home/circleci/project/ and /home/vscode /home/codespace/x /home/gitpod/x",
            "C:\\Users\\runneradmin\\work and /Users/Shared. and see /home/ for details and /Users/ alone",
            "~/agent-logs, $HOME/logs, https://example.invalid/home/jdoe-project/ and /usr/home/x/",
            "")))
        self.assert_passes()

    def test_system_homes_pass(self):
        self.add_skill()
        for home in ("/home/linuxbrew/.linuxbrew/bin/brew", "/home/node/app", "/home/ubuntu/work", "/home/coder/project"):
            with self.subTest(home):
                self.write_skill_file("references/notes.md", f"# Notes\nInstalled under {home}\n")
                self.assert_passes()

    def test_credential_shapes_fail_and_are_masked(self):
        self.add_skill()
        fill = "A1b2C3d4" * 6
        cases = {
            "AWS": "AKIA" + "Q" * 16,
            "GitHub classic": "gh" + "p_" + fill[:36],
            "GitHub fine-grained": "github" + "_pat_" + fill[:40] + "_" + fill[:20],
            "OpenAI project": "sk-" + "proj-" + fill[:40],
            "OpenAI legacy": "sk-" + fill[:40],
            "Anthropic": "sk-" + "ant-api03-" + fill[:40],
            "Google": "AIza" + fill[:35],
            "Slack": "xox" + "b-" + "1234567890-" + fill[:10],
            "OpenRouter": "sk-" + "or-v1-" + fill[:40],
            "Hugging Face": "hf" + "_" + fill[:34],
            "GitLab": "glpat" + "-" + fill[:20],
            "xAI": "xai" + "-" + fill[:44],
            "Groq": "gsk" + "_" + fill[:48],
            "private key": "-----BEGIN " + "RSA PRIVATE KEY-----",
        }
        for label, secret in cases.items():
            with self.subTest(label):
                self.write_skill_file("references/notes.md", "# Notes\nexport TOKEN=" + secret + "\n")
                result = self.run_check()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("references/notes.md:2: [credential]", result.stderr)
                if label != "private key":
                    self.assertIn(secret[:4] + "****", result.stderr)
                    self.assertNotIn(secret[4:], result.stderr)

    def test_credential_lookalikes_pass(self):
        self.add_skill()
        self.write_skill_file("references/notes.md", "\n".join((
            "Tokens start with ghp_ or sk-ant-api03-... or sk-proj- and AKIA; use <your-token>.",
            "Words such as task-authorized, risk-assessment-and-review-notes and risk-assessmentofeverythingelse pass.",
            "AWS documents AKIAIOSFODNN7EXAMPLE, and base64 such as xyz+AKIA" + "Q" * 16 + " is not a key.",
            "sk-learn-compatible-estimators, sk-your-openai-key-goes-here, sk-" + "x" * 24 + " and glpat-" + "x" * 20 + " are placeholders.",
            "xoxo, AIza-prefixed, ghp_short and -----BEGIN CERTIFICATE----- are not secrets.",
            "")))
        self.assert_passes()

    def test_description_over_1024_characters_fails_and_at_limit_passes(self):
        skill = self.add_skill()
        body = (skill / "SKILL.md").read_text(encoding="utf-8")
        for length, passes in ((1024, True), (1025, False)):
            with self.subTest(length=length):
                text = body.replace('"Use for an example task."', '"' + "x" * length + '"')
                (skill / "SKILL.md").write_text(text, encoding="utf-8")
                if passes:
                    self.assert_passes()
                else:
                    self.assert_fails("skills/example-skill/SKILL.md:3: [description-length] description is 1025 characters; the limit is 1024")

    def test_plain_description_is_measured_without_quotes(self):
        skill = self.add_skill()
        body = (skill / "SKILL.md").read_text(encoding="utf-8")
        (skill / "SKILL.md").write_text(body.replace('"Use for an example task."', "U" + "x" * 1023), encoding="utf-8")
        self.assert_passes()

    def test_disable_model_invocation_in_frontmatter_fails_with_file_line_and_remedy(self):
        skill = self.add_skill()
        path = skill / "SKILL.md"
        original = path.read_text(encoding="utf-8")
        for value in ("true", "false"):
            with self.subTest(value=value):
                path.write_text(original.replace(
                    '\n---\n# Example', f'\ndisable-model-invocation: {value}\n---\n# Example'), encoding="utf-8")
                result = self.run_check()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("skills/example-skill/SKILL.md:4: [model-invocation]", result.stderr)
                self.assertIn("removes disable-model-invocation so Claude Code can model-invoke skills", result.stderr)
                self.assertIn("Delete the line", result.stderr)
                self.assertIn("record the decision in the registry", result.stderr)

    def test_frontmatter_without_the_key_passes_and_body_mentions_are_ignored(self):
        skill = self.add_skill()
        path = skill / "SKILL.md"
        self.assert_passes()
        path.write_text(path.read_text(encoding="utf-8")
                        + "Upstream sets disable-model-invocation: true on some skills.\n"
                        "disable-model-invocation: true\n", encoding="utf-8")
        self.assert_passes()

    def test_non_utf8_text_is_scanned_and_binary_is_skipped(self):
        skill = self.add_skill()
        (skill / "notes.txt").write_bytes("caf\xe9 notes in /Users/jdoe/work\n".encode("latin-1"))
        self.assert_fails("skills/example-skill/notes.txt:1: [home-path]")
        (skill / "notes.txt").unlink()
        (skill / "asset.bin").write_bytes(b"\xff\xfe/Users/jdoe/\x00")
        self.assert_passes()

    def test_markdown_tokens_yields_titled_angle_and_reference_targets(self):
        spec = importlib.util.spec_from_file_location("check_module", CHECKER)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        text = ('[a](x.md "t") [b](<y z.md> \'t\') [c](p(1).md)\n'
                "[ref]: w.md\n[other]: <v.md> (title)\n[^1]: footnote text\n    [code]: indented.md\n")
        self.assertEqual(list(module.markdown_tokens(text)), [
            (1, "link", "x.md"), (1, "link", "y z.md"), (1, "link", "p(1).md"),
            (2, "link", "w.md"), (3, "link", "v.md")])


if __name__ == "__main__":
    unittest.main()
