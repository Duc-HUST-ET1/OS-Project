#!/usr/bin/env python3
"""Measure the CI crash-workload readiness barrier using the Python standard library.

Render saved JSON: python3 evaluate/ci-crash-ready-barrier-evaluation.py --overwrite
Run twelve cases: python3 evaluate/ci-crash-ready-barrier-evaluation.py --run --overwrite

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
PREFIX = "ci-crash-ready-barrier"
RESULTS = OUT / f"{PREFIX}-results.json"
CSV = OUT / f"{PREFIX}-results.csv"
MARKDOWN = OUT / f"{PREFIX}-evaluation.md"
SVG = OUT / f"{PREFIX}-evaluation.svg"
PATCH = OUT / f"{PREFIX}-source.patch"
PROFILES = (
    ("cpus4-normal", 4, 0, False, 5),
    ("cpus4-delay4s", 4, 4, False, 2),
    ("cpus4-onehostcpu", 4, 0, True, 3),
    ("cpus1-normal", 1, 0, False, 2),
)
PLANNED_CASES = sum(count for _, _, _, _, count in PROFILES)
TIMEOUT = 180
OWNER = "Trần Anh Đức — Member B — 20233337"
BASELINE_HEAD = "e5549a1990edf5e8fbefd90ed0999daf93e96e57"
SYNCED = r"^logstress: SYNCED workers=6 bytes=2000$"
READY = r"^logstress: READY workers=6 bytes=2000$"
INITIALIZED = r"^logstress: INITIALIZED workers=6 bytes=2000$"
# Stopping QEMU can append its diagnostic before the guest emits the row's
# newline. Accept that exact shutdown form; 20000 and arbitrary suffixes fail.
GUEST_F5_2000 = (r"^f5[ \t]+2[ \t]+\d+[ \t]+2000[ \t]*"
                 r"(?:$|qemu-system-riscv64: terminating on signal 15 from pid "
                 r"\d+ \([^\r\n()]+\)[ \t]*$)")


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
    # Include this evaluator even before its first commit. Runtime inputs and
    # validation logic must both stay unchanged during an evidence session.
    names.append(str(Path(__file__).resolve().relative_to(ROOT)))
    digest = hashlib.sha256()
    manifest = {}
    for name in sorted(set(filter(None, names))):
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
    initialized = list(re.finditer(INITIALIZED, output, re.MULTILINE))
    synced = list(re.finditer(SYNCED, output, re.MULTILINE))
    ready = list(re.finditer(READY, output, re.MULTILINE))
    guest_dir = ROOT / case["guest_transcripts"]
    transcripts = []
    guest_texts = {}
    affinities = []
    for path in sorted(guest_dir.glob("*.log")):
        content = path.read_bytes()
        guest_texts[path.name] = content.decode("utf-8", "replace")
        transcripts.append({"path": str(path.relative_to(ROOT)), "bytes": len(content),
                            "sha256": hashlib.sha256(content).hexdigest()})
        for match in re.finditer(r"^EVALUATION QEMU host_cpu_affinity=([\d,]+) "
                                 r"startup_delay_seconds=(\d+)\s*$",
                                 guest_texts[path.name], re.MULTILINE):
            affinities.append({"transcript": path.name,
                               "host_cpu_affinity": [int(cpu) for cpu in match[1].split(",")],
                               "startup_delay_seconds": int(match[2])})
    before = [content for name, content in guest_texts.items()
              if re.fullmatch(r"log-\d+-before-crash\.log", name)]
    reboots = [content for name, content in guest_texts.items()
               if re.fullmatch(r"log-\d+-reboot\.log", name)]
    def barrier_seen(content):
        initial = re.search(INITIALIZED, content, re.MULTILINE)
        first = re.search(SYNCED, content, re.MULTILINE)
        second = re.search(READY, content, re.MULTILINE)
        return bool(initial and first and second and initial.start() < first.start() < second.start())
    required_names = {"forphan-before-crash.log", "forphan-reboot.log",
                      "dorphan-before-crash.log", "dorphan-reboot.log"}
    checks = {
        "exit_zero": returncode == 0 and not timed_out,
        "three_plain_OK": ok_count == 3,
        "host_initialized_synced_ready_order": bool(initialized)
            and len(initialized) == len(synced) == len(ready)
            and all(initial.start() < first.start() < second.start()
                    for initial, first, second in zip(initialized, synced, ready)),
        "saved_guest_barrier": bool(before) and all(barrier_seen(text) for text in before),
        "saved_guest_replay": bool(reboots) and any(
            re.search(r"^recovering\b", text, re.MULTILINE)
            and re.search(GUEST_F5_2000, text, re.MULTILINE)
            for text in reboots),
        "complete_guest_transcripts": required_names.issubset(guest_texts) and bool(before) and bool(reboots),
        "guest_cpus_verified": bool(transcripts) and all(
            re.search(rf"(?:^|\s)-smp\s+{case['cpus']}(?:\s|$)", text)
            for text in guest_texts.values()),
        "qemu_affinity_and_delay_verified": len(affinities) == len(transcripts)
            and all(item["host_cpu_affinity"] == case["host_cpu_affinity"]
                    and item["startup_delay_seconds"] == case["startup_delay_seconds"]
                    for item in affinities),
        "nonempty_checkpoint": bool(checkpoints) and all(
            item["committed_blocks"] > 0 and item["paused_probes"] > 0
            for item in checkpoints),
        "nonempty_postkill_journal": bool(postkill) and len(postkill) == len(checkpoints)
            and all(value > 0 for value in postkill),
        "replay_observed": recovering > 0,
        "f5_size_2000": bool(f5_sizes) and all(value == 2000 for value in f5_sizes),
        "no_FAIL_or_panic": re.search(r"\bFAIL\b|^panic:", output, re.MULTILINE) is None
            and all(re.search(r"^panic:", text, re.MULTILINE) is None for text in guest_texts.values()),
    }
    case.update({"returncode": returncode, "timed_out": timed_out,
                 "ok_count": ok_count, "checkpoints": checkpoints,
                 "postkill_journal_blocks": postkill, "recovering_lines": recovering,
                 "f5_sizes": f5_sizes, "initialized_lines": len(initialized),
                 "synced_lines": len(synced), "ready_lines": len(ready),
                 "transcript_manifest": transcripts, "observed_qemu_affinities": affinities,
                 "checks": checks,
                 "status": "PASS" if all(checks.values()) else "FAIL"})
    return case


def run_case(profile, cpus, delay, one_host_cpu, index, real_qemu):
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
    allowed = sorted(os.sched_getaffinity(0))
    affinity = allowed[:1] if one_host_cpu else allowed
    case = {"case_id": case_id, "profile": profile, "cpus": cpus,
            "startup_delay_seconds": delay, "command": command,
            "host_cpu_affinity": affinity,
            "qemu_affinity_policy": "one allowed host CPU" if one_host_cpu else "inherit allowed host CPUs",
            "timeout_seconds": TIMEOUT, "started_at": timestamp(),
            "host_log": str(log.relative_to(ROOT)),
            "guest_transcripts": str(guest_dir.relative_to(ROOT))}
    with tempfile.TemporaryDirectory(prefix="xv6-ready-barrier-qemu-") as temporary:
        wrapper = Path(temporary) / "qemu-system-riscv64"
        wrapper.write_text(
            f"#!{sys.executable}\nimport os, sys, time\n"
            "if not any(arg in ('--version', '-help', '--help', 'help') for arg in sys.argv[1:]):\n"
            f"    os.sched_setaffinity(0, {affinity!r})\n"
            "    actual = ','.join(map(str, sorted(os.sched_getaffinity(0))))\n"
            f"    print('EVALUATION QEMU host_cpu_affinity=' + actual + ' startup_delay_seconds={delay}', flush=True)\n"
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
        return {"status": "NOT RECORDED for this candidate"}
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
    data = {"task": "CI crash-workload readiness barrier after READY timeout",
            "owner": OWNER, "started_at": timestamp(),
            "runtime": runtime_identity(qemu), "source_start": source_identity(),
            "source_patch": {"path": str(PATCH.relative_to(ROOT)),
                             "sha256": hashlib.sha256(patch).hexdigest()},
            "cases": []}
    for profile, cpus, delay, one_host_cpu, count in PROFILES:
        for index in range(1, count + 1):
            print(f"Running {profile}-{index:02d} (timeout {TIMEOUT}s)", flush=True)
            case = run_case(profile, cpus, delay, one_host_cpu, index, qemu)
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
    expected = {f"{profile}-{i:02d}" for profile, _, _, _, count in PROFILES
                for i in range(1, count + 1)}
    cases = data.get("cases", [])
    actual = [case["case_id"] for case in cases]
    complete = len(actual) == len(expected) and set(actual) == expected
    return complete and data.get("source_unchanged") is True and all(
        case["status"] == "PASS" for case in cases)


def profile_label(cpus, delay, one_host_cpu):
    return f"CPUS={cpus}, delay={delay}s" + (", one host CPU" if one_host_cpu else "")


def render_svg(data):
    escape = html.escape
    cases = data.get("cases", [])
    pieces = ['<svg xmlns="http://www.w3.org/2000/svg" width="1060" height="450" '
              'viewBox="0 0 1060 450" role="img" aria-labelledby="title desc">',
              '<title id="title">Measured crash readiness barrier checks by profile</title>',
              '<desc id="desc">Passing runs divided by actual recorded runs; guest CPUs '
              'are distinct from allowed host CPUs. No reliability probability is inferred.</desc>',
              '<rect width="1060" height="450" fill="#ffffff"/>',
              '<g font-family="sans-serif" fill="#172b4d">',
              '<text x="30" y="36" font-size="22" font-weight="bold">CI crash readiness barrier — observed runs</text>',
              '<text x="30" y="62" font-size="14">Member B: Trần Anh Đức · 20233337 · measured counts, not a reliability estimate</text>',
              '<text x="30" y="99" font-size="13">Profile</text>',
              '<text x="380" y="99" font-size="13">PASS / actual runs</text>',
              '<text x="760" y="99" font-size="13">Post-kill blocks (per run)</text>']
    for index, (profile, cpus, delay, one_host_cpu, expected) in enumerate(PROFILES):
        rows = [case for case in cases if case["profile"] == profile]
        passed = sum(case["status"] == "PASS" for case in rows)
        total = len(rows)
        y = 140 + index * 68
        width = 280 * passed / total if total else 0
        blocks = "; ".join(numbers(case["postkill_journal_blocks"]) for case in rows) or "not recorded"
        pieces.extend([
            f'<text x="30" y="{y}" font-size="15">{escape(profile_label(cpus, delay, one_host_cpu))}</text>',
            f'<text x="30" y="{y+19}" font-size="12" fill="#526477">planned n={expected}; actual n={total}</text>',
            f'<rect x="380" y="{y-17}" width="280" height="24" rx="3" fill="#e6ebf0"/>',
            f'<rect x="380" y="{y-17}" width="{width:.2f}" height="24" rx="3" fill="#23855b"/>',
            f'<text x="680" y="{y}" font-size="15">{passed}/{total}</text>',
            f'<text x="760" y="{y}" font-size="14">{escape(blocks)}</text>'])
    source = "unchanged" if data.get("source_unchanged") else "not confirmed unchanged"
    pieces.extend([
        f'<text x="30" y="421" font-size="13">Source during session: {escape(source)}. '
        f'Complete {PLANNED_CASES}-case gate: {"PASS" if assessment(data) else "NOT PASSED"}.</text>',
        '</g></svg>'])
    SVG.write_text("\n".join(pieces) + "\n")


def render(data):
    cases = data.get("cases", [])
    columns = ["case_id", "cpus", "startup_delay_seconds", "host_cpu_affinity", "status",
               "returncode", "elapsed_seconds", "ok_count", "initialized_lines",
               "synced_lines", "ready_lines", "checkpoint_blocks", "paused_probes",
               "postkill_journal_blocks", "recovering_lines", "f5_sizes", "host_log",
               "guest_transcripts", "failed_checks"]
    with CSV.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        for case in cases:
            row = {key: case.get(key, "") for key in columns}
            row["host_cpu_affinity"] = numbers(case["host_cpu_affinity"])
            row["checkpoint_blocks"] = numbers(item["committed_blocks"] for item in case["checkpoints"])
            row["paused_probes"] = numbers(item["paused_probes"] for item in case["checkpoints"])
            row["postkill_journal_blocks"] = numbers(case["postkill_journal_blocks"])
            row["f5_sizes"] = numbers(case["f5_sizes"])
            row["failed_checks"] = ", ".join(key for key, passed in case["checks"].items() if not passed)
            writer.writerow(row)
    start, end = data.get("source_start", {}), data.get("source_end", {})
    patch = data.get("source_patch", {})
    full = data.get("full_usertests", {"status": "NOT RECORDED for this candidate"})
    passed = sum(case["status"] == "PASS" for case in cases)
    lines = [
        "# CI crash readiness barrier — evaluation",
        "", f"Owner: **{data.get('owner', OWNER)}**.", "",
        f"Recorded session: {data.get('started_at', 'not recorded')} → "
        f"{data.get('finished_at', 'not completed')} (Asia/Ho_Chi_Minh).", "",
        f"{PLANNED_CASES}-case gate: **{'PASS' if assessment(data) else 'NOT PASSED'}**. "
        f"Recorded cases: **{len(cases)} / {PLANNED_CASES}**; passing recorded cases: **{passed} / {len(cases)}**. "
        "Missing observations are not filled in.",
        "", "## Why another fix was needed", "",
        f"After the first crash-harness fix (local baseline revision `{BASELINE_HEAD}`), the user reported a CI run "
        "failing after 31 seconds while waiting for "
        "`^logstress: READY workers=6 bytes=2000$`. Its captured guest output reached "
        "the shell and echoed the logstress command, but did not print READY before termination. "
        "Formatting was not the reported failing stage. This transcript localizes the observed "
        "timeout to the readiness wait; it does not show exactly which worker or kernel operation blocked.",
        "", "The [previous local evaluation](ci-crash-recovery-evaluation.md) recorded 9/9 passing runs "
        "for the earlier candidate. That evidence remains historical and has not been overwritten. "
        "The subsequent CI failure demonstrates that the earlier sample and profiles were insufficient "
        "to establish CI stability; a 9/9 sample did not prove the readiness protocol was race-free.",
        "", "The first 12-case run of the new readiness barrier returned 0 and printed three "
        "OK lines in all 12 commands. Evaluator version 1 classified 4 cases PASS and "
        "8 cases FAIL solely because its saved-guest f5 parser required a newline after "
        "2000. In those eight transcripts QEMU's signal-15 shutdown diagnostic was appended "
        "directly after the correct size; the host size assertion had already passed. "
        "The [complete parser-v1 evidence archive](ci-crash-ready-barrier-parser-v1/README.md) "
        "preserves that script, classifications and raw logs. Those results have not been "
        "relabeled. This evaluator accepts only a complete 2000-byte row or the exact "
        "known shutdown-diagnostic suffix; it still rejects size 20000 and arbitrary "
        "suffixes. The measurements below come from a separate new 12-case run with the "
        "corrected evaluator; the host's numeric size assertion is unchanged.",
        "", "Source review found that the initial implementation let workers enter their continuous "
        "write loop immediately after acknowledging initialization. The coordinator then called "
        "sync while those workers could continue generating journal activity. This was a protocol "
        "weakness. The user-provided guest transcript alone cannot establish that this was the exact "
        "blocked operation in the failed CI run.",
        "", "## Readiness protocol under test", "",
        "1. Each worker creates its file, writes 2000 initial bytes, closes its file descriptor, "
        "and acknowledges initialization through the readiness pipe.",
        "2. Each worker waits on a separate start pipe and cannot begin its continuous overwrite loop yet.",
        "3. After all six acknowledgements, the coordinator prints INITIALIZED, syncs the initial "
        "files while workers remain blocked, and prints SYNCED.",
        "4. The coordinator releases all workers, prints READY, and the workers begin the bounded overwrite workload.",
        "5. The host requires INITIALIZED → SYNCED → READY within one shared 30-second deadline "
        "before it looks for a committed journal checkpoint. Extending one phase cannot reset the total deadline.",
        "", "The existing crash assertions remain active: the real journal header must be nonempty "
        "at the checkpoint and after kill; reboot must show actual replay; f5 must have size 2000; "
        "and both orphan recovery tests must pass. The harness does not fabricate the journal or "
        "add a test hook to the kernel.",
        "", "## Candidate identity", "",
        "| Item | Recorded value |", "|---|---|",
        f"| HEAD at start | `{start.get('head', 'not recorded')}` |",
        f"| HEAD at end | `{end.get('head', 'not recorded')}` |",
        f"| Source SHA-256 at start | `{start.get('source_sha256', 'not recorded')}` |",
        f"| Source SHA-256 at end | `{end.get('source_sha256', 'not recorded')}` |",
        f"| Tracked source patch SHA-256 | `{patch.get('sha256', 'not recorded')}` |",
        f"| HEAD and source unchanged | {data.get('source_unchanged', 'not checked')} |", "",
        "The source digest includes tracked files in kernel/, user/ and mkfs/, Makefile, README, "
        "test-xv6.py, and this evaluator (including before its first commit). JSON stores per-file "
        "hashes, runtime versions and guest-transcript hashes. The source patch records tracked "
        "runtime changes against HEAD. A working-tree candidate is identified by HEAD plus these "
        "hashes; it is not an already merged release revision.",
        "", "## Case measurements", "",
        "| Case | Guest CPUs | Delay (s) | Host affinity | Result | Elapsed (s) | OK | "
        "INIT/SYNC/READY | Checkpoint blocks | Post-kill blocks | Replay lines | f5 bytes |",
        "|---|---:|---:|---|---|---:|---:|---|---|---|---:|---|",
    ]
    for case in cases:
        affinity = case["host_cpu_affinity"]
        affinity_label = (f"CPU {affinity[0]}" if len(affinity) == 1
                          else f"{len(affinity)} allowed CPUs (JSON)")
        phases = "/".join(str(case.get(key, 0)) for key in
                          ("initialized_lines", "synced_lines", "ready_lines"))
        lines.append("| " + " | ".join(map(markdown_cell, (
            case["case_id"], case["cpus"], case["startup_delay_seconds"], affinity_label,
            case["status"], case["elapsed_seconds"], case["ok_count"], phases,
            numbers(item["committed_blocks"] for item in case["checkpoints"]),
            numbers(case["postkill_journal_blocks"]), case["recovering_lines"],
            numbers(case["f5_sizes"])))) + " |")
    lines.extend(["", f"![Observed readiness-barrier runs]({SVG.name})", "",
        "Each passing case must return 0, print exactly three plain OK lines, observe all "
        "three readiness phases in order in both host and saved guest output, and satisfy "
        "the real-checkpoint, post-kill, replay and f5 assertions. All six guest transcripts "
        "must be saved, every QEMU launch must confirm the profile's guest CPU count and "
        "configured host affinity/delay, and no FAIL or kernel panic may appear. The session "
        f"gate also requires all {PLANNED_CASES} planned cases and unchanged source/HEAD.", "",
        "Elapsed time includes build/image reset and every QEMU reboot; it is not filesystem "
        "latency. Delay=4s adds four seconds before every actual QEMU launch; version/help "
        "queries stay immediate. The one-host-CPU profile keeps four guest CPUs but pins "
        "the QEMU process to the first CPU in the evaluator's allowed host affinity set. "
        "That changes host scheduling pressure; it does not simulate a four-core physical board. "
        "The wrapper records the effective affinity immediately before exec, and QEMU threads "
        "inherit it. Normal profiles inherit all CPUs available to this evaluator.", "",
        "## Baseline and local reproduction", "",
        "The CI readiness timeout is the user-reported failure above. A single separate local "
        "run of the original revision passed all three crash subtests; it did not reproduce "
        "the timeout locally. This difference is recorded, not treated as a reproduction or "
        "as evidence that the CI report was invalid. Local QEMU/compiler versions are saved "
        "in JSON; their equality to the failed CI runner's versions has not been established.",
    ])
    baseline = OUT / f"{PREFIX}-baseline-cpus4.log"
    failure = OUT / f"{PREFIX}-ci-failure.txt"
    if baseline.exists():
        lines.extend(["", "Original-revision local command log: " +
                      artifact_link(str(baseline.relative_to(ROOT))) + "."])
    if failure.exists():
        lines.extend(["", "User-provided CI failure excerpt: " +
                      artifact_link(str(failure.relative_to(ROOT))) + "."])
    lines.extend(["", "## Limits", "",
        "The measured pass/fail counts characterize these runs only. They do not estimate "
        "a reliability probability, prove all crash windows, or prove that all races are absent. "
        "A hosted CI run of the new revision is still required before calling the CI issue resolved.", "",
        "INITIALIZED/SYNCED/READY establish the coordinator's progress and ordering. They "
        "do not expose every worker program counter. Source review of the blocked start pipe "
        "provides the separate explanation for why writes cannot start before the sync phase.", "",
        "Workers write the same 2000-byte contents repeatedly after synced initial creation. "
        "The f5 size assertion is a replay-path smoke check; it does not verify persistence "
        "of the newest unique contents or every replayed byte. Allocation-at-crash, file "
        "growth across a crash, real device cache behavior and physical power loss need "
        "separate tests. Journal/probe counts can vary with scheduling and in-flight I/O.", "",
        "## Separate full usertests evidence", "",
        f"Recorded full-usertests status for this evidence prefix: **{full['status']}**.",
    ])
    if full.get("log"):
        lines.extend(["", artifact_link(full["log"]) + "."])
    lines.extend(["", "This crash matrix does not rerun full usertests. Historical full-usertests "
        "logs are not relabeled as new-candidate results. If a separate new log exists, its "
        "contents are inspected independently and its source identity must be checked separately.", "",
        "## Commands and evidence", "", "```sh",
        "python3 evaluate/ci-crash-ready-barrier-evaluation.py --run --overwrite",
        "# Render saved measurements without starting QEMU:",
        "python3 evaluate/ci-crash-ready-barrier-evaluation.py --overwrite", "```", "",
        "Each case runs `CPUS=<profile> python3 test-xv6.py crash` sequentially with "
        "a 180-second timeout. Never run another VM or test that uses this repository's "
        "fs.img at the same time. --overwrite affects only this task prefix; historical "
        "ci-crash-recovery and week evidence are not changed.", "",
        f"Raw results: [{RESULTS.name}]({RESULTS.name}). "
        f"CSV: [{CSV.name}]({CSV.name}).", "",
    ])
    if patch.get("path"):
        lines.extend(["Recorded tracked-source patch: " + artifact_link(patch["path"]) + ".", ""])
    lines.extend(["| Case | Host log | Guest transcripts | Failed checks |", "|---|---|---|---|"])
    for case in cases:
        failed = ", ".join(key for key, passed in case["checks"].items() if not passed) or "None"
        lines.append(f"| {case['case_id']} | {artifact_link(case['host_log'])} | "
                     f"{artifact_link(case['guest_transcripts'])} | {failed} |")
    MARKDOWN.write_text("\n".join(lines) + "\n")
    render_svg(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help=f"Run {PLANNED_CASES} sequential crash-test cases")
    parser.add_argument("--overwrite", action="store_true", help="Replace this task's existing evidence")
    args = parser.parse_args()
    outputs = [CSV, MARKDOWN, SVG]
    if args.run:
        outputs.extend([RESULTS, PATCH])
        for profile, _, _, _, count in PROFILES:
            for index in range(1, count + 1):
                case_id = f"{profile}-{index:02d}"
                outputs.extend([OUT / f"{PREFIX}-{case_id}.log", OUT / PREFIX / case_id])
    existing = [str(path.relative_to(ROOT)) for path in outputs if path.exists()]
    if existing and not args.overwrite:
        parser.error("Evidence already exists; use --overwrite: " + ", ".join(existing))
    try:
        OUT.mkdir(exist_ok=True)
        if args.run:
            if not hasattr(os, "sched_getaffinity"):
                raise ValueError("This evaluator requires Linux host CPU affinity support")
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
