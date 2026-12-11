#!/usr/bin/env python3
"""Render a local lifecycle-test evaluation table and SVG chart.

CSV columns: task,scenario,rounds,kill_ok,kill_rejected,elapsed_ticks,status,note
The script uses only Python's standard library. Add future runs as CSV rows and
pass them with --csv; each row is included in both the Markdown table and chart.
"""

import argparse
import csv
import html
import re
import unicodedata
from pathlib import Path


DEFAULT_ROWS = [
    {
        "task": "Week 6 Task 2 — Member B",
        "scenario": "killrace 100",
        "rounds": "100",
        "kill_ok": "1253",
        "kill_rejected": "1882",
        "elapsed_ticks": "6",
        "status": "PASS",
        "note": "2 stress checks passed",
    },
    {
        "task": "Week 6 Task 2 — Member B",
        "scenario": "killrace 250",
        "rounds": "250",
        "kill_ok": "1504",
        "kill_rejected": "4704",
        "elapsed_ticks": "15",
        "status": "PASS",
        "note": "2 stress checks passed",
    },
    {
        "task": "Week 6 Task 2 — Member B",
        "scenario": "killrace 500",
        "rounds": "500",
        "kill_ok": "2195",
        "kill_rejected": "9379",
        "elapsed_ticks": "29",
        "status": "PASS",
        "note": "2 stress checks passed",
    },
]
DEFAULT_TASK = "Week 6 Task 2 Member B thread lifecycle kill join wait"

FIELDS = [
    "task",
    "scenario",
    "rounds",
    "kill_ok",
    "kill_rejected",
    "elapsed_ticks",
    "status",
    "note",
]
METRICS = [
    ("rounds", "Rounds"),
    ("kill_ok", "kill() returned 0"),
    ("kill_rejected", "kill() rejected"),
    ("elapsed_ticks", "Elapsed ticks"),
]


def load_rows(csv_path):
    if csv_path is None:
        return DEFAULT_ROWS
    with csv_path.open(newline="", encoding="utf-8") as source:
        reader = csv.DictReader(source)
        missing = [field for field in FIELDS if field not in (reader.fieldnames or [])]
        if missing:
            raise SystemExit("CSV is missing columns: " + ", ".join(missing))
        rows = list(reader)
    if not rows:
        raise SystemExit("CSV has no data rows")
    return rows


def metric_value(row, field):
    try:
        return max(0, int(row[field]))
    except (KeyError, TypeError, ValueError):
        raise SystemExit(f"Invalid integer in {field!r}: {row.get(field)!r}")


def write_markdown(rows, output_path, task_name):
    lines = [
        f"# Evaluation: {task_name}",
        "",
        "| Task | Scenario | Rounds | kill() success | kill() rejected | Elapsed ticks | Result | Notes |",
        "|---|---|---:|---:|---:|---:|---|---|",
    ]
    for row in rows:
        cells = [row.get(field, "") or "" for field in FIELDS]
        cells = [cell.replace("|", "\\|").replace("\n", " ") for cell in cells]
        lines.append(
            f"| {cells[0]} | {cells[1]} | {cells[2]} | {cells[3]} | "
            f"{cells[4]} | {cells[5]} | {cells[6]} | {cells[7]} |"
        )
    lines.extend(
        [
            "",
            "`Elapsed ticks` uses xv6 timer ticks, not wall-clock milliseconds. "
            "The kill call counts measure workload activity; they do not count "
            "how often execution entered the narrow PID-lookup race window.",
            "",
        ]
    )
    output_path.write_text("\n".join(lines), encoding="utf-8")


def write_svg(rows, output_path, task_name):
    width, row_height, top, left = 1120, 34, 110, 220
    panel_width, gap, panel_count = 270, 20, len(METRICS)
    height = top + len(rows) * row_height + 80
    width = left + panel_count * panel_width + (panel_count - 1) * gap + 35
    colors = ["#3478c5", "#2a9d75", "#df8b2d", "#8656a8"]
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        '<style>text{font-family:Arial,sans-serif;fill:#202124}.title{font-size:22px;font-weight:bold}.head{font-size:15px;font-weight:bold}.label{font-size:13px}.value{font-size:12px}</style>',
        f'<text x="24" y="36" class="title">{html.escape(task_name)}</text>',
    ]

    for metric_index, (field, label) in enumerate(METRICS):
        x = left + metric_index * (panel_width + gap)
        values = [metric_value(row, field) for row in rows]
        maximum = max(values) or 1
        parts.append(f'<text x="{x}" y="78" class="head">{html.escape(label)}</text>')
        parts.append(f'<line x1="{x}" y1="{top - 14}" x2="{x}" y2="{top + len(rows) * row_height - 7}" stroke="#c9cdd2"/>')
        for row_index, (row, value) in enumerate(zip(rows, values)):
            y = top + row_index * row_height
            bar_width = max(2, int((panel_width - 68) * value / maximum))
            parts.append(f'<rect x="{x + 8}" y="{y}" width="{bar_width}" height="20" rx="3" fill="{colors[metric_index]}"/>')
            parts.append(f'<text x="{x + 14 + bar_width}" y="{y + 15}" class="value">{value}</text>')

    for row_index, row in enumerate(rows):
        y = top + row_index * row_height + 15
        label = f"{row.get('scenario', '')} [{row.get('status', '')}]"
        parts.append(f'<text x="18" y="{y}" class="label">{html.escape(label)}</text>')

    parts.append(f'<text x="24" y="{height - 20}" class="label">Each metric has its own scale. Timer ticks are coarse; measurements vary by scheduling.</text>')
    parts.append("</svg>")
    output_path.write_text("\n".join(parts), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--csv", type=Path, help="task-specific CSV stored inside evaluate/"
    )
    parser.add_argument(
        "--task",
        default=DEFAULT_TASK,
        help="task name printed in the results and used in output filenames",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="replace existing outputs for this same task",
    )
    args = parser.parse_args()

    output_dir = Path(__file__).resolve().parent
    if args.csv is None:
        if args.task != DEFAULT_TASK:
            parser.error("a new task needs its own CSV in evaluate/; refusing to reuse Week 6 data")
        rows = DEFAULT_ROWS
    else:
        csv_path = args.csv.resolve()
        try:
            csv_path.relative_to(output_dir)
        except ValueError:
            parser.error(f"CSV must be inside {output_dir}")
        rows = load_rows(csv_path)
        for row in rows:
            row["task"] = args.task

    for row in rows:
        if not row.get("task"):
            row["task"] = args.task
    task_slug = unicodedata.normalize("NFKD", args.task).encode("ascii", "ignore").decode()
    task_slug = re.sub(r"[^a-zA-Z0-9]+", "-", task_slug).strip("-").lower()
    output_prefix = output_dir / f"{task_slug}-evaluation"
    markdown_path = output_prefix.with_suffix(".md")
    svg_path = output_prefix.with_suffix(".svg")
    existing = [path for path in (markdown_path, svg_path) if path.exists()]
    if existing and not args.overwrite:
        parser.error(
            "output already exists; choose a different --task or pass --overwrite "
            "to replace this task's files: " + ", ".join(str(path) for path in existing)
        )
    write_markdown(rows, markdown_path, args.task)
    write_svg(rows, svg_path, args.task)
    print(f"Wrote evaluation table: {markdown_path}")
    print(f"Wrote chart: {svg_path}")


if __name__ == "__main__":
    main()
