# Week 6 progress report

## Member B — Trần Anh Đức (20233337)

### Work completed

- Reviewed the process-group shutdown and reap paths after the `kkill` changes. `kkill` first finds the candidate process, then takes `group_lock` and revalidates the PID, TGID, and address-space descriptor before setting `exiting`. It drops the group gate before marking each process context killed, so it does not carry an address-space pointer across group teardown.
- Closed an `exec`/`kill` race: `kexec` now revalidates its reservation and `exiting` state under `group_lock` at image commit. If group shutdown won the race, the uncommitted address-space descriptor and page table are cleaned up and the old image is not replaced.
- Extended `kthread_join` so a joiner sleeps on the target thread's proc slot, and `kthread_exit` wakes that slot. This fixes the case where a thread other than the creator joins a target: previously the target exit woke its creator, while the actual joiner could remain asleep.
- Added `joinkillwait`, which runs a non-creator join concurrently with a process-wide kill and the parent thread's wait/reap. It checks the exact joined TID, a 64-bit return value, child exit status `-1`, and successful reaping of both helper threads.
- Extended `killrace` to accept a round count from 1 to 2,000 (default 500) and print completed rounds, successful/rejected `kill` calls, and elapsed xv6 timer ticks.

### Lock and reap review notes

The paths inspected use these nested lock sequences:

| Path | Lock sequence / behavior checked |
|---|---|
| `kthread_create` | `group_lock` → address-space lock for clone validation/retain; later `wait_lock` → new proc lock to publish the fully initialized thread. The address-space lock is released before entering the wait/reap sequence. |
| `kexec` reservation/commit | `group_lock` → address-space lock for sibling check; release while loading; reacquire `group_lock` to validate and commit. |
| `kkill` | Candidate proc lock is released before `group_lock`; then `group_lock` → proc lock → address-space lock to revalidate and mark shutdown. The descriptor is not used after releasing `group_lock`. |
| `kwait` / `kthread_join` | `wait_lock` → target proc lock; a zombie is freed while protected from concurrent wait/reap. Join copies the full-width result before freeing the target slot. |

No reverse nested acquisition was found in the paths above. A Member A cross-review of this lock-order summary and the reap path is still requested; it has not been recorded as approved in this report.

### Test evidence (QEMU, `CPUS=4`)

| Command / workload | Result | Measured output |
|---|---|---|
| `joinkillwait` | PASS | Concurrent exact-TID join, process-group kill, and wait/reap; verifies 64-bit retval and child status. |
| `killrace 100` | PASS, both stress checks | 100 rounds; 1,253 successful and 1,882 rejected `kill` calls; 6 timer ticks. |
| `killrace 250` | PASS, both stress checks | 250 rounds; 1,504 successful and 4,704 rejected `kill` calls; 15 timer ticks. |
| `killrace 500` | PASS, both stress checks | 500 rounds; 2,195 successful and 9,379 rejected `kill` calls; 29 timer ticks. |
| `lifecyclecheck` | PASS, 7/7 policy checks | Includes exact-TID/64-bit join, exec policy, clone/exec exclusion, and kill/wait behavior. |
| `usertests -q` | PASS | Printed `ALL TESTS PASSED`. |

### Interpreting `killrace` and its limits

The test increases address-space reuse pressure while a second thread repeatedly calls `kill` using a recently reaped PID. All three tested loads passed. The rejected-call count is expected when the PID is already stale; successful calls can race with victim exit. Elapsed time is reported in coarse xv6 timer ticks, not wall-clock milliseconds.

These results show that the tested workloads completed without an observed bad kill or clone/join failure. They do **not** report how many calls hit the narrow lookup-to-`group_lock` window, prove that every schedule interleaving was exercised, or establish a statistical failure probability. The counts also vary with scheduling and QEMU timing. `killrace` is stress evidence, not a deterministic race detector; the new `joinkillwait` scenario covers one deterministic join/kill/wait interleaving, and the source-level lock review covers the revalidation path.

### Commands to reproduce

```sh
make qemu CPUS=4
```

At the xv6 shell:

```text
joinkillwait
killrace 100
killrace 250
killrace 500
lifecyclecheck
usertests -q
```

### Ownership and coordination

This section records Member B's kernel lifecycle review and evidence. The user-space thread library is used by the test as scaffolding; this report does not claim Member C's library implementation as Member B work. The lock-order and reap summary is prepared for Member A's review; peer approval remains pending.
