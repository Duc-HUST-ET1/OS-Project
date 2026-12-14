#!/usr/bin/env python3
"""Capture or render isolated code-freeze threadrace evidence.

Run:    python3 evaluate/code-freeze-threadrace-evaluation.py --run --overwrite
Render: python3 evaluate/code-freeze-threadrace-evaluation.py --overwrite

Requires pexpect for --run. A run cleans/builds once, uses fs.img sequentially
with CPUS=4 then CPUS=1, and refuses a live QEMU. Never run beside another xv6
runner. Only artifacts with this new task's prefix are replaced.
"""

import argparse
import csv
from datetime import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import signal
import subprocess
import sys
import time
from zoneinfo import ZoneInfo


ROOT = Path(__file__).resolve().parents[1]
PREFIX = "code-freeze-threadrace"
OWNER = "Trần Anh Đức — 20233337 (Member B; test and evidence)"
CREDIT = "Đỗ Phương Điệp — 20233315 (Member C; user thread/mutex library and table_lock fix)"
PROMPT = r"(?m)^\$ "
FAILURE = r"\bFAIL(?:ED|URE)?\b|(?i:panic:)"
FIELDS = ("creators", "rounds", "created", "joined", "peak_api", "mixed_observations",
          "stack_checks", "pages_before", "pages_after")
PASSES = ("concurrent creators and joins", "live stack probes separated and canaries intact",
          "exact TIDs and 64-bit return values", "allocator reusable after stress",
          "scenario process exited status=0", "physical pages restored after process exit")
SUFFIXES = ("-results.json", "-results.csv", "-evaluation.md", "-evaluation.svg",
            "-build.log", "-cpus4.log", "-cpus1.log", "-source.patch", "-source-manifest.json")


def artifact(suffix):
    return ROOT / "evaluate" / (PREFIX + suffix)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def capture(command, timeout=30):
    return subprocess.check_output(command, cwd=ROOT, stderr=subprocess.STDOUT,
                                   timeout=timeout).decode("utf-8", "replace").strip()


def source_identity():
    names = capture(["git", "ls-files", "-z", "--", "kernel", "user", "mkfs",
                     "Makefile", "README", "README.md", "test-xv6.py",
                     ".github/workflows/test.yml"]).split("\0")
    names += ["user/threadrace.c", str(Path(__file__).resolve().relative_to(ROOT))]
    files = {name: sha(ROOT / name) for name in sorted(set(filter(None, names)))}
    digest = hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()
    return {"head": capture(["git", "rev-parse", "HEAD"]), "sha256": digest, "files": files}


def plan():
    cases = [(f"cpus4-100-{i:02d}", "cpus4-100", 4, "threadrace 100", 180, []) for i in range(1, 6)]
    cases += [("cpus4-500-01", "cpus4-500", 4, "threadrace 500", 360, [])]
    gates = [
        ("clonecheck", 60, [r"clonecheck: PASS \(worker ran and exact TID \d+ joined, retval=0x123456789ABCDEF0\)"]),
        ("joinkillwait", 180, [r"PASS 10 concurrent join/kill/wait rounds", r"SUMMARY PASS \(concurrent join/kill/wait\)"]),
        *[(f"killrace {n}", 240, [rf"PASS {n} concurrent kill/reap", r"PASS clone/join in every reused child address space", r"SUMMARY PASS \(2 stress checks\)"]) for n in (100, 250, 500)],
        ("lifecyclecheck", 180, [r"SUMMARY PASS \(7 policy checks\)"]),
        ("threadtest", 180, [r"\[PASS\] Test 1", r"\[PASS\] Test 2", r"\[PASS\] Test 3"]),
        ("leaktest", 300, [r"Free pages: before = \d+, after = \d+, diff = 0", r"TAT CA 7 BAI TEST RO RI BO NHO DEU PASS"]),
        ("usertests -q", 900, [r"ALL TESTS PASSED"]),
        ("parallel_sum", 600, [rf"Workers: {n} \| Time: \d+ ticks \| Sum: \d+ \| Status: PASS" for n in (1, 2, 4, 8)] + [r"Hoan tat benchmark!"]),
    ]
    cases += [(f"cpus4-gate-{i:02d}", "cpus4-gates", 4, cmd, timeout, patterns)
              for i, (cmd, timeout, patterns) in enumerate(gates, 1)]
    cases += [(f"cpus1-100-{i:02d}", "cpus1-100", 1, "threadrace 100", 360, []) for i in (1, 2)]
    return [dict(zip(("id", "profile", "cpus", "command", "timeout", "patterns"), item)) for item in cases]


