#!/usr/bin/env python3
"""Run or render measured CI crash-recovery evidence (Python standard library).

Render existing JSON: python3 evaluate/ci-crash-recovery-evaluation.py --overwrite
Run nine cases:       python3 evaluate/ci-crash-recovery-evaluation.py --run --overwrite

--run rebuilds/resets xv6's image through test-xv6.py. Do not run alongside
another QEMU session or test runner that uses this repository's fs.img.
"""

import argparse
import csv
from datetime import datetime
import hashlib
import html
import json
import os
from pathlib import Path
import platform
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from zoneinfo import ZoneInfo


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "evaluate"
PREFIX = "ci-crash-recovery"
RESULTS = OUT / f"{PREFIX}-results.json"
CSV = OUT / f"{PREFIX}-results.csv"
MARKDOWN = OUT / f"{PREFIX}-evaluation.md"
SVG = OUT / f"{PREFIX}-evaluation.svg"
PATCH = OUT / f"{PREFIX}-source.patch"
PROFILES = (
    ("cpus4-normal", 4, 0, 5),
    ("cpus4-delay4s", 4, 4, 2),
    ("cpus1-normal", 1, 0, 2),
)
TIMEOUT = 180
OWNER = "Trần Anh Đức — Member B — 20233337"
BASELINE_HEAD = "cbdfe6804575b6e17c67d985f2205bad57d00aa4"
BASELINE_FAILURE = ("https://github.com/Duc-HUST-ET1/OS-Project/actions/"
                    "runs/48761378957/job/149901905057")
BASELINE_SUCCESS = ("https://github.com/Duc-HUST-ET1/OS-Project/actions/"
                    "runs/48761940805/job/149903816308")


def timestamp():
    return datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).isoformat(timespec="seconds")


def command_output(command):
    result = subprocess.run(command, cwd=ROOT, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            timeout=15, check=True)
    return result.stdout.strip()


def source_identity():
    names = subprocess.check_output(
        ["git", "ls-files", "-z", "--", "kernel", "user", "mkfs", "Makefile",
         "README", "test-xv6.py"], cwd=ROOT).decode().split("\0")
    digest = hashlib.sha256()
    manifest = {}
    for name in sorted(filter(None, names)):
        content = (ROOT / name).read_bytes()
        manifest[name] = hashlib.sha256(content).hexdigest()
        encoded = name.encode()
        digest.update(len(encoded).to_bytes(8, "big"))
        digest.update(encoded)
        digest.update(len(content).to_bytes(8, "big"))
        digest.update(content)
    return {"head": command_output(["git", "rev-parse", "HEAD"]),
            "source_sha256": digest.hexdigest(), "files": manifest}


def runtime_identity(qemu):
    result = {"python": sys.version, "platform": platform.platform(),
              "qemu_path": qemu, "qemu": command_output([qemu, "--version"]),
              "make": command_output(["make", "--version"]).splitlines()[0]}
    compiler = shutil.which("riscv64-unknown-elf-gcc")
    if compiler:
        result["compiler"] = command_output([compiler, "--version"]).splitlines()[0]
    return result


def descendants(parent):
    """Find Linux descendants before terminating their parent on a timeout."""
    parents = {}
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            match = re.search(r"^PPid:\s+(\d+)$",
                              (entry / "status").read_text(), re.MULTILINE)
            if match:
                parents[int(entry.name)] = int(match.group(1))
        except (OSError, ValueError):
            continue
    found = {parent}
    while True:
        children = {pid for pid, ppid in parents.items() if ppid in found}
        if children.issubset(found):
            return found
        found.update(children)


def stop_timed_out(process):
    # QEMU's make process has its own session, so killing only the outer
    # process group would leave a guest using fs.img during the next case.
    pids = descendants(process.pid)
    for sig in (signal.SIGCONT, signal.SIGTERM):
        for pid in sorted(pids, reverse=True):
            try:
                os.kill(pid, sig)
            except ProcessLookupError:
                pass
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        pass
    for pid in sorted(pids, reverse=True):
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    process.wait(timeout=5)


