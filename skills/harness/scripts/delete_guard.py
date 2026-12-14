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
                "lib64", "opt", "proc", "root", "sbin", "sys", "usr", "Windows", "Program Files"}
HOME_PARENTS = {"Users", "home"}
KNOWN_ROOTS = SYSTEM_ROOTS | HOME_PARENTS | {"tmp", "var", "private", "mnt", "Volumes", ".", ".."}

VARIABLE = r"\$(?:\{(?:[^{}]|\{[^{}]*\})*\}|\((?:[^()]|\([^()]*\))*\)|[A-Za-z_]\w*|[0-9@*#?])|`[^`]*`"
REQUIRED_VARIABLE = re.compile(r"\$\{\w+:\?[^}]*\}")
HOME_VARIABLE = re.compile(r"^(?:\$HOME\b|\$\{HOME(?::\?[^}]*)?\}|~(?=/|$))")
CWD_VARIABLE = re.compile(r"^(?:\$PWD\b|\$\{PWD(?::\?[^}]*)?\}|\$\(pwd\))")
SHARED_TEMP = re.compile(r"\$(?:TMPDIR\b|\{TMPDIR(?::[?-][^}]*)?\})(?:/+[*.]*)*")
DRIVE = re.compile(r"^(?:[A-Za-z]:|(?:/mnt)?/[A-Za-z])(?=/|$)")
SET = "\0"  # stands for text that is known to be non-empty

WRAPPER = r"(?:sudo|command|exec|env|nohup|time|xargs|busybox|timeout|nice|caffeinate|setsid|stdbuf|doas|then|do|else)"
WRAPPER_ARGUMENTS = r"(?:\s+(?:-[ugsk]\s+\S+|-\S+|[\d.]+[smhd]?|[A-Za-z_]\w*=\S*)(?=\s))*"
COMMAND_START = re.compile(
    rf"(?:^|[;&|(){{}}!`]|(?<![\w-]){WRAPPER}\b{WRAPPER_ARGUMENTS})\s*(?:[A-Za-z_]\w*=\S*\s+)*$")
NESTED_SHELL = re.compile(r"(?:\b(?:ba|z|da|k)?sh\s+(?:-\S+\s+(?:pipefail\s+)?)*-\w*c|\beval|\btrap|\bforeach\b.*)\s*$")
DELETE = re.compile(r"(?<![\w./$-])\\?(?:/usr)?(?:/bin/)?(rm|find)(?=\s)")
PREFIX = rf"(?:^|[;&|({{!\n])[ \t]*(?:(?:(?:/usr/bin/)?{WRAPPER}{WRAPPER_ARGUMENTS}|if|[A-Za-z_]\w*=\S*)[ \t]+)*"
PATH_WORD = r"""("[^"\n]*"|'[^'\n]*'|[^\s;&|<>()]+)"""
SCRIPT = re.compile(PREFIX + r"(?:(?:/\S*/)?(?:ba|z|da|k)?sh(?:\s+-[a-z]+(?:\s+pipefail)?)*|source|\.)\s+" + PATH_WORD)
DIRECT_SCRIPT = re.compile(PREFIX + r"((?:\.{1,2}|~)?/[^\s;&|<>()]+\.(?:sh|bash|zsh))")
CHANGE_DIRECTORY = re.compile(r"(?:^|[;&|(\n])[ \t]*cd[ \t]+" + PATH_WORD)


def words_after(text, start):
    """Shell words from start to the end of that command, without quotes."""
    words, word, quote, active, redirected, i = [], "", "", False, False, start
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
            if text[i] in "\"'":  # an escaped quote inside bash -c "..." still quotes the nested path
                active = True
            elif text[i] != "\n":
                word, active = word + text[i], True
        elif c == "$" and text[i + 1:i + 2] in ("{", "("):
            match = re.compile(VARIABLE).match(text, i)
            if match:
                word, active, i = word + match.group(), True, match.end() - 1
            else:
                word, active = word + c, True
        elif c in ";&|\n)" or (c == "#" and not active):
            break
        elif c.isspace() or c in "<>":
            if active:
                if not redirected and not (c in "<>" and word.isdigit()):
                    words.append(word)
                redirected = False
            word, active = "", False
            if c in "<>":
                redirected = True
                i += text[i + 1:i + 2] in ("&", ">", "|")
        else:
            word, active = word + c, True
        i += 1
    if active and not redirected:
        words.append(word)
    return words


def problem(target, cwd, home, project):
    """Why deleting this target is refused, or None. cwd resolves relative paths."""
    raw = target.replace(SET, "$")
    if SHARED_TEMP.fullmatch(target):
        return f"'{raw}' is the shared temporary folder"
    target = re.sub(r"^\$\{TMPDIR:-[^}]+\}(?=/+[^/*?.\[{$`])", SET, target)  # the default keeps it from being empty
    cwd, home, project = (DRIVE.sub("", p.replace("\\", "/")) or "/" for p in (cwd, home, project))
    target = DRIVE.sub("", CWD_VARIABLE.sub(lambda _: cwd, target)) or "/"
    target = REQUIRED_VARIABLE.sub(SET, HOME_VARIABLE.sub(lambda _: home, target))
    widened = re.match(rf"(?:{VARIABLE})+/+([^/]*)", target)
    # A folder that does not exist at the root is harmless there, so ordinary scripts pass.
    if widened and (not widened[1] or re.search(r"[*?\[{$`]", widened[1]) or widened[1] in KNOWN_ROOTS
                    or os.path.lexists("/" + widened[1])):
        return f"'{raw}' starts at the disk root if its variable is empty. Write ${{NAME:?}} so an empty value stops the command"
    if widened:
        target = SET + target[widened.start(1) - 1:]
    path = re.sub(VARIABLE, "", target)
    if not path or (re.fullmatch(r"(?:\./)?\{[\w.,-]+\}", path) and ".." not in path):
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
    if parts[0] in SYSTEM_ROOTS and not (here.count("/") > 1 and folder.startswith(here + "/")):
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
    filtered = any(w in ("-name", "-iname", "-path", "-ipath", "-iregex", "-perm", "-regex", "-empty", "-mtime", "-mmin", "-newer", "-size") for w in words)
    return [s for s in starts or ["."] if not (filtered and s in (".", "./"))]


def directory_at(text, position, cwd, home, since=0):
    """The directory in effect at a position, following literal cd commands before it."""
    for match in CHANGE_DIRECTORY.finditer(text, since, position):
        directory = local_path(match.group(1), cwd, home)
        if "$" not in directory:
            cwd = os.path.normpath(directory)
    return cwd


def scan(text, cwd, home, project):
    since = 0
    for match in DELETE.finditer(text):
        before = text[max(text.rfind("\n", 0, match.start()) + 1, match.start() - 500):match.start()]
        quoted = before.rstrip()[-1:] in ("'", '"') and before.rstrip()[:-1]
        if not COMMAND_START.search(before) and not (quoted and NESTED_SHELL.search(quoted)):
            continue
        for target in delete_targets(match.group(1), words_after(text, match.end())):
            if target == "{}":  # filled in by find, whose own start folders are checked
                continue
            cwd, since = directory_at(text, match.start(), cwd, home, since), match.start()
            reason = problem(target, cwd, home, project)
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
        "Delete only a folder this task created, by its exact path. If this is only text for a file, write it with the file tool. Do not rephrase the command to avoid this check; "
        "if the delete is really needed, ask the user to run it.\n")
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:  # a crash must refuse: other exit codes let the call run
        sys.stderr.write(f"DELETE GUARD: refused, the guard could not read this call: {error!r}\n")
        sys.exit(2)