def parse_case(case, spec):
    output = case.get("output", "").replace("\r", "")
    checks = {"shell_returned": case.get("shell_returned") is True,
              "no_failure_or_panic": re.search(FAILURE, output) is None,
              "required_markers": all(re.search(p, output) for p in spec["patterns"])}
    metrics = {}
    if spec["command"].startswith("threadrace "):
        rounds = int(spec["command"].split()[1])
        checks["six_checks"] = all(len(re.findall(r"^threadrace: PASS " + re.escape(p) + "$", output, re.M)) == 1 for p in PASSES)
        checks["begin_and_summary"] = (len(re.findall(rf"^threadrace: BEGIN creators=4 rounds={rounds}$", output, re.M)) == 1
                                       and len(re.findall(r"^threadrace: SUMMARY PASS \(6 checks\)$", output, re.M)) == 1)
        rows = re.findall(r"^threadrace: METRICS (.+)$", output, re.M)
        pairs = re.findall(r"([a-z_]+)=(\d+)", rows[0]) if len(rows) == 1 else []
        if len(pairs) == len(FIELDS) and set(k for k, _ in pairs) == set(FIELDS):
            metrics = {key: int(value) for key, value in pairs}
        checks["metric_schema"] = bool(metrics) and rows[0] == " ".join(f"{k}={metrics[k]}" for k in FIELDS)
        checks["metric_invariants"] = bool(metrics) and (metrics["creators"] == 4 and metrics["rounds"] == rounds
            and metrics["created"] == metrics["joined"] == 4 * rounds + 36
            and metrics["stack_checks"] == 4 * rounds and 2 <= metrics["peak_api"] <= 4
            and metrics["mixed_observations"] >= 1 and metrics["pages_before"] == metrics["pages_after"] > 0)
    elif spec["command"].startswith("killrace "):
        rows = re.findall(r"METRICS rounds=(\d+) kill_ok=(\d+) kill_rejected=(\d+) elapsed_ticks=(\d+)", output)
        metrics = dict(zip(("rounds", "kill_ok", "kill_rejected", "elapsed_ticks"), map(int, rows[0]))) if len(rows) == 1 else {}
        checks["killrace_metrics"] = bool(metrics) and metrics["rounds"] == int(spec["command"].split()[1])
    return {"checks": checks, "metrics": metrics, "status": "PASS" if all(checks.values()) else "FAIL"}


def active_qemu():
    for entry in Path("/proc").iterdir():
        try:
            first = (entry / "cmdline").read_bytes().split(b"\0")[0]
            if Path(os.fsdecode(first)).name.startswith("qemu-system-"):
                return entry.name
        except (OSError, ValueError):
            pass
    return None


