#!/usr/bin/env python3
"""Validate runtime skills and the separate maintenance index; no network access."""

import argparse
from datetime import date
import json
from pathlib import Path, PurePosixPath
import re
import sys
from urllib.parse import unquote, urlparse


ROOT = Path(__file__).resolve().parents[1]
NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
COMMIT = re.compile(r"(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})")
HEADER = re.compile(r'\A---\nname: ([^\n]+)\ndescription: ([^\n]+)\n((?:[a-z][a-z-]*: [^\n]+\n)*)---\n')
BOOLEAN_FIELDS = {"disable-model-invocation", "mode"}
STRING_FIELDS = {"argument-hint", "icon", "color", "reminder"}
# Skills Harness routes to that this repository does not own; docs/installation.md must document each.
EXTERNAL_SKILLS = ("tdd",)
FENCE = re.compile(r" {0,3}(`{3,}(?=[^`]*$)|~{3,})\s*([^\s`]*)")
INLINE_CODE = re.compile(r"(`+).+?\1")
BOLD_TOKEN = re.compile(r"\*\*([a-z][a-z0-9-]+)\*\*")
_TITLE = r"""(?:\s+(?:"[^"]*"|'[^']*'|\([^()]*\)))?"""
LINK_TARGET = re.compile(r"\]\(\s*(?:<([^<>]*)>|((?:[^()\s]|\([^()\s]*\))+))" + _TITLE + r"\s*\)")
REFERENCE_DEFINITION = re.compile(r" {0,3}\[[^\]^][^\]]*\]:\s*(?:<([^<>]*)>|(\S+))")
DESCRIPTION_LIMIT = 1024
PLACEHOLDER_USERS = {"user", "username", "you", "yourname", "your-name", "name", "example", "me", "shared", "public", "default"}
CI_USERS = {"runner", "runneradmin", "circleci", "vsts", "jenkins", "travis", "vscode", "codespace", "gitpod"}
SYSTEM_HOMES = {"linuxbrew", "node", "ubuntu", "coder"}  # well-known non-personal homes of package managers and base images
HOME_PATH = re.compile(
    r"(?<![\w.\\-])(?:(?:(?<=file://)|(?<!/))(?:/Users/|/home/)"
    r"|(?:(?<=file:///)|(?<!/))[A-Za-z]:(?:\\{1,2}|/)Users(?:\\{1,2}|/))([A-Za-z0-9._-]+)(?![A-Za-z0-9._-])")
