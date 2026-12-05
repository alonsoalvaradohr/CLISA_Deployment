#!/usr/bin/env python3
"""Validate the syntax of CLISA's heterogeneous .conf templates.

The .conf extension covers sysctl, shell-style governor settings, modprobe,
SDDM INI, and tmpfiles.d syntax. Each format is checked according to its
destination rather than being parsed as one generic configuration language.
"""

from __future__ import annotations

import configparser
import re
import shlex
import sys
from pathlib import Path

KEY_VALUE = re.compile(r"^[A-Za-z0-9_.-]+\s*=\s*\S+")
ENV_VALUE = re.compile(r"^[A-Z][A-Z0-9_]*=\S+")
MODPROBE_DIRECTIVES = {"alias", "blacklist", "install", "options", "remove", "softdep"}
TMPFILES_TYPES = {
    "a", "A", "b", "c", "C", "d", "D", "e", "f", "F", "h", "H",
    "l", "L", "p", "q", "Q", "r", "R", "t", "T", "x", "X", "z", "Z",
}


def active_lines(path: Path):
    for line_number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if line and not line.startswith("#") and not line.startswith(";"):
            yield line_number, line


def validate_key_value(path: Path, env: bool = False) -> list[str]:
    pattern = ENV_VALUE if env else KEY_VALUE
    errors = []
    for line_number, line in active_lines(path):
        if not pattern.match(line):
            errors.append(f"{path}:{line_number}: invalid key/value syntax: {line}")
    return errors


def validate_modprobe(path: Path) -> list[str]:
    errors = []
    for line_number, line in active_lines(path):
        try:
            fields = shlex.split(line, comments=True)
        except ValueError as exc:
            errors.append(f"{path}:{line_number}: {exc}")
            continue
        if len(fields) < 2 or fields[0] not in MODPROBE_DIRECTIVES:
            errors.append(f"{path}:{line_number}: invalid modprobe directive: {line}")
    return errors


def validate_ini(path: Path) -> list[str]:
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read_string(path.read_text(encoding="utf-8"), source=str(path))
    except configparser.Error as exc:
        return [f"{path}: invalid INI: {exc}"]
    if not parser.sections():
        return [f"{path}: no INI sections found"]
    return []


def validate_tmpfiles(path: Path) -> list[str]:
    errors = []
    for line_number, line in active_lines(path):
        try:
            fields = shlex.split(line, comments=True)
        except ValueError as exc:
            errors.append(f"{path}:{line_number}: {exc}")
            continue
        if len(fields) < 6 or fields[0] not in TMPFILES_TYPES:
            errors.append(f"{path}:{line_number}: expected tmpfiles.d type, path, mode, user, group, age")
    return errors


def validate_file(root: Path, path: Path) -> list[str]:
    relative = path.relative_to(root).as_posix()
    if relative in {"config/99-clisa-network.conf", "config/99-clisa-mem.conf"}:
        return validate_key_value(path)
    if relative == "config/99-clisa-cpu.conf":
        return validate_key_value(path, env=True)
    if relative.startswith("config/modprobe.d/"):
        return validate_modprobe(path)
    if relative.startswith("config/sddm.conf.d/"):
        return validate_ini(path)
    if relative == "config/10-looking-glass.conf":
        return validate_tmpfiles(path)
    return [f"{path}: no .conf validator registered for {relative}"]


def main() -> int:
    root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
    config_dir = root / "config"
    errors: list[str] = []
    files = sorted(config_dir.rglob("*.conf"))
    if not files:
        print(f"No .conf templates found in {config_dir}", file=sys.stderr)
        return 1
    for path in files:
        errors.extend(validate_file(root, path))
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print(f"Validated syntax for {len(files)} .conf templates")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
