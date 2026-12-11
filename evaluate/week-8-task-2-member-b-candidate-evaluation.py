#!/usr/bin/env python3
"""Render Week 8 Member B evidence using Python's standard library.

Run from any directory with:
  python3 evaluate/week-8-task-2-member-b-candidate-evaluation.py

The default input is the sibling week-8-task-2-member-b-candidate-results.json.
Only this task's Markdown, SVG, and two CSV outputs are replaced. Measurements
must come from the recorded results JSON; this script does not run xv6 tests.
"""

import argparse
import csv
import html
import json
import math
from pathlib import Path
import textwrap


PREFIX = "week-8-task-2-member-b-candidate"
REQUIRED_COMMANDS = (
    "joinkillwait",
    "killrace 100",
    "killrace 250",
    "killrace 500",
    "lifecyclecheck",
    "clonecheck",
    "threadtest",
    "leaktest",
    "usertests -q",
)


def cell(value):
    """Escape a value used in a Markdown table cell."""
    return str(value).replace("|", "\\|").replace("\r", "").replace("\n", "<br>")


def code_block(value):
    value = str(value).rstrip()
    fence = "```"
    while fence in value:
        fence += "`"
    return f"{fence}text\n{value}\n{fence}"


def integer(value, label):
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{label} must be a nonnegative integer")
    return value


def validate(data):
    if not isinstance(data, dict):
        raise ValueError("results must be a JSON object")
    for key in ("task", "owner", "date", "head", "source_sha256", "patch_sha256"):
        if not isinstance(data.get(key), str) or not data[key]:
            raise ValueError(f"{key} must be a nonempty string")
    for key in ("kernel_sha256", "fs_initial_sha256"):
        if not isinstance(data.get(key), str):
            raise ValueError(f"{key} must be a string (empty if the build failed)")
    if not isinstance(data.get("source_unchanged"), bool):
        raise ValueError("source_unchanged must be a boolean")
    build = data.get("build")
    if not isinstance(build, dict) or build.get("status") not in ("PASS", "FAIL"):
        raise ValueError("build.status must be PASS or FAIL")
    for key in ("compiler_warnings", "linker_warnings"):
        integer(build.get(key), f"build.{key}")
    if not isinstance(build.get("log"), str):
        raise ValueError("build.log must be a string")
    if not isinstance(data.get("gates"), list):
        raise ValueError("gates must be a list")
    for i, gate in enumerate(data["gates"]):
        if not isinstance(gate, dict) or gate.get("status") not in ("PASS", "FAIL", "ERROR"):
            raise ValueError(f"gates[{i}].status must be PASS, FAIL, or ERROR")
        for key in ("command", "evidence", "output"):
            if not isinstance(gate.get(key), str):
                raise ValueError(f"gates[{i}].{key} must be a string")
    if not isinstance(data.get("killrace"), list):
        raise ValueError("killrace must be a list")
    for i, row in enumerate(data["killrace"]):
        if not isinstance(row, dict):
            raise ValueError(f"killrace[{i}] must be an object")
        for key in ("rounds", "kill_ok", "kill_rejected", "elapsed_ticks"):
            integer(row.get(key), f"killrace[{i}].{key}")
        if row.get("status") not in ("PASS", "FAIL", "ERROR"):
            raise ValueError(f"killrace[{i}].status must be PASS, FAIL, or ERROR")
    if not isinstance(data.get("logs"), dict):
        raise ValueError("logs must be an object")
    for key in ("qemu", "build", "patch"):
        if not isinstance(data["logs"].get(key), str):
            raise ValueError(f"logs.{key} must be a string")
    if data.get("error") is not None and not isinstance(data["error"], str):
        raise ValueError("error must be a string or null")


def assessment(data):
    commands = {" ".join(gate["command"].split()) for gate in data["gates"]}
    missing = [command for command in REQUIRED_COMMANDS if command not in commands]
    rounds = {row["rounds"] for row in data["killrace"]}
    reasons = []
    if data.get("error"):
        reasons.append(data["error"])
    if data["build"]["status"] != "PASS":
        reasons.append("The candidate build failed.")
    if not data["source_unchanged"]:
        reasons.append("Source changed during the recorded build/test session.")
    if missing:
        reasons.append("Missing required commands: " + ", ".join(missing) + ".")
    if any(gate["status"] != "PASS" for gate in data["gates"]):
        reasons.append("At least one recorded regression gate did not pass.")
    if not {100, 250, 500}.issubset(rounds):
        reasons.append("The killrace metrics do not cover all 100/250/500-round runs.")
    if any(row["status"] != "PASS" for row in data["killrace"]):
        reasons.append("At least one recorded killrace run did not pass.")
    return ("PASS" if not reasons else "NOT PASSED"), reasons


