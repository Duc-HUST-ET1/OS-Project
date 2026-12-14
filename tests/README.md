# Test plan index

This repository organizes the project tests according to the development stages described in the assignment.

## Areas

- `functional/` — tests for syscall behavior and argument validation
- `concurrency/` — tests covering shared address space and mutex behavior
- `lifecycle/` — thread creation, termination, join, kill, and wait semantics
- `memory/` — page-table and resource-lifetime checks
- `benchmark/` — parallel sum and stress benchmark planning

## Execution model

Tests are intentionally separated into two categories:

1. guest tests that run inside xv6 user space
2. host-side scripts that orchestrate build and qemu execution

Guest coverage is being added incrementally with the lifecycle implementation.

## Member B lifecycle and policy checks

`user/lifecyclecheck.c` exercises the R3/R4 process and thread policies. From
the project root, build and start the guest with four harts:

```sh
make qemu CPUS=4
```

At the xv6 `$` prompt, run the Member B policy check and the required kernel
regression suite. Wait for each command to return to the shell:

```text
lifecyclecheck
usertests -q
```

QEMU builds the kernel and `fs.img` as needed. To exit QEMU from its terminal,
press `Ctrl-A`, then `x`.

For Member B — Trần Anh Đức (MSSV 20233337), the evidence is the seven policy
checks reported by `lifecyclecheck`: `wait` skips threads, exact-TID join
preserves the 64-bit result, exec is rejected with a sibling, a worker can
fork/wait/exec its child, failed exec releases clone admission, clone/exec
exclusion survives 100 clone/join cycles, and process-wide kill is followed by
parent wait/reap. Its final line is
`lifecyclecheck: SUMMARY PASS (7 policy checks)`. The test uses the shared
thread-library interface to start/join worker contexts as test scaffolding;
its PASS assertions report the kernel lifecycle policies. `usertests -q` is
the separate kernel regression check.

Other project binaries include `clonecheck`, `threadtest`, and `leaktest` for
separate smoke or integration coverage. They are not needed for the Member B
evidence listed above. Record the final `usertests -q` result in the weekly
report as the kernel regression check.

## Concurrent user-library create/join regression before Code Freeze

`user/threadrace.c` is a Member B integration test for Member C's PR #28
stack-allocation and registration fix. The user library and its mutex remain
Member C's contribution. With `make qemu CPUS=4`, run:

```text
threadrace 100
threadrace 500
```

The host CI entry point runs the 100-round case and prints each check:

```sh
CPUS=4 ./test-xv6.py threadrace
```

Four creators each create/join one child per round. Live children keep local
canary buffers until their probe addresses have been compared; creator 0's
blocked join overlaps creator 1's next create. There are at most nine contexts
in the scenario's shared address space, below the 16-context limit. A separate
watchdog process bounds hangs without consuming a shared thread slot.

Six checks must pass: concurrent library calls, separated live stack probes
and intact canaries, exact TIDs/full-width return values, 32 reuse cycles without
additional heap growth, scenario process exit status 0, and physical-page
restoration after both child processes are reaped. `created` and `joined` must
both equal `4 * rounds + 36` (four creators, all their children, and 32 probes);
`stack_checks` must equal `4 * rounds`. `peak_api` and `mixed_observations` count
overlapping API invocation lifetimes, including blocked joins; they do not count
hits on individual allocator instructions or prove that every race is absent.

To capture a clean build, repeated stress on CPUS=4/1, the lifecycle regression
suite, and a correctness run of `parallel_sum`, then render the table/chart:

```sh
python3 evaluate/code-freeze-threadrace-evaluation.py --run --overwrite
# Redraw the saved evidence without running QEMU:
python3 evaluate/code-freeze-threadrace-evaluation.py --overwrite
```

This task's outputs use the `evaluate/code-freeze-threadrace` prefix. Run one
image-using test at a time. The earlier weekly and crash-test evidence remains
historical. A single `parallel_sum` regression run is not the repeated CPUS=1/4
performance benchmark required by the benchmark plan.

The new regression covers the library's internal stack malloc/free paths.
`user/umalloc.c` still has no global allocator lock: arbitrary direct malloc/free
calls concurrent with other heap users remain outside the verified scope.

## Requirement checklist

This project must eventually verify:

- each new syscall returns the expected success or failure result
- shared address-space semantics are correct
- `exit`, `kill`, `fork`, `exec`, `join`, and `wait` interactions are correct for thread groups
- mutex correctness under concurrency
- parallel sum with eight threads
- resource leak detection and lifecycle repetition over ~1000 iterations
- upstream `usertests` and `grind` regressions are still passing
