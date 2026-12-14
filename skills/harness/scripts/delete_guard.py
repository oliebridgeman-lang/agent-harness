#!/usr/bin/env python3
"""Refuse recursive deletes that are broad, or that become broad when a variable is empty.

Reads a PreToolUse hook payload on stdin. Exit 0 allows the call; exit 2 refuses it
and gives the reason on stderr. The command is only read, never run or expanded.

This is a text check, not a boundary. It cannot see deletes made by other programs,
by interpreters, or through names built at run time. Use an OS sandbox for that.
"""
import json
import os
import posixpath
import re
import sys

SHELL_TOOLS = {"Bash", "Monitor"}
MAX_SCRIPT_BYTES = 256 * 1024
# Anything below these belongs to the system, not to a task.
SYSTEM_ROOTS = {"Applications", "Library", "System", "bin", "boot", "dev", "etc", "lib",
                "lib64", "opt", "proc", "root", "sbin", "sys", "usr"}
HOME_PARENTS = {"Users", "home"}

VARIABLE = r"\$(?:\{[^}]*\}|\([^)]*\)|[A-Za-z_]\w*|[0-9@*#?])|`[^`]*`"
REQUIRED_VARIABLE = re.compile(r"\$\{\w+:\?[^}]*\}")
HOME_VARIABLE = re.compile(r"^(?:\$HOME\b|\$\{HOME(?::\?[^}]*)?\}|~(?=/|$))")
SET = "\0"  # stands for text that is known to be non-empty

WRAPPER = r"(?:sudo|command|exec|env|nohup|time|xargs|busybox|then|do|else)"
COMMAND_START = re.compile(
    rf"(?:^|[;&|(){{}}!`]|\b{WRAPPER}\b(?:\s+-\S+)*)\s*(?:[A-Za-z_]\w*=\S*\s+)*$")
NESTED_SHELL = re.compile(r"(?:\b(?:ba|z|da|k)?sh\s+(?:-\S+\s+)*-\w*c|\beval|\bforeach\b.*)\s*$")
DELETE = re.compile(r"(?<![\w./$-])\\?(?:/usr)?(?:/bin/)?(rm|find)(?=\s)")
SCRIPT = re.compile(r"(?:^|[;&|(\n])\s*(?:(?:/\S*/)?(?:ba|z|da|k)?sh(?:\s+-[a-z]+)*|source|\.)\s+([^\s;&|<>()]+)")
DIRECT_SCRIPT = re.compile(r"(?:^|[;&|(\n])\s*((?:\.{1,2}|~)?/[^\s;&|<>()]+\.(?:sh|bash|zsh))")
CHANGE_DIRECTORY = re.compile(r"(?:^|[;&|(\n])\s*cd\s+([^\s;&|<>()]+)")


def words_after(text, start):
    """Shell words from start to the end of that command, without quotes."""
    words, word, quote, active, i = [], "", "", False, start
    while i < len(text):
        c = text[i]
        if quote:
            if c == quote:
                quote = ""
            elif c == "$" and quote == "'":
                word += SET
            else:
                word += c
        elif c in "'\"":
            quote, active = c, True
        elif c == "\\" and i + 1 < len(text):
            i += 1
            if text[i] != "\n":
                word, active = word + text[i], True
        elif c == "$" and text[i + 1:i + 2] in ("{", "("):
            match = re.compile(VARIABLE).match(text, i)
            if match:
                word, active, i = word + match.group(), True, match.end() - 1
            else:
                word, active = word + c, True
        elif c in ";&|\n)":
            break
        elif c.isspace():
            if active:
                words.append(word)
            word, active = "", False
        else:
            word, active = word + c, True
        i += 1
    if active:
        words.append(word)
    return words


