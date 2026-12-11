#!/usr/bin/env python3
"""Clean-build and capture the Week 8 Member B candidate suite on CPUS=4.

Requires pexpect and the project's existing RISC-V/QEMU toolchain.
Run from any directory. Outputs stay in evaluate/; --overwrite reruns this task.
Afterward run week-8-task-2-member-b-candidate-evaluation.py to render the data.
"""

import argparse
import hashlib
import json
import re
import subprocess
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pexpect


ROOT = Path(__file__).resolve().parent.parent
PREFIX = ROOT / "evaluate/week-8-task-2-member-b-candidate"
SOURCE_PATHS = ["kernel", "user", "mkfs", "Makefile", "README"]
PROMPT = r"(?m)^\$ "
TESTS = [
    ("clonecheck", 30, [r"clonecheck: PASS \(worker ran and exact TID \d+ joined, retval=0x123456789ABCDEF0\)"]),
    ("joinkillwait", 120, [r"PASS 10 concurrent join/kill/wait rounds", r"SUMMARY PASS \(concurrent join/kill/wait\)"]),
    *[(f"killrace {n}", 120, [f"PASS {n} concurrent kill/reap", r"PASS clone/join in every reused child address space", r"SUMMARY PASS \(2 stress checks\)"])
      for n in (100, 250, 500)],
    ("lifecyclecheck", 120, [r"SUMMARY PASS \(7 policy checks\)"]),
    ("threadtest", 120, [r"\[PASS\] Test 1", r"\[PASS\] Test 2", r"\[PASS\] Test 3"]),
    ("leaktest", 180, [r"Free pages: before = (\d+), after = \d+, diff = 0", r"TAT CA 7 BAI TEST RO RI BO NHO DEU PASS"]),
    ("usertests -q", 600, [r"ALL TESTS PASSED"]),
]


