"""Exercise the publisher with a disposable Git remote and a local release service."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from fixtures.bash_support import bash_executable, bash_path


PUBLISH = Path(__file__).resolve().parents[1] / "publish_release.sh"
TAG = "v0.1.0"
REPO = "fixture/harness"

RUN_PUBLISH = """\
if [[ ${RELEASE_GH_LOADED:-} != 1 ]] || ! declare -F gh >/dev/null; then
    echo 'Local gh fixture did not load' >&2
    exit 1
fi
source "$@"
"""

GH = """#!/usr/bin/env python3
import json, os, subprocess, sys
from pathlib import Path

root = Path(os.environ["RELEASE_FIXTURE"])
record = root / "release"
args = sys.argv[1:]
mode = os.environ.get("GH_FIXTURE_MODE")
with (root / "calls").open("a", encoding="utf-8") as log:
    log.write(json.dumps(args) + "\\n")
if args[:2] == ["api", "--paginate"]:
    assert args[2:4] == ["repos/fixture/harness/releases?per_page=100", "--jq"]
    assert 'select(.tag_name == "v0.1.0")' in args[4]
    if mode == "unavailable":
        sys.exit(1)
    if record.exists():
        sys.stdout.buffer.write((record.read_text(encoding="utf-8") + "\\n").encode())
elif args[:2] == ["api", "repos/fixture/harness/releases/tags/v0.1.0"]:
    assert args[2:] == ["--jq", "[.draft, .prerelease] | @tsv"]
    if not record.exists():
        sys.exit(1)
    first_read = root / "first_read"
    if mode == "delayed" and not first_read.exists():
        first_read.touch()
        sys.exit(1)
    sys.stdout.buffer.write((record.read_text(encoding="utf-8") + "\\n").encode())
elif args[:2] == ["release", "create"]:
    assert args[2:-1] == ["v0.1.0", "--repo", "fixture/harness", "--verify-tag",
                          "--title", "v0.1.0", "--notes-file"]
    assert Path(args[-1]).resolve() == (root / "notes").resolve()
    assert not record.exists()
    if mode == "interrupted":
        sys.exit(1)
    (root / "published_notes").write_bytes(Path(args[-1]).read_bytes())
    record.write_text("false\\tfalse")
    if mode == "retarget":
        subprocess.run(["git", "--git-dir", str(root / "origin"), "update-ref",
                        "refs/tags/v0.1.0", os.environ["EARLIER_SHA"]], check=True)
    if mode == "response-lost":
        sys.exit(1)
else:
    raise AssertionError(args)
