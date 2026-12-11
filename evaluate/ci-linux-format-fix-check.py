#!/usr/bin/env python3
"""Capture Linux CI formatting/build/full-usertests/crash checks on CPUS=4.

Use --formatter for a clang-format 21 executable outside PATH. Results and logs
stay beside this script; --overwrite replaces only this CI maintenance run.
"""

import argparse
import hashlib
import json
import os
import re
import subprocess
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo


ROOT = Path(__file__).resolve().parent.parent
PREFIX = ROOT / "evaluate/ci-linux-format-fix"
SOURCE_PATHS = ["kernel", "user", "mkfs", "Makefile", "README"]
# Comments and literals must precede operators. Compare C tokens, rather than
# deleting whitespace (which could otherwise hide a change from + + to ++).
LEXER = re.compile(
    r'''(?P<space>\s+)|(?P<comment>//[^\n]*|/\*[\s\S]*?\*/)|'''
    r'''(?:u8|[LuU])?(?:"(?:\\[\s\S]|[^"\\])*"|'(?:\\[\s\S]|[^'\\])*')|'''
    r'''(?:[A-Za-z_]\w*)|(?:\.?\d[\w.]*(?:[eEpP][+-][\w.]*)?)|'''
    r'''(?:>>=|<<=|\.\.\.|->|\+\+|--|<<|>>|<=|>=|==|!=|&&|\|\||\*=|/=|%=|\+=|-=|&=|\^=|\|=|##)|[^\s]'''
)


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def tokens(content):
    return [match.group() for match in LEXER.finditer(content)
            if match.lastgroup not in ("space", "comment")]


def source_digest():
    files = sorted(git("ls-files", "-z", "--", *SOURCE_PATHS).decode().strip("\0").split("\0"))
    record = "".join(f"{p}\0{hashlib.sha256((ROOT / p).read_bytes()).hexdigest()}\n" for p in files)
    return hashlib.sha256(record.encode()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--formatter", default="clang-format-21")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    result_file = Path(str(PREFIX) + "-results.json")
    if result_file.exists() and not args.overwrite:
        parser.error("CI evidence already exists; use --overwrite for a new run")
    environment = dict(os.environ, CPUS="4")
    results = {
        "task": "Linux CI formatting fix — CPUS=4",
        "date": datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).isoformat(),
        "head": git("rev-parse", "HEAD").decode().strip(),
        "source_sha256": source_digest(), "source_unchanged": False,
        "formatter": "", "format_only_files": [], "checks": [], "error": None,
    }
    commands = [
        ("format", ["make", "fmt-check", f"CLANG_FORMAT={args.formatter}"], 60),
        ("clean", ["make", "clean"], 60),
        ("build", ["make", "kernel/kernel", "fs.img", "CPUS=4"], 180),
        ("usertests", ["./test-xv6.py", "usertests"], 700),
        ("crash", ["./test-xv6.py", "crash"], 1200),
    ]
    try:
        results["formatter"] = subprocess.check_output([args.formatter, "--version"], text=True).strip()
        if not re.search(r"version 21\.", results["formatter"]):
            raise RuntimeError("Use clang-format 21, matching the Linux CI version")
        paths = git("diff", "--name-only", "HEAD", "--", "kernel", "user", "mkfs").decode().splitlines()
        for name in paths:
            if Path(name).suffix not in (".c", ".h"):
                raise RuntimeError("Unexpected non-C source change: " + name)
            before = git("show", "HEAD:" + name).decode()
            if tokens(before) != tokens((ROOT / name).read_text()):
                raise RuntimeError("C token change beyond formatting: " + name)
        results["format_only_files"] = paths
        print(f"C token equivalence: PASS ({len(paths)} formatted files)", flush=True)
        Path(str(PREFIX) + "-source.patch").write_bytes(git("diff", "--binary", "HEAD", "--", *SOURCE_PATHS))
        for name, command, timeout in commands:
            log_path = Path(str(PREFIX) + f"-{name}.log")
            check = {"name": name, "command": " ".join(command), "status": "ERROR", "log": log_path.name}
            results["checks"].append(check)
            print("Running: " + check["command"], flush=True)
            with log_path.open("w") as log:
                log.write("$ " + check["command"] + "\nCPUS=4\n")
                log.flush()
                completed = subprocess.run(command, cwd=ROOT, env=environment,
                                           stdout=log, stderr=subprocess.STDOUT, timeout=timeout)
            check["returncode"] = completed.returncode
            output = log_path.read_text(errors="replace")
            passed = completed.returncode == 0
            if name == "usertests":
                passed = passed and "ALL TESTS PASSED" in output
            if name == "crash":
                passed = passed and len(re.findall(r"^OK$", output, re.MULTILINE)) == 3
            check["status"] = "PASS" if passed else "FAIL"
            print(f"{name}: {check['status']} ({log_path.name})", flush=True)
            if not passed:
                raise RuntimeError(f"CI check failed: {name}; see {log_path.name}")
    except Exception as exc:
        results["error"] = f"{type(exc).__name__}: {exc}"
        print(results["error"], flush=True)
    finally:
        results["source_unchanged"] = results["source_sha256"] == source_digest()
        result_file.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n")
        print("Saved: " + str(result_file.relative_to(ROOT)), flush=True)
    return int(bool(results["error"]) or not results["source_unchanged"])


if __name__ == "__main__":
    raise SystemExit(main())