def problem(target, cwd, home, project):
    """Why deleting this target is refused, or None. cwd resolves relative paths."""
    raw = target.replace(SET, "$")
    target = REQUIRED_VARIABLE.sub(SET, HOME_VARIABLE.sub(lambda _: home, target))
    if re.match(rf"(?:{VARIABLE})+/", target):
        return f"'{raw}' starts at the disk root if its variable is empty. Write ${{NAME:?}} so an empty value stops the command"
    path = re.sub(VARIABLE, "", target)
    if not path:
        return None  # an empty operand deletes nothing
    if re.fullmatch(r"(?:\.{0,2}/)*(?:\*+|\.\*|\.{1,2})/?", path) and not path.startswith("/"):
        return f"'{raw}' deletes whatever the current directory is. Name the directory"
    absolute = posixpath.normpath(posixpath.join(cwd, path))
    absolute = "/" + absolute.lstrip("/")
    contents = re.fullmatch(r"(.*)/(?:\*+|\.\*|\{.*\})", absolute)
    folder = (contents.group(1) if contents else absolute) or "/"
    parts = [part for part in folder.split("/") if part]
    if parts[:1] == ["private"]:
        parts = parts[1:]
    here = posixpath.normpath(project)
    if len(parts) <= 1:
        return f"'{raw}' is the disk root or a top-level folder"
    if parts[0] in SYSTEM_ROOTS:
        return f"'{raw}' is in a system folder"
    if parts[0] in HOME_PARENTS and len(parts) == 2:
        return f"'{raw}' is a whole home folder"
    if home != "/" and (folder == home or posixpath.dirname(folder) == home):
        return f"'{raw}' is the home folder or a folder directly inside it"
    if (here + "/").startswith(folder + "/") and not (contents and folder != here):
        return f"'{raw}' contains the session's working directory"
    return None


def delete_targets(name, words):
    """Targets of one recursive delete, or an empty list."""
    if name == "rm":
        end = words.index("--") if "--" in words else len(words)
        options = [w for w in words[:end] if w.startswith("-")]
        recursive = any(w == "--recursive" or re.fullmatch(r"-[A-Za-z]*[rR][A-Za-z]*", w) for w in options)
        return [w for w in words[:end] if not w.startswith("-")] + words[end + 1:] if recursive else []
    removes = "-delete" in words or any(
        w in ("-exec", "-execdir", "-ok") and posixpath.basename(n) == "rm" for w, n in zip(words, words[1:]))
    if not removes:
        return []
    starts = []
    for word in words:
        if word.startswith("-") and starts:
            break
        if not word.startswith("-"):
            starts.append(word)
    filtered = any(w in ("-name", "-iname", "-path", "-regex") for w in words)
    return [s for s in starts if not (filtered and s in (".", "./"))]


def directory_at(text, position, cwd, home):
    """The directory in effect at a position, following literal cd commands before it."""
    for match in CHANGE_DIRECTORY.finditer(text, 0, position):
        directory = local_path(match.group(1), cwd, home)
        if "$" not in directory:
            cwd = os.path.normpath(directory)
    return cwd


def scan(text, cwd, home, project):
    for match in DELETE.finditer(text):
        before = text[text.rfind("\n", 0, match.start()) + 1:match.start()]
        quoted = before.rstrip()[-1:] in ("'", '"') and before.rstrip()[:-1]
        if not COMMAND_START.search(before) and not (quoted and NESTED_SHELL.search(quoted)):
            continue
        for target in delete_targets(match.group(1), words_after(text, match.end())):
            if target == "{}":  # filled in by find, whose own start folders are checked
                continue
            reason = problem(target, directory_at(text, match.start(), cwd, home), home, project)
            if reason:
                return reason
    return None


def local_path(word, cwd, home):
    return os.path.join(cwd, HOME_VARIABLE.sub(lambda _: home, word.strip("'\"")))


def check(command, cwd, home):
    """Check the command and any shell script files it runs."""
    command = command.replace("\\\n", " ")
    reason = scan(command, cwd, home, cwd)
    if reason:
        return reason
    for match in [*SCRIPT.finditer(command), *DIRECT_SCRIPT.finditer(command)]:
        here = directory_at(command, match.start(1), cwd, home)
        path = local_path(match.group(1), here, home)
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8", errors="replace") as script:
            reason = scan(script.read(MAX_SCRIPT_BYTES).replace("\\\n", " "), here, home, cwd)
        if reason:
            return f"in {os.path.basename(path)}, {reason}"
    return None


def main():
    payload = json.load(sys.stdin)
    if payload.get("tool_name") not in SHELL_TOOLS:
        return 0
    command = payload["tool_input"]["command"]
    reason = check(command, payload.get("cwd") or os.getcwd(), os.path.expanduser("~").rstrip("/") or "/")
    if reason is None:
        return 0
    sys.stderr.write(
        f"DELETE GUARD: refused, nothing ran: {reason}. "
        "Delete only a folder this task created, by its exact path. Do not rephrase the command to avoid this check; "
        "if the delete is really needed, ask the user to run it.\n")
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:  # a crash must refuse: other exit codes let the call run
        sys.stderr.write(f"DELETE GUARD: refused, the guard could not read this call: {error!r}\n")
        sys.exit(2)