def parse_case(case, output, returncode, timed_out):
    checkpoints = [{"committed_blocks": int(a), "paused_probes": int(b)}
                   for a, b in re.findall(
                       r"^Crash checkpoint: committed_blocks=(\d+), paused_probes=(\d+)\s*$",
                       output, re.MULTILINE)]
    postkill = [int(value) for value in re.findall(
        r"^Journal after kill: committed_blocks=(\d+)\s*$", output, re.MULTILINE)]
    ok_count = len(re.findall(r"^OK\s*$", output, re.MULTILINE))
    recovering = len(re.findall(r"^recovering\b", output, re.MULTILINE))
    f5_sizes = [int(value) for value in re.findall(
        r"^f5\s+2\s+\d+\s+(\d+)\s*$", output, re.MULTILINE)]
    checks = {
        "exit_zero": returncode == 0 and not timed_out,
        "three_plain_OK": ok_count == 3,
        "nonempty_checkpoint": bool(checkpoints) and all(
            item["committed_blocks"] > 0 and item["paused_probes"] > 0
            for item in checkpoints),
        "nonempty_postkill_journal": bool(postkill) and all(value > 0 for value in postkill),
        "replay_observed": recovering > 0,
        "f5_size_2000": bool(f5_sizes) and all(value == 2000 for value in f5_sizes),
        "no_FAIL_or_panic": re.search(r"\bFAIL\b|^panic:", output, re.MULTILINE) is None,
    }
    case.update({"returncode": returncode, "timed_out": timed_out,
                 "ok_count": ok_count, "checkpoints": checkpoints,
                 "postkill_journal_blocks": postkill, "recovering_lines": recovering,
                 "f5_sizes": f5_sizes, "checks": checks,
                 "status": "PASS" if all(checks.values()) else "FAIL"})
    return case


def run_case(profile, cpus, delay, index, real_qemu):
    case_id = f"{profile}-{index:02d}"
    log = OUT / f"{PREFIX}-{case_id}.log"
    guest_dir = OUT / PREFIX / case_id
    if guest_dir.is_symlink():
        raise ValueError(f"Refusing symlink transcript directory: {guest_dir}")
    if guest_dir.exists():
        shutil.rmtree(guest_dir)
    environment = os.environ.copy()
    environment.update(CPUS=str(cpus), XV6_TEST_LOG_DIR=str(guest_dir.relative_to(ROOT)))
    command = [sys.executable, "test-xv6.py", "crash"]
    case = {"case_id": case_id, "profile": profile, "cpus": cpus,
            "startup_delay_seconds": delay, "command": command,
            "timeout_seconds": TIMEOUT, "started_at": timestamp(),
            "host_log": str(log.relative_to(ROOT)),
            "guest_transcripts": str(guest_dir.relative_to(ROOT))}
    with tempfile.TemporaryDirectory(prefix="xv6-crash-qemu-") as temporary:
        if delay:
            wrapper = Path(temporary) / "qemu-system-riscv64"
            wrapper.write_text(
                f"#!{sys.executable}\nimport os, sys, time\n"
                "if not any(arg in ('--version', '-help', '--help', 'help') for arg in sys.argv[1:]):\n"
                f"    time.sleep({delay})\n"
                f"os.execv({real_qemu!r}, [{real_qemu!r}] + sys.argv[1:])\n")
            wrapper.chmod(0o755)
            environment["PATH"] = temporary + os.pathsep + environment.get("PATH", "")
        start = time.monotonic()
        timed_out = False
        with log.open("w") as stream:
            process = subprocess.Popen(command, cwd=ROOT, env=environment,
                                       stdout=stream, stderr=subprocess.STDOUT,
                                       start_new_session=True)
            try:
                returncode = process.wait(timeout=TIMEOUT)
            except subprocess.TimeoutExpired:
                timed_out = True
                stop_timed_out(process)
                returncode = process.returncode
                stream.write(f"\nEVALUATION TIMEOUT after {TIMEOUT} seconds\n")
        case["elapsed_seconds"] = round(time.monotonic() - start, 3)
        case["finished_at"] = timestamp()
    return parse_case(case, log.read_text(errors="replace"), returncode, timed_out)