def artifact_link(value, output_dir):
    """Use local repository links, preserving the recorded path as the label."""
    if not value:
        return "Not recorded"
    path = Path(value)
    if path.is_absolute():
        try:
            target = path.relative_to(output_dir)
        except ValueError:
            target = path
    elif path.parts and path.parts[0] == output_dir.name:
        target = Path(*path.parts[1:])
    else:
        target = path
    return f"[{cell(value)}](<{target.as_posix()}>)"


def write_markdown(data, output_dir, result_path, status, reasons):
    build = data["build"]
    lines = [
        f"# {data['task']} — evaluation",
        "",
        f"Owner: **{data['owner']}**. Recorded date: **{data['date']}**. "
        "Environment: **QEMU xv6, CPUS=4**.",
        "",
        f"Recorded technical gates: **{status}**. "
        "Code Freeze: **PENDING final candidate integration, immutable commit/tag, "
        "and final report/demo acceptance**.",
        "",
        "A passing local run identifies this HEAD plus its recorded working-tree patch. "
        "It does not identify an already merged final release commit. If integration "
        "changes the tested source, rerun the gates against that candidate.",
        "",
        "## Candidate identity",
        "",
        "| Item | Recorded value |",
        "|---|---|",
        f"| HEAD | `{data['head']}` |",
        f"| Source SHA-256 | `{data['source_sha256']}` |",
        f"| Source unchanged during session | {'YES' if data['source_unchanged'] else 'NO'} |",
        f"| Working-tree patch SHA-256 | `{data['patch_sha256']}` |",
        f"| Kernel SHA-256 | `{data['kernel_sha256'] or 'not recorded'}` |",
        f"| Initial filesystem image SHA-256 | `{data['fs_initial_sha256'] or 'not recorded'}` |",
        "",
        "The filesystem hash describes the image before the test session; xv6 tests "
        "can modify the mounted image.",
        "",
        "## Build and warning disposition",
        "",
        "| Check | Result | Disposition |",
        "|---|---|---|",
        f"| Build | {build['status']} | See the raw build log. |",
        f"| Compiler warnings | {build['compiler_warnings']} | "
        + ("None recorded." if not build["compiler_warnings"] else
           "Recorded; inspect the build log before accepting the candidate.") + " |",
        f"| Linker warnings | {build['linker_warnings']} | "
        + ("None recorded." if not build["linker_warnings"] else
           "Recorded separately from compiler diagnostics; inspect the build log. "
           "Passing tests do not resolve these warnings.") + " |",
        "",
    ]
    warnings = build.get("warnings", [])
    if warnings:
        lines.extend(["Recorded warning diagnostics:", "", code_block("\n".join(warnings)), ""])
    lines.extend([
        "## Regression gate matrix",
        "",
        "| Command | Result | Evidence |",
        "|---|---|---|",
    ])
    for gate in data["gates"]:
        lines.append(f"| `{cell(gate['command'])}` | {gate['status']} | {cell(gate['evidence'])} |")
    if reasons:
        lines.extend(["", "Conditions preventing a technical PASS:", ""])
        lines.extend(f"- {reason}" for reason in reasons)
    lines.extend([
        "",
        "## killrace measurements",
        "",
        "One run per configured round count (**n=1**, CPUS=4).",
        "",
        "| Rounds | kill() returned 0 | kill() rejected | Elapsed ticks | Result |",
        "|---:|---:|---:|---:|---|",
    ])
    for row in data["killrace"]:
        lines.append(f"| {row['rounds']} | {row['kill_ok']} | {row['kill_rejected']} | "
                     f"{row['elapsed_ticks']} | {row['status']} |")
    lines.extend([
        "",
        f"![Week 8 Member B candidate measurements]({PREFIX}-evaluation.svg)",
        "",
        "Elapsed time is measured in **xv6 timer ticks**, not milliseconds. "
        "Successful and rejected kill calls count workload activity; rejection can "
        "be an expected result when a target has already exited or been reaped. "
        "The rejection count is not a test failure count.",
        "",
        "Each round count has only one observation, so this table cannot estimate "
        "variance, confidence intervals, or a reliable performance trend. The chart "
        "uses separate scales for each metric. Scheduling and timer granularity can "
        "change both call counts and elapsed ticks between runs.",
        "",
        "killrace has no counter for entry into the narrow PID lookup/reuse race "
        "window. A passing run confirms the assertions exercised during this session; "
        "it does not prove that the race window was hit or that all races are absent. "
        "The lock-order and reap review remains complementary evidence.",
        "",
        "## Recorded command output",
    ])
    for gate in data["gates"]:
        lines.extend(["", f"### `{gate['command']}` — {gate['status']}", "",
                      code_block(gate["output"])])
    lines.extend([
        "",
        "## Reproduction and raw evidence",
        "",
        "Capture a new clean build and CPUS=4 test session, then render its evidence:",
        "",
        "```sh",
        f"python3 evaluate/{PREFIX}-tests.py --overwrite",
        f"python3 evaluate/{PREFIX}-evaluation.py",
        "```",
        "",
        "The capture command replaces this task's existing raw results and logs. "
        "Run only the second command to redraw the current recorded results "
        "without rebuilding or executing kernel tests.",
        "",
        f"- Structured measurements: {artifact_link(str(result_path), output_dir)}",
        f"- QEMU transcript: {artifact_link(data['logs']['qemu'], output_dir)}",
        f"- Build transcript: {artifact_link(data['logs']['build'] or build['log'], output_dir)}",
        f"- Candidate source patch: {artifact_link(data['logs']['patch'], output_dir)}",
        f"- Gate table: [{PREFIX}-gates.csv]({PREFIX}-gates.csv)",
        f"- killrace table: [{PREFIX}-killrace.csv]({PREFIX}-killrace.csv)",
        "",
        "This renderer reads recorded measurements and never substitutes sample "
        "results. Re-rendering does not rerun the kernel tests.",
        "",
    ])
    (output_dir / f"{PREFIX}-evaluation.md").write_text("\n".join(lines), encoding="utf-8")