def clean_build(data):
    with artifact("-build.log").open("w") as log:
        for command in (["make", "clean"], ["make", "kernel/kernel", "fs.img", "CPUS=4"]):
            log.write("$ " + " ".join(command) + "\n")
            log.flush()
            process = subprocess.Popen(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
            try:
                if process.wait(timeout=300):
                    raise RuntimeError("Clean build failed; inspect build log")
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
                raise
    warnings = [line for line in artifact("-build.log").read_text().splitlines() if "warning:" in line.lower()]
    linker = sum(bool(re.search(r"(?:^|[-/])ld:", line)) for line in warnings)
    data["build"] = {"status": "PASS", "compiler_warnings": len(warnings) - linker,
                     "linker_warnings": linker, "warnings": warnings}
    data.update(kernel_sha256=sha(ROOT / "kernel/kernel"), fs_initial_sha256=sha(ROOT / "fs.img"))


def session(data, cpus):
    import pexpect
    log_path = artifact(f"-cpus{cpus}.log")
    with log_path.open("w") as log:
        log.write(f"HEAD: {data['before']['head']}\nSOURCE: {data['before']['sha256']}\n$ make qemu CPUS={cpus}\n")
        log.flush()
        child = pexpect.spawn("make", ["qemu", f"CPUS={cpus}"], cwd=str(ROOT), encoding="utf-8", codec_errors="replace", echo=False)
        child.logfile_read = log
        try:
            child.expect(PROMPT, timeout=60)
            for spec in (p for p in plan() if p["cpus"] == cpus):
                print(f"{spec['id']}: {spec['command']}", flush=True)
                case = {k: v for k, v in spec.items() if k != "patterns"}
                case.update(output="", shell_returned=False, elapsed_seconds=0)
                data["cases"].append(case)
                started = time.monotonic()
                child.sendline(spec["command"])
                try:
                    if child.expect([PROMPT, r"(?mi)^panic:[^\r\n]*"], timeout=spec["timeout"]):
                        raise RuntimeError("Guest kernel panic")
                    case["shell_returned"] = True
                finally:
                    tail = child.after if not case["shell_returned"] and isinstance(child.after, str) else ""
                    case["output"] = ((child.before or "") + tail).replace("\r", "")
                    case["elapsed_seconds"] = round(time.monotonic() - started, 3)
                    case.update(parse_case(case, spec))
                print(f"{spec['id']}: {case['status']}", flush=True)
                if case["status"] != "PASS":
                    raise RuntimeError(f"{spec['id']}: failed checks {case['checks']}")
        finally:
            if child.isalive():
                child.sendcontrol("a")
                child.send("x")
                try:
                    child.expect(pexpect.EOF, timeout=10)
                except pexpect.TIMEOUT:
                    child.terminate(force=True)
            child.close(force=True)
    data.setdefault("sessions", {})[str(cpus)] = {"fs_after_sha256": sha(ROOT / "fs.img"),
        "cpus_verified": bool(re.search(rf"\s-smp\s+{cpus}(?:\s|$)", log_path.read_text()))}
    if active_qemu():
        raise RuntimeError("QEMU remains alive; refusing to start another session")


def run():
    data = {"task": "Code Freeze — concurrent user-library threadrace", "owner": OWNER, "library_credit": CREDIT,
            "date": datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).isoformat(timespec="seconds"),
            "before": source_identity(), "after": None, "source_unchanged": False, "cases": [], "sessions": {},
            "build": {"status": "FAIL"}, "kernel_sha256": "", "fs_initial_sha256": "", "error": None}
    try:
        qemu = shutil.which("qemu-system-riscv64")
        if not qemu:
            raise RuntimeError("qemu-system-riscv64 is unavailable")
        compilers = [os.environ.get("TOOLPREFIX", "") + "gcc"] if os.environ.get("TOOLPREFIX") else [p + "gcc" for p in ("riscv64-unknown-elf-", "riscv64-elf-", "riscv64-none-elf-", "riscv64-linux-gnu-", "riscv64-unknown-linux-gnu-")]
        compiler = next((shutil.which(name) for name in compilers if shutil.which(name)), None)
        if not compiler:
            raise RuntimeError("RISC-V compiler is unavailable")
        data["runtime"] = {"python": sys.version, "platform": platform.platform(), "qemu_path": qemu,
            "qemu": capture([qemu, "--version"]), "compiler_path": compiler, "compiler": capture([compiler, "--version"]),
            "make": capture(["make", "--version"]), "host_cpu_affinity": sorted(os.sched_getaffinity(0))}
        patch = subprocess.check_output(["git", "diff", "--no-ext-diff", "--binary", "HEAD", "--", *data["before"]["files"]], cwd=ROOT)
        for name in data["before"]["files"]:
            if subprocess.run(["git", "ls-files", "--error-unmatch", "--", name], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode:
                diff = subprocess.run(["git", "diff", "--no-ext-diff", "--binary", "--no-index", "--", "/dev/null", name], cwd=ROOT, stdout=subprocess.PIPE, check=False)
                if diff.returncode != 1:
                    raise RuntimeError("Cannot capture new source: " + name)
                patch += diff.stdout
        artifact("-source.patch").write_bytes(patch)
        clean_build(data)
        session(data, 4)
        session(data, 1)
    except Exception as exc:
        data["error"] = f"{type(exc).__name__}: {exc}"
        print(data["error"], file=sys.stderr, flush=True)
    finally:
        data["after"] = source_identity()
        data["source_unchanged"] = data["before"] == data["after"]
        artifact("-source-manifest.json").write_text(json.dumps({"before": data["before"], "after": data["after"]}, ensure_ascii=False, indent=2) + "\n")
        data["artifacts"] = {artifact(s).name: sha(artifact(s)) for s in ("-build.log", "-cpus4.log", "-cpus1.log", "-source.patch", "-source-manifest.json") if artifact(s).is_file()}
        artifact("-results.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    return data


def assess(data):
    reasons = [data["error"]] if data.get("error") else []
    specs = plan()
    cases = data.get("cases", [])
    if data.get("build", {}).get("status") != "PASS":
        reasons.append("Clean build did not pass.")
    if data.get("build", {}).get("warnings"):
        reasons.append("Build warnings require a recorded disposition before freeze.")
    if not data.get("source_unchanged") or data.get("before") != data.get("after"):
        reasons.append("Source identity changed or was not verified.")
    if not all(data.get("runtime", {}).get(k) for k in ("python", "platform", "qemu_path", "qemu", "compiler_path", "compiler", "make")):
        reasons.append("Runtime/toolchain identity is incomplete.")
    if [c.get("id") for c in cases] != [p["id"] for p in specs]:
        reasons.append("Required cases are missing, duplicated, or out of order.")
    for case, spec in zip(cases, specs):
        parsed = parse_case(case, spec)
        if any(case.get(k) != spec[k] for k in ("id", "command", "cpus", "profile")) or any(case.get(k) != parsed[k] for k in parsed) or parsed["status"] != "PASS":
            reasons.append(f"Invalid or failed case: {case.get('id')}.")
    if not all(data.get("sessions", {}).get(str(cpus), {}).get("cpus_verified") for cpus in (4, 1)):
        reasons.append("Both QEMU CPU profiles were not verified.")
    required = {artifact(s).name for s in ("-build.log", "-cpus4.log", "-cpus1.log", "-source.patch", "-source-manifest.json")}
    if not required.issubset(data.get("artifacts", {})):
        reasons.append("Required raw artifacts are missing.")
    for name, digest in data.get("artifacts", {}).items():
        path = ROOT / "evaluate" / name
        if Path(name).name != name or not path.is_file() or sha(path) != digest:
            reasons.append("Raw artifact missing or changed: " + name)
        elif name.endswith(("-cpus4.log", "-cpus1.log")) and re.search(FAILURE, path.read_text()):
            reasons.append("Failure or panic marker in raw session: " + name)
    return "PASS" if not reasons else "NOT PASSED", reasons


def render(data):
    status, reasons = assess(data)
    cases = data.get("cases", [])
    race = [c for c in cases if c.get("command", "").startswith("threadrace ")]
    columns = ["id", "profile", "cpus", "command", "status", "elapsed_seconds", *FIELDS]
    with artifact("-results.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows({**c, **c.get("metrics", {})} for c in cases)
    profiles = [(name, count) for name, count in (("cpus4-100", 5), ("cpus4-500", 1), ("cpus1-100", 2))]
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="830" viewBox="0 0 1000 830">', '<rect width="1000" height="830" fill="#fff"/>', '<g font-family="sans-serif" fill="#182333">', '<text x="32" y="35" font-size="22">Code Freeze threadrace: recorded counts</text>']
    for panel, metric in enumerate(("PASS cases", "created", "joined", "stack_checks", "mixed_observations")):
        y = 68 + panel * 146
        values = [sum((c.get("status") == "PASS") if metric == "PASS cases" else c.get("metrics", {}).get(metric, 0) for c in race if c.get("profile") == name) for name, _ in profiles]
        scale = max(values + ([5] if metric == "PASS cases" else [1]))
        svg.append(f'<text x="32" y="{y}" font-size="17">{metric} — counts, scale 0–{scale}</text>')
        for i, ((name, planned), value) in enumerate(zip(profiles, values)):
            row_y = y + 14 + i * 33
            label = f"{value}/{planned}" if metric == "PASS cases" else str(value)
            svg += [f'<text x="32" y="{row_y + 17}" font-size="14">{name}</text>', f'<rect x="172" y="{row_y}" width="{650 * value / scale:.1f}" height="23" fill="{["#2563a6", "#438960", "#8a5ca4"][i]}"/>', f'<text x="{182 + 650 * value / scale:.1f}" y="{row_y + 17}" font-size="14">{label}</text>']
    svg += ['<text x="32" y="813" font-size="13">Metric bars sum the runs in each profile. Counts do not estimate race probability or prove absence of races.</text>', '</g></svg>']
    artifact("-evaluation.svg").write_text("\n".join(svg) + "\n")
    esc = lambda value: str(value).replace("|", "\\|").replace("\n", "<br>")
    lines = ["# Code Freeze — concurrent user-library stress evaluation", "", f"Owner: **{OWNER}**. Library credit: **{CREDIT}**.", "", f"Recorded: {data.get('date', 'unknown')}. Technical gates: **{status}**.", "", "This evidence identifies the recorded HEAD plus source patch and per-file manifest. Release approval and an immutable release tag remain separate project decisions.", "", "## Candidate and runtime", "", "| Item | Recorded value |", "|---|---|"]
    values = {"HEAD": data.get("before", {}).get("head"), "Source SHA-256": data.get("before", {}).get("sha256"), "Source unchanged": data.get("source_unchanged"), "Kernel SHA-256": data.get("kernel_sha256"), "Initial fs.img SHA-256": data.get("fs_initial_sha256")}
    values.update(data.get("runtime", {}))
    lines += [f"| {esc(k)} | {esc(v)} |" for k, v in values.items()]
    lines += ["", "One clean build precedes a single CPUS=4 session with five 100-round runs, one 500-round run, then all regression gates. A separate CPUS=1 session runs two supplemental 100-round cases using the same filesystem image. There are no discarded warm-up runs. The initial filesystem hash precedes tests; later image hashes are recorded per session in JSON.", "", f"Build: **{data.get('build', {}).get('status')}**. Compiler warnings: {data.get('build', {}).get('compiler_warnings', 'unknown')}; linker warnings: {data.get('build', {}).get('linker_warnings', 'unknown')}. Inspect the raw build log for warning disposition.", "", "## Gate matrix", "", "| Case | Command | CPUs | Result | Seconds |", "|---|---|---:|---|---:|"]
    lines += [f"| {esc(c.get('id'))} | `{esc(c.get('command'))}` | {c.get('cpus')} | {c.get('status')} | {c.get('elapsed_seconds')} |" for c in cases]
    lines += ["", "The threadrace scenario has an explicit child-process exit-status-zero check, six required assertions, and numeric invariants. Existing regression programs are checked by their assertions, shell return, metrics where available, and absence of FAIL/panic tokens; their process exit statuses are not independently inspected. Any missing case, missing marker, changed artifact, timeout, or source change prevents a technical PASS.", "", "## Actual threadrace measurements", "", "| Case | " + " | ".join(FIELDS) + " |", "|---|" + "---:|" * len(FIELDS)]
    lines += ["| " + c["id"] + " | " + " | ".join(str(c.get("metrics", {}).get(k, "missing")) for k in FIELDS) + " |" for c in race]
    lines += ["", f"![Recorded threadrace counts]({PREFIX}-evaluation.svg)", "", "The chart uses observed counts and separate scales. peak_api records overlapping API activity, mixed_observations records the guest's creation/join overlap observation, and stack_checks counts guest stack checks. These finite runs do not estimate race probability, guarantee an internal race window was hit, or prove all races absent. CPUS=1 is supplemental scheduling coverage. Host elapsed seconds are test duration, not a performance comparison.", ""]
    lines += ["The created/joined counts include four creator actors, four nested workers per round, and 32 post-stress reuse probes. Stack checks count only nested workers. Probe addresses come from the same worker function and must be at least 4096 bytes apart while all four buffers are live; canary checks complement that observation, not an exhaustive memory-overlap proof.", "", "This regression covers the library's internal stack allocator calls under table_lock. Arbitrary direct malloc/free calls still use xv6's unsynchronized allocator and are outside this verified scope. The single parallel_sum correctness run is not the repeated CPUS=1/4 performance benchmark required by the project plan. A technical PASS here is not a freeze/tag declaration; the tested working-tree changes still require integration and hosted CI on the resulting commit.", ""]
    if reasons:
        lines += ["Conditions preventing PASS:", "", *["- " + esc(r) for r in reasons], ""]
    lines += ["## Reproduction and raw evidence", "", "```sh", f"python3 evaluate/{PREFIX}-evaluation.py --run --overwrite", f"python3 evaluate/{PREFIX}-evaluation.py --overwrite", "```", "", "Do not run concurrently with another QEMU/test process using fs.img. Render-only mode reads saved evidence and verifies raw artifact hashes; it does not rebuild or modify xv6.", ""]
    lines += [f"- [{artifact(s).name}]({artifact(s).name})" for s in SUFFIXES if s not in ("-evaluation.md", "-evaluation.svg")]
    lines += ["", "## Recorded command output", ""]
    for case in cases:
        lines += [f"### {case['id']} — `{case['command']}`", "", "```text", case.get("output", "").rstrip().replace("```", "` ` `"), "```", ""]
    artifact("-evaluation.md").write_text("\n".join(lines) + "\n")
    print(f"{status}: {artifact('-evaluation.md').relative_to(ROOT)}", flush=True)
    return 0 if status == "PASS" else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="capture a clean build and both sequential QEMU sessions")
    parser.add_argument("--overwrite", action="store_true", help="replace this task's existing capture/render artifacts")
    args = parser.parse_args()
    suffixes = SUFFIXES if args.run else ("-results.csv", "-evaluation.md", "-evaluation.svg")
    if any(artifact(s).is_symlink() for s in SUFFIXES):
        parser.error("refusing symlink artifacts")
    if not args.overwrite and any(artifact(s).exists() for s in suffixes):
        parser.error("task artifacts already exist; use --overwrite")
    if args.run:
        lockname = hashlib.sha256(str(ROOT).encode()).hexdigest()[:16]
        with open(f"/tmp/xv6-threadrace-{lockname}.lock", "w") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                parser.error("another threadrace evaluator is running")
            if active_qemu():
                parser.error("a QEMU process is active; stop it before cleaning fs.img")
            for suffix in SUFFIXES:
                artifact(suffix).unlink(missing_ok=True)
            return render(run())
    if not artifact("-results.json").is_file():
        parser.error("no saved evidence; capture it with --run first")
    return render(json.loads(artifact("-results.json").read_text()))


if __name__ == "__main__":
    raise SystemExit(main())
