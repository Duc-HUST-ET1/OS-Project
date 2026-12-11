# Evaluation: Week 7 Task 2 Member B lock reap and killrace CPUS 4

| Task | Scenario | Rounds | kill() success | kill() rejected | Elapsed ticks | Result | Notes |
|---|---|---:|---:|---:|---:|---|---|
| Week 7 Task 2 Member B lock reap and killrace CPUS 4 | killrace 100 | 100 | 1228 | 1895 | 7 | PASS | 2 stress checks passed on CPUS=4 |
| Week 7 Task 2 Member B lock reap and killrace CPUS 4 | killrace 250 | 250 | 1757 | 4797 | 19 | PASS | 2 stress checks passed on CPUS=4 |
| Week 7 Task 2 Member B lock reap and killrace CPUS 4 | killrace 500 | 500 | 2020 | 9346 | 36 | PASS | 2 stress checks passed on CPUS=4 |

`Elapsed ticks` uses xv6 timer ticks, not wall-clock milliseconds. The kill call counts measure workload activity; they do not count how often execution entered the narrow PID-lookup race window.