CREDENTIALS = (
    ("AWS access key", re.compile(r"(?<![A-Za-z0-9+/])(?:AKIA|ASIA)(?![A-Z0-9]{9}EXAMPLE)[A-Z0-9]{16}(?![A-Z0-9])")),
    ("GitHub token", re.compile(r"(?<![\w-])(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{40,})")),
    ("API key", re.compile(r"(?<![\w-])(?:sk-(?=[A-Za-z0-9_-]*\d)[A-Za-z0-9_-]{20,}|xai-[A-Za-z0-9]{40,}|gsk_[A-Za-z0-9]{40,})")),
    ("Hugging Face token", re.compile(r"(?<![\w-])hf_[A-Za-z0-9]{34,}")),
    ("GitLab token", re.compile(r"(?<![\w-])glpat-(?=[A-Za-z0-9_-]*\d)[A-Za-z0-9_-]{20,}")),
    ("Google API key", re.compile(r"(?<![\w-])AIza[0-9A-Za-z_-]{35}")),
    ("Slack token", re.compile(r"(?<![\w-])xox[abprs]-[A-Za-z0-9-]{10,}")),
    ("private key", re.compile(r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY(?: BLOCK)?-----")),
)


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def relative_path(value):
    return (nonempty(value) and not value.startswith("/") and "\\" not in value
            and not re.match(r"[A-Za-z]:", value)
            and ".." not in PurePosixPath(value).parts)


def check_text(path):
    try:
        text = path.read_text(encoding="utf-8")
        return text, [] if text.strip() else [f"{path.name} must not be empty"]
    except (OSError, UnicodeError) as exc:
        return "", [f"cannot read {path.name}: {exc}"]


def markdown_tokens(text):
    """Yield (line, kind, value) for bold lowercase tokens and relative link targets.

    Inline code spans and fenced code blocks are skipped, except that markdown fences
    (prose templates) still yield bold tokens, not links. kind is "bold" or "link".
    Link targets come from inline links (with optional title or <angle> destination)
    and reference definitions, without title, angle brackets or surrounding syntax.
    """
    fence = prose = None
    for number, line in enumerate(text.split("\n"), 1):
        marker = FENCE.match(line)
        if fence:
            if marker and marker[1][0] == fence[0] and len(marker[1]) >= len(fence) \
                    and not line.strip().strip(fence[0]):
                fence = None
                continue
        elif marker:
            fence, prose = marker[1], marker[2].lower() in ("markdown", "md")
            continue
        line = INLINE_CODE.sub(" ", line)
        for match in BOLD_TOKEN.finditer(line):
            if not fence or prose:
                yield number, "bold", match[1]
        matches = [] if fence else list(LINK_TARGET.finditer(line))
        definition = None if fence else REFERENCE_DEFINITION.match(line)
        for match in matches + ([definition] if definition else []):
            target = match[1] if match[1] is not None else match[2]
            if not (target.startswith(("#", "/")) or re.match(r"[A-Za-z][A-Za-z0-9+.-]*:", target)):
                yield number, "link", target


def check_routing(root, owned):
    """Every bold skill name in the Harness package must resolve to an owned or documented skill."""
    package = root / "skills" / "harness"
    if not package.is_dir():
        return []
    errors = []
    for path in sorted(package.rglob("*.md")):
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            errors.append(f"cannot read {path.relative_to(root).as_posix()}: {exc}")
            continue
        for line, kind, value in markdown_tokens(text):
            if kind == "bold" and value not in owned and value not in EXTERNAL_SKILLS:
                errors.append(
                    f"{path.relative_to(root).as_posix()}:{line}: **{value}** is not an owned skill. "
                    "If the name is a typo or not a real skill, fix or remove it, or change the emphasis "
                    "(single asterisks, capitalisation or plain text). Only for a real skill: make it an owned skill, "
                    "or, if it is installed from another source, add it to EXTERNAL_SKILLS in scripts/check.py "
                    "and document it in docs/installation.md. If you cannot confirm the skill exists, do not add it "
                    "to EXTERNAL_SKILLS; leave the check failing and report it")
    try:
        guide = (root / "docs" / "installation.md").read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        guide = ""
    for name in EXTERNAL_SKILLS:
        if f"`{name}`" not in guide:
            errors.append(f"external skill {name} must be mentioned in backticks in docs/installation.md")
    return errors


def check_content(root, skill):
    """Check every text file of one skill for broken .md links, home paths, credentials, a long description and the removed disable-model-invocation setting."""
    errors = []
    for path in sorted(skill.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue
        where = path.relative_to(root).as_posix()
        try:
            data = path.read_bytes()
        except OSError as exc:
            errors.append(f"cannot read {where}: {exc}")
            continue
        if b"\0" in data:
            continue
        text = data.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
        if path == skill / "SKILL.md":
            header = HEADER.match(text)
            if header:
                for number, line in enumerate(header[0].split("\n"), 1):
                    if line.startswith("disable-model-invocation:"):
                        errors.append(
                            f"{where}:{number}: [model-invocation] this fork removes disable-model-invocation so "
                            "Claude Code can model-invoke skills (README \"Fork customizations\"). Delete the line; "
                            "to deliberately restore it, change this rule and record the decision in the registry")
                description = header[2]
                if description.startswith('"'):
                    try:
                        description = json.loads(description)
                    except json.JSONDecodeError:
                        pass
                if isinstance(description, str) and len(description) > DESCRIPTION_LIMIT:
                    errors.append(
                        f"{where}:3: [description-length] description is {len(description)} characters; "
                        f"the limit is {DESCRIPTION_LIMIT}. Shorten it to the trigger and the outcome and move detail into the body")
        for number, line in enumerate(text.split("\n"), 1):
            for match in HOME_PATH.finditer(line):
                user = match[1].lower().rstrip(".")
                if user and user not in PLACEHOLDER_USERS | CI_USERS | SYSTEM_HOMES:
                    errors.append(
                        f"{where}:{number}: [home-path] names a user home directory ({match[0]}). "
                        "Use a repository-relative path or a placeholder such as /Users/<you>/")
            for label, pattern in CREDENTIALS:
                for match in pattern.finditer(line):
                    errors.append(
                        f"{where}:{number}: [credential] {label} detected ({match[0][:4]}****, {len(match[0])} characters). "
                        "Remove it, rotate it if it was real, and use a placeholder such as <your-token>")
        if path.suffix.lower() == ".md":
            for number, kind, target in markdown_tokens(text):
                bare = unquote(target.split("#", 1)[0].split("?", 1)[0])
                if kind == "link" and bare.lower().endswith(".md") and not (path.parent / bare).is_file():
                    errors.append(
                        f"{where}:{number}: [broken-link] link target {target} does not exist. "
                        "Fix the path, restore the file, or put the example in a code span")
    return errors


def check_skill(skill):
    text, errors = check_text(skill / "SKILL.md")
    header = HEADER.match(text)
    if not header:
        errors.append("SKILL.md must use the frontmatter format in templates/skill")
    else:
        if header[1] not in (skill.name, f'"{skill.name}"'):
            errors.append("frontmatter name must match the skill directory")
        description = header[2]
        if description.startswith('"'):
            try:
                if not nonempty(json.loads(description)):
                    errors.append("description must be nonempty")
            except json.JSONDecodeError:
                errors.append("description must be a valid JSON-quoted string")
        elif (not description[0].isalpha()
              or description.strip().lower() in ("true", "false", "null", "yes", "no", "on", "off")
              or re.search(r":(?:\s|$)|(?:^|\s)#", description)):
            errors.append("description must be plain text or a JSON-quoted string")
        seen = set()
        for line in header[3].splitlines():
            key, value = line.split(": ", 1)
            if key in seen:
                errors.append(f"duplicate frontmatter field: {key}")
            seen.add(key)
            if key in BOOLEAN_FIELDS:
                # Upstream host flags do not declare Codex's separate invocation policy.
                if value not in ("true", "false"):
                    errors.append(f"{key} must be true or false")
            elif key in STRING_FIELDS:
                try:
                    if not nonempty(json.loads(value)):
                        raise ValueError
                except (ValueError, TypeError):
                    errors.append(f"{key} must be a nonempty JSON-quoted string")
            else:
                errors.append(f"unsupported frontmatter field: {key}")
        if not text[header.end():].strip():
            errors.append("SKILL.md must contain instructions after the frontmatter")
    for reserved in ("provenance.json", "registry", "reviews"):
        if (skill / reserved).exists():
            errors.append(f"{reserved} belongs outside the runtime skill directory")
    return errors


def check_source(source):
    if not isinstance(source, dict):
        return ["source must be an object"]
    errors = []
    if not nonempty(source.get("id")) or not NAME.fullmatch(source["id"]):
        errors.append("id must be lowercase kebab-case")
    relationship = source.get("relationship")
    if relationship not in ("adapted", "inspired"):
        errors.append("relationship must be adapted or inspired")
    try:
        url = urlparse(source.get("repository") or "")
        valid_url = url.scheme in ("http", "https") and bool(url.netloc)
    except (ValueError, AttributeError, TypeError):
        valid_url = False
    if not valid_url:
        errors.append("repository must be an HTTP(S) URL")
    if not nonempty(source.get("ref")):
        errors.append("ref must be nonempty")
    paths = source.get("paths")
    if not isinstance(paths, list) or not paths or not all(relative_path(p) for p in paths):
        errors.append("paths must be a nonempty list of repository-relative paths")
    for field in ("baseline_revision", "last_reviewed_revision", "last_incorporated_revision"):
        revision = source.get(field)
        if field == "last_incorporated_revision" and relationship == "inspired" and revision is None:
            continue
        if not nonempty(revision) or not COMMIT.fullmatch(revision):
            errors.append(f"{field} must be a full Git commit ID")
    return errors


def check_record(record):
    if not isinstance(record, dict):
        return ["registry entry must contain an object"]
    errors = []
    if not nonempty(record.get("maintenance_notes")):
        errors.append("maintenance_notes must be nonempty")
    reviewed = record.get("reviewed_on")
    try:
        if not isinstance(reviewed, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", reviewed):
            raise ValueError
        if date.fromisoformat(reviewed) > date.today():
            errors.append("reviewed_on must not be in the future")
    except ValueError:
        errors.append("reviewed_on must be a valid YYYY-MM-DD date")
    sources = record.get("sources")
    if not isinstance(sources, list):
        return errors + ["sources must be a list"]
    ids = set()
    for index, source in enumerate(sources, 1):
        errors.extend(f"source {index}: {error}" for error in check_source(source))
        if isinstance(source, dict) and nonempty(source.get("id")):
            if source["id"] in ids:
                errors.append(f"source {index}: duplicate source id {source['id']}")
            ids.add(source["id"])
    return errors


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate object key {key!r}")
        result[key] = value
    return result


def load_index(root):
    text, errors = check_text(root / "registry" / "skills.json")
    if errors:
        return {}, errors
    try:
        index = json.loads(text, object_pairs_hook=unique_object)
    except ValueError as exc:
        return {}, [f"invalid registry JSON: {exc}"]
    if not isinstance(index, dict):
        return {}, ["registry must contain an object"]
    if type(index.get("schema_version")) is not int or index["schema_version"] != 1:
        errors.append("registry schema_version must be 1")
    skills = index.get("skills")
    if not isinstance(skills, dict):
        return {}, errors + ["registry skills must contain an object"]
    return skills, errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT, help="harness repository root")
    root = parser.parse_args().root.resolve()
    index, failures = load_index(root)
    skills = root / "skills"
    names = set()
    if not skills.is_dir():
        failures.append("skills directory does not exist")
    else:
        for entry in sorted(skills.iterdir()):
            if entry.name == ".gitkeep":
                continue
            if entry.is_symlink() or not entry.is_dir() or not NAME.fullmatch(entry.name):
                failures.append(f"{entry.name}: expected a lowercase kebab-case skill directory")
                continue
            names.add(entry.name)
            failures.extend(f"{entry.name}: {error}" for error in check_skill(entry))
            if entry.name not in index:
                failures.append(f"{entry.name}: missing registry entry")
    failures.extend(check_routing(root, names))
    for name in sorted(names):
        failures.extend(check_content(root, skills / name))
    for name, record in index.items():
        if not NAME.fullmatch(name):
            failures.append(f"registry key {name!r} must be lowercase kebab-case")
        if name not in names:
            failures.append(f"{name}: registry entry has no runtime skill")
        failures.extend(f"{name}: {error}" for error in check_record(record))
    if failures:
        for failure in failures:
            print(f"FAIL: {failure}", file=sys.stderr)
        return 1
    print(f"OK: {len(names)} skill(s) and maintenance index validated")
    return 0


if __name__ == "__main__":
    sys.exit(main())
