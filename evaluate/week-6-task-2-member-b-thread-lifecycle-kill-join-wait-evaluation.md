# Evaluation: Week 6 Task 2 Member B thread lifecycle kill join wait

| Task | Scenario | Rounds | kill() success | kill() rejected | Elapsed ticks | Result | Notes |
|---|---|---:|---:|---:|---:|---|---|
| Week 6 Task 2 — Member B | killrace 100 | 100 | 1253 | 1882 | 6 | PASS | 2 stress checks passed |
| Week 6 Task 2 — Member B | killrace 250 | 250 | 1504 | 4704 | 15 | PASS | 2 stress checks passed |
| Week 6 Task 2 — Member B | killrace 500 | 500 | 2195 | 9379 | 29 | PASS | 2 stress checks passed |

`Elapsed ticks` uses xv6 timer ticks, not wall-clock milliseconds. The kill call counts measure workload activity; they do not count how often execution entered the narrow PID-lookup race window.