def nice_max(value):
    if not value:
        return 1
    unit = 10 ** math.floor(math.log10(value))
    return math.ceil(value / unit) * unit


def write_svg(data, output_dir, status):
    rows = data["killrace"]
    width = 1120
    body_top, row_height = 226, 72
    body_bottom = body_top + max(1, len(rows)) * row_height
    height = body_bottom + 168
    xml = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">',
        '<title id="title">Week 8 Task 2 Member B candidate evaluation on CPUS=4</title>',
        '<desc id="desc">Three separate horizontal bar charts show successful kill calls, rejected kill calls, and elapsed xv6 timer ticks for each configured killrace round count. Each measurement is one run, not a race-window hit counter.</desc>',
        '<rect width="100%" height="100%" fill="#f3f6fa"/>',
        '<style>text{font-family:Arial,DejaVu Sans,sans-serif;fill:#172b4d}.title{font-size:25px;font-weight:700}.sub{font-size:14px;fill:#4b5f79}.head{font-size:16px;font-weight:700}.axis{font-size:11px;fill:#62748b}.round{font-size:12px;font-weight:700}.value{font-size:14px;font-weight:700}.note{font-size:13px;fill:#4b5f79}.status{font-size:12px;font-weight:700}</style>',
        '<text x="32" y="45" class="title">Week 8 · Task 2 · Member B</text>',
        f'<text x="32" y="72" class="sub">{html.escape(data["owner"])} · {html.escape(data["date"])} · CPUS=4 · n=1 per round count</text>',
        f'<text x="32" y="101" class="sub">Candidate HEAD {html.escape(data["head"][:12])} + recorded source patch · technical gates: {status}</text>',
        '<text x="32" y="126" class="note">Code Freeze pending integration, final revision/tag, and report/demo acceptance.</text>',
    ]
    panels = (
        ("kill_ok", "kill() returned 0", "Accepted calls", "#16896b"),
        ("kill_rejected", "kill() rejected", "Rejected calls (not failures)", "#d78322"),
        ("elapsed_ticks", "Elapsed xv6 timer ticks", "Timer ticks (not ms)", "#6a58b6"),
    )
    for index, (field, title, label, color) in enumerate(panels):
        x, panel_width = 24 + index * 364, 348
        bar_x, bar_width = x + 92, 225
        maximum = nice_max(max((row[field] for row in rows), default=0))
        xml.extend([
            f'<rect x="{x}" y="150" width="{panel_width}" height="{body_bottom - 122}" rx="12" fill="#ffffff" stroke="#dce4ee"/>',
            f'<text x="{x + 17}" y="180" class="head">{html.escape(title)}</text>',
            f'<text x="{x + 17}" y="201" class="axis">{html.escape(label)}</text>',
        ])
        for fraction in (0, 0.5, 1):
            tick_x = bar_x + fraction * bar_width
            tick_label = f"{maximum * fraction:g}"
            xml.append(f'<line x1="{tick_x}" y1="{body_top - 5}" x2="{tick_x}" y2="{body_bottom - 14}" stroke="#e5ebf2"/>')
            xml.append(f'<text x="{tick_x}" y="{body_bottom + 5}" text-anchor="middle" class="axis">{tick_label}</text>')
        for row_index, row in enumerate(rows):
            y = body_top + row_index * row_height
            value, result = row[field], row["status"]
            rendered_width = value / maximum * bar_width
            xml.extend([
                f'<text x="{x + 15}" y="{y + 16}" class="round">{row["rounds"]} rounds</text>',
                f'<rect x="{bar_x}" y="{y}" width="{bar_width}" height="23" rx="4" fill="#eff3f8"/>',
                f'<rect x="{bar_x}" y="{y}" width="{rendered_width:.2f}" height="23" rx="4" fill="{color}"/>',
                f'<text x="{bar_x + bar_width}" y="{y + 43}" text-anchor="end" class="value">{value:,}</text>',
                f'<text x="{bar_x}" y="{y + 43}" class="status" style="fill:{"#16896b" if result == "PASS" else "#b42332"}">{html.escape(result)}</text>',
            ])
    notes = (
        "Each panel uses its own scale. One observation per setting cannot establish a performance trend or confidence interval.",
        "Kill call counts measure workload activity. No counter records hits in the narrow PID lookup/reuse race window.",
        "PASS records the test assertions observed in this session; it does not prove the absence of races. Raw evidence is linked in the Markdown report.",
    )
    y = body_bottom + 62
    for note in notes:
        for line in textwrap.wrap(note, 147):
            xml.append(f'<text x="32" y="{y}" class="note">{html.escape(line)}</text>')
            y += 20
    xml.append("</svg>")
    (output_dir / f"{PREFIX}-evaluation.svg").write_text("\n".join(xml) + "\n", encoding="utf-8")


