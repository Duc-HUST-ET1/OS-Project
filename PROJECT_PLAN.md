# Project 26105 workload tracker

## Progress snapshot

**Historical baseline:** integrated `riscv` at merge commit `eb4d94a` (PR #13), 15 Nov 2026. For the latest integrated test and freeze-gate state, see “Week 7 verification snapshot” below.

| Member | Integrated progress on `riscv` | Evidence present | Assessment |
| --- | --- | --- | --- |
| A — Đỗ Trọng Nam (20233541) | Shared `addrspace`, per-context trapframe slots, reference counting, shared-page-table growth, worker-thread `fork`/`exec` paths, and cleanup fixes. | `kernel/addrspace.c`, `kernel/addrspace.h`, `kernel/vm.c`, `user/leaktest.c`; leak test covers 1,000 sequential clone/join cycles, 400 threads in batches, heap grow/shrink, and 20 worker fork/exec rounds. | Core implementation is integrated and the leak test passed on CPUS=4. Re-run on the final demo image and review the refcount/cleanup paths. |
| B — Trần Anh Đức (20233337) | Kernel thread create/exit/join; exact-TID join with 64-bit retval; process-group kill/exit; wait/thread separation; worker-context fork policy; exec rejection with live siblings; group lock for clone/exec/exit admission. | `kernel/proc.c`, `kernel/exec.c`, lifecycle gate in `kernel/addrspace.*`, syscall files, `user/clonecheck.c`, `user/lifecyclecheck.c`; Week 7 evidence below. | Core R3/R4 implementation integrated. Week 7 targeted tests pass; Member A lock/reap cross-review sign-off remains pending. |
| C — Đỗ Phương Điệp (20233315) | User thread library and trampoline, atomic mutex, thread functional test, and parallel reduction benchmark for 1/2/4/8 workers. | `user/thread.c`, `user/thread.h`, `user/threadtest.c`, `user/parallel_sum.c`; benchmark matrix reports CPUS=1/4 results, and threadtest covers return value 42 plus the 4 × 10,000 mutex counter. | Prototype and benchmark are integrated. Tick resolution is coarse, so strengthen or repeat timing measurements before treating speedup values as final. |

### Test ownership note

`threadtest.c` currently contains Test 1 and Test 2. The 1,000-cycle clone/join stress test is in `user/leaktest.c` and belongs to A's address-space/resource-lifetime evidence. Do not attribute that test to `threadtest` or to Member C unless the test source is changed.

## Week 7 verification snapshot — 4 Dec 2026

**Base revision:** `be8d181` (`riscv`, merge PR #20), with the uncommitted Member B regression-test change in `user/joinkillwait.c` included in the rebuilt filesystem image. The interactive test run used QEMU `CPUS=4`.

**Member B source change this week:** expanded `joinkillwait` from one run to 10 consecutive concurrent join/kill/wait rounds, resetting synchronization state each round and checking exact-TID join, 64-bit return value, process wait status, and worker-group kill on every iteration.

### Member B lock/reap review notes

Member B's source-level review is complete. No lock-order inversion or unresolved reap defect was found in the inspected paths. This is an independent technical disposition, not Member A's cross-review approval.

| Path | Observed lock order / invariant | Review result and follow-up |
|---|---|---|
| `kkill` | Initial proc lookup releases `p->lock`; then takes `group_lock` → target proc lock → addrspace lock, revalidates PID/TGID/descriptor, marks the group exiting, and drops the gate before scanning contexts. | No stale addrspace pointer is used after dropping the group gate. Ask A to confirm descriptor lifetime against addrspace release/reuse and any call path outside this inspection. |
| `kthread_create` | `group_lock` → addrspace lock for validation/retain. The addrspace lock is released before publication under `wait_lock` → new proc lock; `group_lock` remains held until publication completes. | Inspected reap paths do not acquire `group_lock` while holding `wait_lock`; ask A to check indirect paths and confirm this ordering is safe across addrspace cleanup. |
| `kthread_join` / `kwait` | `wait_lock` → target proc lock; reaping then uses the addrspace lock through `freeproc`/`as_release`. Join copies the 64-bit retval before freeing the target slot. | Reap is serialized by `wait_lock`. Non-creator joiners sleep on the target TID slot, which `kthread_exit` wakes. |
| `kexec` | `group_lock` → addrspace lock for sibling check; releases the gate while loading; reacquires it and revalidates reservation/`exiting` before commit. | No reverse nested order was found in these reviewed paths. Ask A to verify the addrspace replacement and rollback/release side. |

**Member B review disposition:** no code change is indicated by this review. Member A's independent cross-review remains pending and must not be represented as approved.

### Test gate results

| Gate / command | Result on `CPUS=4` | Evidence |
|---|---|---|
| `make kernel/kernel fs.img` | PASS | Integrated kernel and test image built. |
| `joinkillwait` | PASS, 10/10 rounds | Each round passed concurrent exact-TID join with 64-bit retval, child wait/reap, and process-group kill including the worker. |
| `killrace 100` | PASS, 2 stress checks | 100 rounds; 1,228 successful kills, 1,895 rejected calls, 7 timer ticks. |
| `killrace 250` | PASS, 2 stress checks | 250 rounds; 1,757 successful kills, 4,797 rejected calls, 19 timer ticks. |
| `killrace 500` | PASS, 2 stress checks | 500 rounds; 2,020 successful kills, 9,346 rejected calls, 36 timer ticks. |
| `lifecyclecheck` | PASS, 7/7 | All seven lifecycle policy checks passed. |
| `usertests -q` | PASS | Printed `ALL TESTS PASSED`. |
| `threadtest` | PASS | Thread return value 42, mutex counter 40,000, and 1,000 create/join cycles passed. |
| `clonecheck` | FAIL (test invocation) | The test calls `clone(worker, child_sp, 0)`, but `user.h` declares `clone(fcn, arg, stack)`; it passes a null stack. Correct the test argument order and rerun before freeze. |
| `leaktest` | PASS | All 7 checks passed; free-page count returned to baseline (32,530). |
| Member A cross-review | PENDING | Member B's independent review is complete; A's confirmation is not recorded. |
| Full freeze suite (`threadtest`, `clonecheck`, `leaktest`) | BLOCKED | `threadtest` and `leaktest` pass; `clonecheck` has an argument-order defect and needs correction plus rerun. |

`killrace` call counts and timer ticks vary with scheduling; rejected calls include stale-PID attempts. The stress test does not count hits on the narrow lookup-to-gate race window and cannot prove every interleaving was exercised. The current run is evidence for the listed workloads only.

### Code Freeze v1.0 entry conditions

The team can mark the code-freeze candidate ready when all of the following are true:

1. The exact candidate commit is identified and all intended member PRs are merged into the shared integration branch; no unreviewed source changes are present.
2. Member A completes the lock/reap cross-review with Member B; each finding is either fixed and retested or documented with an agreed disposition.
3. A clean build completes without unaddressed compiler warnings (or each accepted warning has an owner and disposition recorded).
4. On the same candidate image with `CPUS=4`, `threadtest`, `clonecheck`, `joinkillwait`, `killrace` (100/250/500), `lifecyclecheck`, `leaktest`, and `usertests -q` pass; commands and output are saved.
5. The final report, test evidence, and demo checklist point to that same candidate revision.

The independent Member B review is complete with no source change indicated. Until Member A's cross-review is recorded and `clonecheck` is corrected and passes on the candidate image, status is **targeted lifecycle gates PASS; Code Freeze readiness PENDING**. `threadtest` and `leaktest` passed on the current integrated image; repeat the full suite on the final candidate revision.

## Original revised project schedule (planning baseline)

| Week | Revised target | Status / timing |
| --- | --- | --- |
| 1 | Repository and build environment | Complete |
| 2 | Design proposal and ownership/API decisions | Complete |
| 3 | Architecture review and lifecycle/address-space design | Complete |
| 4 | Integrated kernel lifecycle, shared address space, user library, and first tests | Complete; implementation stage reached about 1–2 weeks ahead of the original Week 6–7 coding schedule |
| 5 | Midterm checkpoint; demo integrated thread lifecycle and benchmark; capture final CPUS=4 evidence; review coverage matrix | Historical checkpoint; consult the corresponding weekly report |
| 6 | Stabilization sprint: resolve review findings, rerun A/B/C-owned tests on merged `riscv`, improve benchmark timing confidence | Work carried into Week 7; current gates are in the verification snapshot above |
| 7 | Target code-freeze candidate; full regression, documentation, and final acceptance review | Candidate not ready yet: Member A cross-review and full freeze suite remain pending |
| 8 | Buffer for freeze findings, fixes, and final report | Schedule buffer |
| 9 | Official final demo and report | Keep course deadline |

## Initial implementation workload tracker (historical)

The table below records the original implementation work breakdown. Current Week 7 gate status and remaining owners are recorded in the verification snapshot above; the old “Not started” labels are not the live status.

| Member | Task ID | Description | Estimated hours | Dependencies | Reviewer | Acceptance criteria | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A | A-01 | Environment and repo setup; upstream validation | 3 | None | B | Build environment documented and upstream repo confirmed | In progress |
| A | A-02 | Memory and page-table ownership design | 8 | A-01 | B | Design note complete, invariants stated | Not started |
| A | A-03 | Reference-counted resource lifetime checks | 10 | A-02 | B | Leak checks and cleanup paths described | Not started |
| B | B-01 | Kernel thread lifecycle design | 8 | A-01 | A | clone/join semantics documented | Not started |
| B | B-02 | Thread/process state and exit semantics | 10 | B-01 | A | `exit`, `kill`, `wait` interactions documented | Not started |
| B | B-03 | Thread reaping and join implementation | 12 | B-02 | A | Correct lifecycle and reaping rules | Not started |
| C | C-01 | User thread library API design | 6 | B-01 | A | User-visible API and syscall boundaries defined | Completed |
| C | C-02 | Mutex primitive and RISC-V atomics | 8 | C-01 | B | Mutex correctness rules and atomic use documented | Completed |
| C | C-03 | Stress harness and benchmark plan | 10 | B-03, C-02 | A | Functional and benchmark tests defined | Completed |

## Risk log

- Unclear relationship between thread groups and process lifetime
- Risk of page-table double free during exit or join
- Lock-order inversions between process metadata and memory bookkeeping
- User-level mutex misuse due to incorrect atomic use
- CI environment may not provide the required toolchain and QEMU

## Mitigation

- Document invariants before implementation
- Require cross-review for every significant code change
- Keep test and benchmark plans explicit and reproducible
- Use the upstream build as the baseline and avoid silent semantic changes

## Notes

The original schedule was an initial estimate. Current status is based on code and test artifacts integrated into `riscv` as of merge PR #13, not on planned tasks alone. The Week 5 checkpoint date remains fixed; the team is using the early implementation progress to move stabilization and freeze readiness forward.
