"""Locate Bash and translate host paths for shell-based offline fixtures."""

import os
from pathlib import Path
import shutil


def bash_executable():
    if os.name != "nt":
        bash = shutil.which("bash")
        if bash:
            return bash
        raise FileNotFoundError("Bash is required for shell fixture tests")

    roots = []
    git = shutil.which("git")
    if git:
        roots.extend(Path(git).resolve().parents)
    for variable in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        if directory := os.environ.get(variable):
            roots.extend((Path(directory) / "Git", Path(directory) / "Programs" / "Git"))
    if bash := shutil.which("bash"):
        roots.extend(Path(bash).resolve().parents)
    for root in roots:
        if (root / "usr" / "bin" / "cygpath.exe").is_file():
            for relative in ("bin/bash.exe", "usr/bin/bash.exe"):
                candidate = root / relative
                if candidate.is_file():
                    return str(candidate)
    raise FileNotFoundError("Git for Windows Bash is required for shell fixture tests")


def bash_path(path):
    path = Path(path).resolve()
    if os.name != "nt":
        return str(path)
    if len(path.drive) == 2 and path.drive[1] == ":":
        return f"/{path.drive[0].lower()}{path.as_posix()[2:]}"
    return path.as_posix()