def write_csvs(data, output_dir):
    with (output_dir / f"{PREFIX}-killrace.csv").open("w", newline="", encoding="utf-8") as out:
        fields = ("task", "owner", "date", "cpus", "runs_per_setting", "rounds",
                  "kill_ok", "kill_rejected", "elapsed_ticks", "status")
        writer = csv.DictWriter(out, fieldnames=fields)
        writer.writeheader()
        for row in data["killrace"]:
            writer.writerow(dict(task=data["task"], owner=data["owner"], date=data["date"],
                                 cpus=4, runs_per_setting=1, **row))
    with (output_dir / f"{PREFIX}-gates.csv").open("w", newline="", encoding="utf-8") as out:
        fields = ("task", "owner", "date", "cpus", "command", "status", "evidence")
        writer = csv.DictWriter(out, fieldnames=fields)
        writer.writeheader()
        for gate in data["gates"]:
            writer.writerow(dict(task=data["task"], owner=data["owner"], date=data["date"],
                                 cpus=4, command=gate["command"], status=gate["status"],
                                 evidence=gate["evidence"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    output_dir = Path(__file__).resolve().parent
    parser.add_argument("--results", type=Path, default=output_dir / f"{PREFIX}-results.json",
                        help="recorded results JSON inside evaluate/")
    args = parser.parse_args()
    result_path = args.results.resolve()
    try:
        result_path.relative_to(output_dir)
    except ValueError:
        parser.error(f"results JSON must be inside {output_dir}")
    try:
        data = json.loads(result_path.read_text(encoding="utf-8"))
        validate(data)
    except (OSError, ValueError, TypeError) as error:
        parser.error(f"cannot read valid recorded results: {error}")
    status, reasons = assessment(data)
    write_markdown(data, output_dir, result_path, status, reasons)
    write_svg(data, output_dir, status)
    write_csvs(data, output_dir)
    print(f"Recorded technical gates: {status}")
    for suffix in ("evaluation.md", "evaluation.svg", "killrace.csv", "gates.csv"):
        print(output_dir / f"{PREFIX}-{suffix}")


if __name__ == "__main__":
    main()