def full_usertests():
    log = OUT / f"{PREFIX}-usertests-full.log"
    if not log.exists():
        return {"log": str(log.relative_to(ROOT)), "status": "NOT RECORDED"}
    output = log.read_text(errors="replace")
    passed = ("ALL TESTS PASSED" in output
              and re.search(r"\bFAIL\b|^panic:", output, re.MULTILINE) is None)
    return {"log": str(log.relative_to(ROOT)),
            "status": "PASS" if passed else "NOT PASSED / INCOMPLETE",
            "sha256": hashlib.sha256(log.read_bytes()).hexdigest()}


def perform_runs():
    qemu = shutil.which("qemu-system-riscv64")
    if not qemu:
        raise ValueError("qemu-system-riscv64 is not available on PATH")
    qemu = str(Path(qemu).resolve())
    patch = subprocess.check_output(
        ["git", "diff", "--binary", "HEAD", "--", "kernel", "user", "mkfs",
         "Makefile", "README", "test-xv6.py"], cwd=ROOT)
    PATCH.write_bytes(patch)
    data = {"task": "CI crash recovery harness and bounded logstress validation",
            "owner": OWNER, "started_at": timestamp(),
            "runtime": runtime_identity(qemu), "source_start": source_identity(),
            "source_patch": {"path": str(PATCH.relative_to(ROOT)),
                             "sha256": hashlib.sha256(patch).hexdigest()},
            "cases": []}
    for profile, cpus, delay, count in PROFILES:
        for index in range(1, count + 1):
            print(f"Running {profile}-{index:02d} (timeout {TIMEOUT}s)", flush=True)
            case = run_case(profile, cpus, delay, index, qemu)
            data["cases"].append(case)
            print(f"  {case['status']}: {case['elapsed_seconds']}s; "
                  f"OK={case['ok_count']}; replay lines={case['recovering_lines']}", flush=True)
            # Preserve completed cases even if the host run is interrupted later.
            RESULTS.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    data["source_end"] = source_identity()
    data["source_unchanged"] = data["source_start"] == data["source_end"]
    data["finished_at"] = timestamp()
    data["full_usertests"] = full_usertests()
    RESULTS.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    return data


def markdown_cell(value):
    return str(value).replace("|", "\\|").replace("\n", "<br>")


def artifact_link(path):
    value = Path(path)
    if value.parts and value.parts[0] == "evaluate":
        value = Path(*value.parts[1:])
    return f"[{markdown_cell(path)}](<{value.as_posix()}>)"


def numbers(values):
    return ", ".join(map(str, values)) or "—"


def assessment(data):
    expected = {f"{profile}-{i:02d}" for profile, _, _, count in PROFILES
                for i in range(1, count + 1)}
    cases = data.get("cases", [])
    actual = [case["case_id"] for case in cases]
    complete = len(actual) == len(expected) and set(actual) == expected
    return complete and data.get("source_unchanged") is True and all(
        case["status"] == "PASS" for case in cases)