"""


class PublishReleaseTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="release fixture ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.env = {key: value for key, value in os.environ.items()
                    if not key.upper().startswith(("GIT_", "GH_", "GITHUB_", "BASH_FUNC_", "RELEASE_"))
                    and key.upper() not in ("BASH_ENV", "ENV", "SHELLOPTS", "BASHOPTS")}
        self.env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
                        GIT_ALLOW_PROTOCOL="file", GIT_TERMINAL_PROMPT="0")
        self.git("init", "--bare", "origin")
        self.git("init", "work")
        self.git("-C", "work", "config", "user.email", "fixture@example.invalid")
        self.git("-C", "work", "config", "user.name", "Fixture")
        self.git("-C", "work", "remote", "add", "origin", str(self.root / "origin"))
        self.git("-C", "work", "commit", "--allow-empty", "-m", "earlier")
        self.earlier = self.git("-C", "work", "rev-parse", "HEAD")
        self.git("-C", "work", "commit", "--allow-empty", "-m", "release")
        self.head = self.git("-C", "work", "rev-parse", "HEAD")
        (self.root / "gh.py").write_text(GH, encoding="utf-8", newline="\n")
        (self.root / "bash-env").write_text(
            'gh() { "$RELEASE_PYTHON" "$RELEASE_GH_SCRIPT" "$@"; }\nRELEASE_GH_LOADED=1\n',
            encoding="utf-8", newline="\n")
        self.notes = self.root / "notes"
        self.notes.write_text("### Changes\n\n- Preserve notes with UTF-8: café.\n", encoding="utf-8")

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.root, env=self.env, check=True, capture_output=True,
                              text=True).stdout.strip()

    def publish(self, mode="", status=0, sha=None, version=TAG, notes=None, bash_env=None, extra_env=None):
        env = {**self.env, "BASH_ENV": bash_path(bash_env or self.root / "bash-env"), "GH_REPO": REPO,
               "GH_FIXTURE_MODE": mode, "RELEASE_FIXTURE": str(self.root), "EARLIER_SHA": self.earlier,
               "RELEASE_PYTHON": bash_path(sys.executable), "RELEASE_GH_SCRIPT": bash_path(self.root / "gh.py"),
               **(extra_env or {})}
        # Git Bash's igncr handles Git's Windows checkout line endings.
        options = ["-o", "igncr"] if os.name == "nt" else []
        result = subprocess.run([bash_executable(), *options, "-c", RUN_PUBLISH, "release-fixture",
                                 bash_path(PUBLISH), version, sha or self.head,
                                 bash_path(notes or self.notes)],
                                cwd=self.root / "work", env=env, text=True, capture_output=True)
        self.assertEqual(result.returncode, status, result.stdout + result.stderr)
        return result

    def creates(self):
        return sum(json.loads(line)[:2] == ["release", "create"]
                   for line in (self.root / "calls").read_text().splitlines())

    def test_missing_fake_gh_cannot_fall_back_to_path(self):
        directory = self.root / "sentinel"
        directory.mkdir()
        sentinel = directory / "gh"
        sentinel.write_text('#!/bin/sh\nprintf called > "$RELEASE_SENTINEL"\nexit 99\n',
                            encoding="utf-8", newline="\n")
        sentinel.chmod(0o755)
        marker = self.root / "sentinel-called"
        sentinel_env = {**self.env, "PATH": str(directory), "RELEASE_SENTINEL": bash_path(marker)}
        probe = subprocess.run([bash_executable(), "-c", "gh"], env=sentinel_env, capture_output=True)
        self.assertEqual(probe.returncode, 99, probe.stderr)
        self.assertTrue(marker.exists())
        marker.unlink()
        result = self.publish(status=1, bash_env=self.root / "missing-bash-env",
                              extra_env={"PATH": str(directory) + os.pathsep + self.env["PATH"],
                                         "RELEASE_SENTINEL": bash_path(marker)})
        self.assertIn("Local gh fixture did not load", result.stderr)
        self.assertFalse(marker.exists())
        self.assertFalse((self.root / "calls").exists())
        self.assertEqual(self.git("--git-dir=origin", "tag"), "")

    def test_new_release_targets_checked_head_and_replay_is_quiet(self):
        self.git("-C", "work", "tag", "-a", "other", "-m", "not part of release")
        self.git("-C", "work", "config", "push.followTags", "true")
        self.publish("response-lost")
        self.publish()
        self.assertEqual(self.git("--git-dir=origin", "tag"), TAG)
        self.assertEqual(self.git("--git-dir=origin", "rev-parse", TAG), self.head)
        self.assertEqual(self.creates(), 1)
        self.assertEqual((self.root / "published_notes").read_bytes(), self.notes.read_bytes())

    def test_retry_finishes_release_after_interruption(self):
        self.publish("interrupted", status=1)
        self.assertEqual(self.git("--git-dir=origin", "rev-parse", TAG), self.head)
        self.assertFalse((self.root / "release").exists())
        self.publish()
        self.assertTrue((self.root / "release").exists())

    def test_waits_for_release_to_be_readable_by_tag(self):
        self.publish("delayed")
        self.assertTrue((self.root / "first_read").exists())
        self.assertEqual(self.creates(), 1)
        self.assertEqual(self.git("--git-dir=origin", "rev-parse", TAG), self.head)

    def test_existing_annotated_tag_at_same_commit_preserves_tag_object(self):
        self.git("-C", "work", "tag", "-a", TAG, "-m", "annotated")
        self.git("-C", "work", "push", "origin", "refs/tags/" + TAG)
        tag_object = self.git("--git-dir=origin", "rev-parse", TAG)
        self.publish()
        self.assertEqual(self.git("--git-dir=origin", "rev-parse", TAG), tag_object)
        self.assertNotEqual(tag_object, self.head)

    def test_conflicting_remote_tag_does_not_move(self):
        self.git("-C", "work", "push", "origin", self.earlier + ":refs/tags/" + TAG)
        self.publish(status=1)
        self.assertFalse((self.root / "calls").exists())
        self.assertEqual(self.git("--git-dir=origin", "rev-parse", TAG), self.earlier)

    def test_draft_prerelease_and_tagless_release_are_preserved(self):
        for state in ("true\tfalse", "false\ttrue", "false\tfalse"):
            with self.subTest(state=state):
                (self.root / "release").write_text(state)
                self.publish(status=1)
                self.assertEqual(self.git("--git-dir=origin", "tag"), "")
                self.assertEqual(self.creates(), 0)
                self.assertEqual((self.root / "release").read_text(), state)

    def test_ref_change_during_creation_is_reported(self):
        self.publish("retarget", status=1)
        self.assertEqual(self.git("--git-dir=origin", "rev-parse", TAG), self.earlier)
        self.assertEqual(self.creates(), 1)

    def test_read_failure_or_wrong_checkout_cannot_publish(self):
        self.publish(sha=self.earlier, status=1)
        self.assertFalse((self.root / "calls").exists())
        self.publish("unavailable", status=1)
        self.assertEqual(self.git("--git-dir=origin", "tag"), "")
        self.assertEqual(self.creates(), 0)

    def test_invalid_version_or_empty_notes_never_reach_the_forge(self):
        empty = self.root / "empty"
        empty.write_text("")
        for version, notes, message in (("main", self.notes, "Invalid release version"),
                                        ("v01.0.0", self.notes, "Invalid release version"),
                                        (TAG, empty, "Missing or empty release notes"),
                                        (TAG, self.root / "absent", "Missing or empty release notes")):
            with self.subTest(version=version, notes=notes.name):
                result = self.publish(status=1, version=version, notes=notes)
                self.assertIn(message, result.stderr)
                self.assertFalse((self.root / "calls").exists())
                self.assertEqual(self.git("--git-dir=origin", "tag"), "")

    def test_existing_draft_at_the_published_tag_is_preserved(self):
        self.git("-C", "work", "push", "origin", self.head + ":refs/tags/" + TAG)
        (self.root / "release").write_text("true\tfalse")
        result = self.publish(status=1)
        self.assertIn("needs review", result.stderr)
        self.assertEqual(self.creates(), 0)
        self.assertEqual((self.root / "release").read_text(), "true\tfalse")

    def test_unconfirmed_tag_push_does_not_create_a_release(self):
        hook = self.root / "origin/hooks/pre-receive"
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        result = self.publish(status=1)
        self.assertIn("Origin did not confirm", result.stderr)
        self.assertEqual(self.git("--git-dir=origin", "tag"), "")
        self.assertEqual(self.creates(), 0)
