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
            '\ndisable-model-invocation: true\nmode: true\nicon: "crown"\n'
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
        for text in ("**not** is not an owned skill", "Make it an owned skill", "EXTERNAL_SKILLS",
                     "docs/installation.md", "single asterisks, capitalisation or plain text"):
            self.assertIn(text, result.stderr)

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


if __name__ == "__main__":
    unittest.main()