def render_svg(data):
    escape = html.escape
    cases = data.get("cases", [])
    pieces = ['<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="380" '
              'viewBox="0 0 1000 380" role="img" aria-labelledby="title desc">',
              '<title id="title">Measured crash-recovery checks by profile</title>',
              '<desc id="desc">Observed passing runs divided by actual recorded runs. '
              'Small repeat counts do not establish reliability probabilities.</desc>',
              '<rect width="1000" height="380" fill="#ffffff"/>',
              '<g font-family="sans-serif" fill="#172b4d">',
              '<text x="30" y="36" font-size="22" font-weight="bold">CI crash recovery — observed runs</text>',
              '<text x="30" y="62" font-size="14">Member B: Trần Anh Đức · 20233337 · measured counts, not a reliability estimate</text>',
              '<text x="30" y="99" font-size="13">Profile</text>',
              '<text x="300" y="99" font-size="13">PASS / actual runs</text>',
              '<text x="690" y="99" font-size="13">Post-kill journal blocks (per run)</text>']
    for i, (profile, cpus, delay, expected) in enumerate(PROFILES):
        rows = [case for case in cases if case["profile"] == profile]
        passed = sum(case["status"] == "PASS" for case in rows)
        total = len(rows)
        y = 140 + i * 68
        width = 290 * passed / total if total else 0
        label = f"CPUS={cpus}, startup delay={delay}s"
        blocks = "; ".join(numbers(case["postkill_journal_blocks"]) for case in rows) or "not recorded"
        pieces.extend([
            f'<text x="30" y="{y}" font-size="15">{escape(label)}</text>',
            f'<text x="30" y="{y+19}" font-size="12" fill="#526477">planned n={expected}; actual n={total}</text>',
            f'<rect x="300" y="{y-17}" width="290" height="24" rx="3" fill="#e6ebf0"/>',
            f'<rect x="300" y="{y-17}" width="{width:.2f}" height="24" rx="3" fill="#23855b"/>',
            f'<text x="605" y="{y}" font-size="15">{passed}/{total}</text>',
            f'<text x="690" y="{y}" font-size="14">{escape(blocks)}</text>'])
    source = "unchanged" if data.get("source_unchanged") else "not confirmed unchanged"
    pieces.extend([
        f'<text x="30" y="345" font-size="13">Source during session: {escape(source)}. '
        f'Complete nine-case gate: {"PASS" if assessment(data) else "NOT PASSED"}.</text>',
        '</g></svg>'])
    SVG.write_text("\n".join(pieces) + "\n")