def output_path(suffix):
    return Path(str(PREFIX) + suffix)


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_digest():
    files = sorted(git("ls-files", "-z", "--", *SOURCE_PATHS).decode().strip("\0").split("\0"))
    content = "".join(f"{name}\0{sha256(ROOT / name)}\n" for name in files)
    return hashlib.sha256(content.encode()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--overwrite", action="store_true", help="replace this task's captured run")
    args = parser.parse_args()
    result_path = output_path("-results.json")
    reserved = [output_path(s) for s in ("-results.json", "-build.log", "-qemu.log", "-source.patch")]
    if not args.overwrite and any(path.exists() for path in reserved):
        parser.error("this task already has evidence; use --overwrite to rerun it")

    patch_path = output_path("-source.patch")
    patch_path.write_bytes(git("diff", "--no-ext-diff", "--binary", "HEAD", "--", *SOURCE_PATHS))
    results = {
        "task": "Week 8 Task 2 — Member B candidate regression, CPUS=4",
        "owner": "Trần Anh Đức — 20233337 (Member B)",
        "date": datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).isoformat(),
        "head": git("rev-parse", "HEAD").decode().strip(),
        "source_sha256": source_digest(),
        "source_unchanged": False,
        "patch_sha256": sha256(patch_path),
        "kernel_sha256": "", "fs_initial_sha256": "",
        "build": {"status": "ERROR", "compiler_warnings": 0, "linker_warnings": 0,
                  "log": output_path("-build.log").name},
        "gates": [], "killrace": [], "error": None,
        "logs": {"build": output_path("-build.log").name,
                 "qemu": output_path("-qemu.log").name, "patch": patch_path.name},
    }
    child = None
    qemu_log = None
    try:
        print(results["task"], flush=True)
        print(results["owner"], flush=True)
        with output_path("-build.log").open("w", encoding="utf-8") as build_log:
            for command in (["make", "clean"], ["make", "kernel/kernel", "fs.img", "CPUS=4"]):
                build_log.write("$ " + " ".join(command) + "\n")
                build_log.flush()
                subprocess.run(command, cwd=ROOT, stdout=build_log, stderr=subprocess.STDOUT, check=True)
        warnings = [line for line in output_path("-build.log").read_text().splitlines() if "warning:" in line.lower()]
        linker = [line for line in warnings if re.search(r"(?:^|[-/])ld:", line)]
        results["build"].update(status="PASS", compiler_warnings=len(warnings)-len(linker), linker_warnings=len(linker))
        results["build"]["warnings"] = warnings
        results["kernel_sha256"] = sha256(ROOT / "kernel/kernel")
        results["fs_initial_sha256"] = sha256(ROOT / "fs.img")
        print("Clean build: PASS; warnings: " + str(warnings), flush=True)

        qemu_log = output_path("-qemu.log").open("w", encoding="utf-8")
        qemu_log.write(f"{results['task']}\nOwner: {results['owner']}\nHEAD: {results['head']}\n"
                       f"Source SHA256: {results['source_sha256']}\n$ make qemu CPUS=4\n")
        qemu_log.flush()
        child = pexpect.spawn("make", ["qemu", "CPUS=4"], cwd=str(ROOT), encoding="utf-8", codec_errors="replace", echo=False)
        child.logfile_read = qemu_log
        child.expect(PROMPT, timeout=60)
        for command, timeout, patterns in TESTS:
            print(f"Running: {command}", flush=True)
            gate = {"command": command, "status": "ERROR", "evidence": "", "output": ""}
            results["gates"].append(gate)
            child.sendline(command)
            try:
                child.expect(PROMPT, timeout=timeout)
            except (pexpect.TIMEOUT, pexpect.EOF):
                gate["output"] = child.before or ""
                gate["evidence"] = "Timeout or QEMU exited before returning to the shell"
                raise
            gate["output"] = child.before.replace("\r", "")
            missing = [p for p in patterns if not re.search(p, gate["output"])]
            failure = (re.search(r"\bFAIL(?:ED)?\b", gate["output"])
                       or re.search(r"panic:", gate["output"], re.IGNORECASE))
            gate["status"] = "PASS" if not missing and not failure else "FAIL"
            useful = [line for line in gate["output"].splitlines()
                      if "PASS" in line or "Free pages:" in line or "METRICS" in line]
            gate["evidence"] = "; ".join(line.strip() for line in useful)
            if missing:
                gate["evidence"] += "; Missing expected markers: " + repr(missing)
            if failure:
                gate["evidence"] += "; Failure marker: " + failure.group()
            if command.startswith("killrace "):
                metrics = re.search(r"METRICS rounds=(\d+) kill_ok=(\d+) kill_rejected=(\d+) elapsed_ticks=(\d+)", gate["output"])
                if not metrics or int(metrics[1]) != int(command.split()[1]):
                    gate["status"] = "FAIL"
                    gate["evidence"] += "; Missing/mismatched killrace metrics"
                else:
                    row = dict(zip(("rounds", "kill_ok", "kill_rejected", "elapsed_ticks"), map(int, metrics.groups())))
                    results["killrace"].append(dict(row, status=gate["status"]))
            print(f"{command}: {gate['status']} — {gate['evidence']}", flush=True)
            if gate["status"] != "PASS":
                raise RuntimeError(f"Regression gate failed: {command}")
    except Exception as exc:
        results["error"] = f"{type(exc).__name__}: {exc}"
        if results["build"]["status"] == "ERROR":
            results["build"]["status"] = "FAIL"
        print(results["error"], flush=True)
    finally:
        if child is not None and child.isalive():
            child.sendcontrol("a")
            child.send("x")
            try:
                child.expect(pexpect.EOF, timeout=10)
            except pexpect.TIMEOUT:
                child.terminate(force=True)
        if qemu_log is not None:
            qemu_log.close()
        results["source_unchanged"] = results["source_sha256"] == source_digest()
        result_path.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Saved: {result_path.relative_to(ROOT)}", flush=True)
    return 0 if (not results["error"] and results["source_unchanged"] and len(results["gates"]) == len(TESTS)
                 and all(gate["status"] == "PASS" for gate in results["gates"])) else 1


if __name__ == "__main__":
    raise SystemExit(main())