def render(data):
    cases = data.get("cases", [])
    columns = ["case_id", "cpus", "startup_delay_seconds", "status", "returncode",
               "elapsed_seconds", "ok_count", "checkpoint_blocks", "paused_probes",
               "postkill_journal_blocks", "recovering_lines", "f5_sizes", "host_log",
               "guest_transcripts"]
    with CSV.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        for case in cases:
            row = {key: case.get(key, "") for key in columns}
            row["checkpoint_blocks"] = numbers(item["committed_blocks"] for item in case["checkpoints"])
            row["paused_probes"] = numbers(item["paused_probes"] for item in case["checkpoints"])
            row["postkill_journal_blocks"] = numbers(case["postkill_journal_blocks"])
            row["f5_sizes"] = numbers(case["f5_sizes"])
            writer.writerow(row)
    start, end = data.get("source_start", {}), data.get("source_end", {})
    patch = data.get("source_patch", {})
    full = data.get("full_usertests", {"status": "NOT RECORDED"})
    lines = [
        "# CI crash recovery — evaluation",
        "", f"Owner: **{data.get('owner', OWNER)}**.", "",
        f"Recorded session: {data.get('started_at', 'not recorded')} → "
        f"{data.get('finished_at', 'not completed')} (Asia/Ho_Chi_Minh).", "",
        f"Nine-case gate: **{'PASS' if assessment(data) else 'NOT PASSED'}**. "
        f"Recorded cases: **{len(cases)} / 9**. These are actual measurements; missing runs are not filled in.",
        "", "## Previous CI failure and changes", "",
        "The previous CI run passed formatting, build and full usertests, then exhausted "
        "20 log-recovery attempts without observing replay. Its harness used fixed host "
        "sleeps and a single output read, and did not await QEMU/make cleanup before "
        "reusing the image. These are definite observation and process-lifecycle weaknesses.", "",
        f"The [push job]({BASELINE_FAILURE}) failed crash recovery after 20 attempts, "
        f"while the [pull-request job]({BASELINE_SUCCESS}) passed every step, including "
        f"crash recovery, for the same HEAD `{BASELINE_HEAD}`. Formatting, build and "
        "full usertests passed in both jobs. This is direct baseline nondeterminism "
        "evidence; without the old guest transcripts it does not identify the exact "
        "timing or disk-capacity condition in the failed job, or establish slow CI boot "
        "as the definite cause.", "",
        "The previous logstress also supplied a 500-byte buffer to a 2000-byte write, "
        "which read beyond that buffer. Six workers appending 250 × 2000 bytes each "
        "request about 3 MB against approximately 363 KiB of free image space; disk "
        "exhaustion was a potential additional cause. This capacity comparison does not "
        "prove that a particular failed attempt reached the disk-full condition.", "",
        "The revised `logstress --crash` uses a correctly sized 2000-byte buffer and "
        "reopens each of six files to overwrite from offset zero, keeping each file "
        "at 2000 bytes. Workers report readiness through a pipe; the coordinator syncs "
        "initial writes before printing READY. The host waits for shell/output patterns, "
        "pauses QEMU with SIGSTOP, reads the real journal header without modifying "
        "fs.img, and kills only after observing a nonempty committed header. A separate "
        "post-kill read must still show committed blocks. Cleanup is awaited before reboot.", "",
        "The mandatory replay and recovery assertions remain enabled: boot output "
        "must contain `^recovering`, `ls` must report f5 size 2000, and both orphan "
        "recovery tests must pass. No kernel hook or fabricated journal is used.", "",
        "## Candidate identity", "",
        "| Item | Recorded value |", "|---|---|",
        f"| HEAD at start | `{start.get('head', 'not recorded')}` |",
        f"| HEAD at end | `{end.get('head', 'not recorded')}` |",
        f"| Tracked source SHA-256 at start | `{start.get('source_sha256', 'not recorded')}` |",
        f"| Tracked source SHA-256 at end | `{end.get('source_sha256', 'not recorded')}` |",
        f"| Working-tree source patch SHA-256 | `{patch.get('sha256', 'not recorded')}` |",
        f"| HEAD and source unchanged | {data.get('source_unchanged', 'not checked')} |", "",
        "The digest covers tracked files under kernel/, user/ and mkfs/, plus Makefile, "
        "README and test-xv6.py. JSON contains per-file hashes and runtime versions. "
        "A working-tree candidate is identified by HEAD plus these source hashes; "
        "it is not an already merged release revision.", "",
        "## Case measurements", "",
        "| Case | CPUs | Startup delay (s) | Result | Elapsed (s) | OK | Checkpoint blocks | "
        "Paused probes | Post-kill blocks | Replay lines | f5 bytes |",
        "|---|---:|---:|---|---:|---:|---|---|---|---:|---|",
    ]
    for case in cases:
        checkpoints = case["checkpoints"]
        lines.append("| " + " | ".join(map(markdown_cell, (
            case["case_id"], case["cpus"], case["startup_delay_seconds"], case["status"],
            case["elapsed_seconds"], case["ok_count"],
            numbers(item["committed_blocks"] for item in checkpoints),
            numbers(item["paused_probes"] for item in checkpoints),
            numbers(case["postkill_journal_blocks"]), case["recovering_lines"],
            numbers(case["f5_sizes"])))) + " |")
    lines.extend(["", f"![Observed crash-recovery runs]({SVG.name})", "",
        "A case passes only with return code 0, exactly three plain OK lines, a "
        "nonempty committed checkpoint and post-kill header, observed replay, f5 size "
        "2000, and no FAIL or kernel panic. The session gate additionally requires all "
        "nine planned cases and unchanged source/HEAD.", "",
        "Elapsed seconds measure the entire host command, including build/image reset "
        "and all reboots; they are not filesystem latency. The delay profile adds "
        "four seconds before every actual QEMU launch, while --version/-help remain "
        "immediate. CPUS=1 complements the required CPUS=4 runs.", "",
        "## Limits", "",
        "These small repeat counts show the recorded pass/fail observations. They "
        "do not establish a reliability probability, prove all crash windows, or "
        "establish that concurrency races are absent. Journal-block and probe counts "
        "vary with scheduling and in-flight I/O.", "",
        "The f5 initial data is synced before the checkpoint and later writes repeat "
        "the same bytes. The file-size check therefore provides a replay-path smoke "
        "test; it does not verify persistence of the latest unique file contents, "
        "validate every replayed byte, or cover every power-loss window. The post-kill "
        "header and boot replay checks provide the separate evidence that actual "
        "journal recovery occurred.", "",
        "The checkpoint workload performs bounded overwrites after synced initial "
        "file creation. It does not establish coverage of allocation at the instant "
        "of a crash or of file growth across a crash; those require separate cases.", "",
        "## Separate full usertests evidence", "",
        f"Recorded full-usertests log status: **{full['status']}**.",
    ])
    if full.get("log"):
        lines.extend(["", artifact_link(full["log"]) + "."])
    lines.extend(["", "The full-usertests log is produced separately. Its presence or "
                  "success is checked from the file; the crash repetitions do not rerun "
                  "full usertests or independently establish its source identity.", "",
        "## Commands and evidence", "", "```sh",
        "python3 evaluate/ci-crash-recovery-evaluation.py --run --overwrite",
        "# Render the saved measurements without starting QEMU:",
        "python3 evaluate/ci-crash-recovery-evaluation.py --overwrite", "```", "",
        "Each run executes `CPUS=<profile> python3 test-xv6.py crash` sequentially "
        "with a 180-second command timeout. Run this script without another process "
        "using this repository's fs.img.", "",
        f"Raw results: [{RESULTS.name}]({RESULTS.name}). "
        f"CSV: [{CSV.name}]({CSV.name}).", "",
    ])
    if patch.get("path"):
        lines.extend(["", "Recorded source patch: " + artifact_link(patch["path"]) + ".", ""])
    lines.extend(["| Case | Host log | Guest transcripts | Failed checks |", "|---|---|---|---|"])
    for case in cases:
        failed = ", ".join(key for key, passed in case["checks"].items() if not passed) or "None"
        lines.append(f"| {case['case_id']} | {artifact_link(case['host_log'])} | "
                     f"{artifact_link(case['guest_transcripts'])} | {failed} |")
    MARKDOWN.write_text("\n".join(lines) + "\n")
    render_svg(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="Run nine sequential crash-test cases")
    parser.add_argument("--overwrite", action="store_true", help="Replace this task's existing evidence")
    args = parser.parse_args()
    outputs = [CSV, MARKDOWN, SVG]
    if args.run:
        outputs.extend([RESULTS, PATCH])
        for profile, _, _, count in PROFILES:
            for i in range(1, count + 1):
                case_id = f"{profile}-{i:02d}"
                outputs.extend([OUT / f"{PREFIX}-{case_id}.log", OUT / PREFIX / case_id])
    existing = [str(path.relative_to(ROOT)) for path in outputs if path.exists()]
    if existing and not args.overwrite:
        parser.error("Evidence already exists; use --overwrite: " + ", ".join(existing))
    try:
        OUT.mkdir(exist_ok=True)
        if args.run:
            data = perform_runs()
        else:
            if not RESULTS.exists():
                parser.error(f"No saved results: {RESULTS.relative_to(ROOT)}; use --run first")
            data = json.loads(RESULTS.read_text())
        render(data)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f"Evaluation error: {error}\n")
    print(f"{'PASS' if assessment(data) else 'NOT PASSED'}: {MARKDOWN.relative_to(ROOT)}")
    return 0 if assessment(data) else 1


if __name__ == "__main__":
    sys.exit(main())
