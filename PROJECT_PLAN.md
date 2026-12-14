# Project 26105 workload tracker

## Progress snapshot

**Historical baseline:** integrated `riscv` at merge commit `eb4d94a` (PR #13), 15 Nov 2026. The current frozen source is `code-freeze-v1.0` at `9c27bdd` on `riscv`; its 14 Dec handoff is recorded below. Week 8 and Week 7 results remain historical evidence.

| Member | Integrated progress on `riscv` | Evidence present | Assessment |
| --- | --- | --- | --- |
| A — Đỗ Trọng Nam (20233541) | Shared `addrspace`, per-context trapframe slots, reference counting, shared-page-table growth, worker-thread `fork`/`exec` paths, and cleanup fixes. | `kernel/addrspace.c`, `kernel/addrspace.h`, `kernel/vm.c`, `user/leaktest.c`; leak test covers 1,000 sequential clone/join cycles, 400 threads in batches, heap grow/shrink, and 20 worker fork/exec rounds. | Core implementation and cross-review integrated. All seven leak checks pass on the 14 Dec local candidate; final revision handoff is recorded below. |
| B — Trần Anh Đức (20233337) | Kernel thread create/exit/join; exact-TID join with 64-bit retval; process-group kill/exit; wait/thread separation; worker-context fork policy; exec rejection with live siblings; group lock for clone/exec/exit admission. | `kernel/proc.c`, `kernel/exec.c`, lifecycle gate in `kernel/addrspace.*`, syscall files, `user/clonecheck.c`, `user/lifecyclecheck.c`, and new `user/threadrace.c` integration regression; current evidence below. | Core R3/R4 implementation integrated. Member A's lock/reap cross-review is recorded in `b7579dd`, merged by PR #21 (`c8e6408`). The 14 Dec local candidate passes the lifecycle suite and concurrent library regression. |
| C — Đỗ Phương Điệp (20233315) | User thread library and trampoline, atomic mutex, thread functional test, parallel reduction benchmark for 1/2/4/8 workers, and PR #28 library-stack allocator locking. | `user/thread.c`, `user/thread.h`, `user/threadtest.c`, `user/parallel_sum.c`; saved repeated benchmark results identify CPUS=4. The new integration regression exercises concurrent callers of C's library. | Implementation integrated; threadtest, parallel-sum correctness and concurrent library checks pass on the local candidate. Supply the repeated CPUS=1 performance evidence required by the benchmark plan before final performance claims. |

### Test ownership note

The current `user/threadtest.c` includes three checks: retval 42, a mutex-protected counter of 40,000, and 1,000 create/join cycles. Member A's `user/leaktest.c` independently includes 1,000 clone/join cycles and quantitative resource-lifetime checks. These are distinct tests. Running A/C-owned tests as integration gates does not transfer their implementation credit to Member B.

## Code Freeze v1.0 — 14 Dec 2026 (current)

**Owner:** Trần Anh Đức — 20233337 (Member B; integration regression and evidence).
Member C retains implementation credit for the user library, mutex, and PR #28
allocator fix; Member A's recorded lock/reap cross-review remains integrated.

**Frozen integrated revision:** `9c27bddd9723e785a7ce1bfcd741929b78872329`
(merge PR #29), identified by the annotated tag **`code-freeze-v1.0`**.
The user requested this source freeze on 14 Dec. All implementation, regression
and CI changes are already merged; Linux and macOS CI passed on `riscv` at this
exact commit. The [freeze handoff](docs/releases/code-freeze-v1.0.md) pins the
source, demo checklist, remaining deliverables and post-freeze change policy.

**Recorded local validation:** the original run used `f44842f` (merge PR #28)
plus its saved regression/build/CI source patch. Its 92-file source SHA-256 is
`1931d2e840c858c5aeae250c0c3973269a1c81b98cb41dcaf0a825301faab555`;
the recorded source manifest and HEAD were unchanged during that run. Every
saved file hash matched the frozen commit after PR #29 merged. Preserve this
historical identity rather than relabeling the run as a new execution.
The [freeze input manifest](docs/releases/code-freeze-v1.0-source-manifest.json)
also records 91 runtime/build/verification inputs with digest
`271662de6824651f87ba705897c56590047906e207ed68dd99d08472fa33e527`.
Only non-build `README.md` is excluded so onboarding/report documentation can
change after the frozen source baseline. `README` remains included in fs.img.

**PR #28 disposition:** the original race between library-internal stack
allocation and reclamation is addressed by one `table_lock` covering malloc,
slot selection, clone/registration, and rollback, together with the existing
locked join cleanup. Blocking kernel join remains outside that lock. The new
regression exercises concurrent callers without test-side heap allocation.
Arbitrary direct malloc/free calls remain outside this verified library scope;
the underlying allocator has no global lock.

### Recorded technical gates

| Gate | Result on the recorded local candidate | Evidence |
|---|---|---|
| Clean kernel/filesystem build | PASS; 0 compiler/linker warnings | One clean build before both CPU profiles. |
| `threadrace 100`, CPUS=4 | PASS, 5/5 runs | Each run: 436 creates/joins, 400 stack canary checks, physical pages restored. |
| `threadrace 500`, CPUS=4 | PASS, 1/1 run | 2,036 creates/joins and 2,000 stack canary checks. |
| `threadrace 100`, CPUS=1 | PASS, 2/2 runs | Supplemental scheduling coverage; API lifetimes can overlap on one CPU. |
| CPUS=4 integration/regression | PASS, 10/10 commands | `clonecheck`, `joinkillwait`, `killrace` 100/250/500, `lifecyclecheck`, `threadtest`, `leaktest`, `usertests -q`, `parallel_sum`. |
| Integrated hosted CI | PASS on `9c27bdd` | [riscv run 49325537242](https://github.com/Duc-HUST-ET1/OS-Project/actions/runs/49325537242): Linux format/build, full usertests, threadrace and crash recovery; macOS kernel/image build. |
| Source Code Freeze | DECLARED: `code-freeze-v1.0` at `9c27bdd` | User-authorized source freeze; documentation handoff is submitted separately for different-member PR review. Final deliverable acceptance remains pending. |

The eight new stress runs contain 5,088 successful creates and exact joins,
4,800 nested-worker canary checks, and all six assertions pass in every run.
Every run restores physical pages from 32,531 back to 32,531. `peak_api=4`
records overlapping invocation lifetimes, including blocked joins; it is not a
count of simultaneous allocator critical sections. The finite sample does not
prove that every internal race window was hit or that all races are absent.

**Evidence:** [table, commands and analysis](evaluate/code-freeze-threadrace-evaluation.md),
[chart](evaluate/code-freeze-threadrace-evaluation.svg),
[CSV](evaluate/code-freeze-threadrace-results.csv),
[structured results](evaluate/code-freeze-threadrace-results.json),
[source manifest](evaluate/code-freeze-threadrace-source-manifest.json), and
[tested source patch](evaluate/code-freeze-threadrace-source.patch).
Reproduce with `python3 evaluate/code-freeze-threadrace-evaluation.py --run --overwrite`;
omit `--run` to render saved evidence. Historical weekly/crash evaluations are
not overwritten.

**Remaining handoff:** review/merge this documentation handoff according to
CONTRIBUTING.md and complete the final report, individual contribution statements
and demo using the immutable source tag. The source freeze does not assert that
these final deliverables have already been accepted.
This task's one CPUS=4 `parallel_sum` correctness run does not replace Member C's
required repeated CPUS=1/4 performance measurements; the missing CPUS=1 benchmark
evidence noted in the review still needs to be supplied. Final report writing
and demo preparation continue after code freeze.

## Week 8 candidate verification — 11 Dec 2026 (historical)

**Owner:** Trần Anh Đức — 20233337 (Member B). Week 8 Task 2 is complete on the recorded local candidate: correct `clonecheck`, record the existing A/B cross-review, rerun the regression gates, and update freeze readiness.

**Tested candidate:** branch `kernel-thread-lifecycle`, HEAD `6c5f69a0e141fb48c87bcaf1b7a77f5d03f83f00` (contains integrated `riscv` merge `cb94421`), plus the working-tree fix to `user/clonecheck.c`. This identifies a tested local candidate, not an already merged final release commit. The exact source patch, source digest, kernel hash and initial filesystem-image hash are saved with the evidence. Build/test source SHA-256: `7f33e7a6c359fb62f2071f6f6a002a5ed33f5967a9a2e787f6b07d367c3ea4c4`; unchanged throughout the run. Tests ran sequentially in one QEMU session on `CPUS=4`, using the same freshly built kernel/filesystem image.

**Source correction:** `clonecheck` now calls `clone(worker, 0, child_sp)` according to `clone(fcn, arg, stack)`. The worker finishes through `thread_exit_sys(0x123456789abcdef0ULL)`; the coordinator calls `join(tid, &retval)` and verifies both the exact TID and the full 64-bit result. Correcting only the argument order would leave the old process-level `exit()`/`wait()` behavior inconsistent with thread semantics. No kernel policy or A/C implementation change was required.

### Cross-review disposition

Member A's review is **RECORDED AND INTEGRATED**, in [memory-management-architecture.md, section 3.1](docs/design/memory-management-architecture.md), commit `b7579dd` by Đỗ Trọng Nam, merged through PR #21 (`c8e6408`). The earlier “A pending” status is resolved for this review scope. It does not constitute a final release/tag approval.

| Reviewed issue / path | Recorded disposition | Week 8 action / supporting gate |
|---|---|---|
| `kkill`: lookup-to-group-gate descriptor lifetime and lock order | A confirms `group_lock` → proc lock → addrspace lock and PID/TGID/descriptor revalidation before marking exiting. No unresolved finding is recorded. | Keep the integrated implementation; rerun `killrace` at 100/250/500 rounds. |
| `kthread_exit`, `join`, `wait`: zombie ownership, trapframe slot and refcount cleanup | A confirms the trapframe/refcount/reap interaction. `thread_exit` publishes ZOMBIE; actual worker resource release occurs at reap via `freeproc` → `as_release`. | Keep `wait_lock` → target proc lock → addrspace cleanup; rerun `joinkillwait`, `lifecyclecheck`, and `leaktest`. |
| `exec`: reservation, exiting check and image replacement | A confirms revalidation under `group_lock` and the old-image cleanup path. No unresolved finding is recorded. | Retain clone/exec exclusion; `lifecyclecheck` passes rejection, rollback and clone churn checks. |
| `clonecheck`: test/API mismatch carried from Week 7 | The caller passed a null stack; the old worker/reaper used process operations for a thread. | Fix the test to use the declared ABI and thread exit/join, then check exact TID and 64-bit retval. PASS in this run. |

### Week 8 regression gates (historical)

| Gate / command | Result on the recorded candidate, `CPUS=4` | Evidence |
|---|---|---|
| `make clean` then `make kernel/kernel fs.img CPUS=4` | PASS | 0 compiler warnings; 0 linker warnings. |
| `clonecheck` | PASS | Worker TID 4 joined; retval `0x123456789ABCDEF0`. |
| `joinkillwait` | PASS, 10/10 rounds | Exact-TID join, 64-bit retval, child wait/reap and process-group kill including each worker. |
| `killrace 100` | PASS, 2 stress checks | 100 rounds; kill_ok=1,466; kill_rejected=1,798; elapsed_ticks=6. |
| `killrace 250` | PASS, 2 stress checks | 250 rounds; kill_ok=2,141; kill_rejected=4,533; elapsed_ticks=13. |
| `killrace 500` | PASS, 2 stress checks | 500 rounds; kill_ok=1,984; kill_rejected=9,068; elapsed_ticks=28. |
| `lifecyclecheck` | PASS, 7/7 policy checks | Includes wait/thread separation, full-width join result, worker fork/wait/exec, exec rollback, clone/exec exclusion and group teardown. |
| `threadtest` (C-owned integration test) | PASS, 3/3 checks | Retval 42, mutex counter 40,000, and 1,000 create/join cycles. |
| `leaktest` (A-owned integration test) | PASS, 7/7 checks | Free pages before=32,530; after=32,530; diff=0. |
| `usertests -q` | PASS | `ALL TESTS PASSED`. |
| R3/R4 lifecycle regression | PASS on this candidate | Cross-review recorded and all listed technical gates passed. |
| Code Freeze declaration / final tag | PENDING integration and release record | Commit/merge the fix, identify the immutable final candidate, and align final report/demo evidence with it. |

There is one measurement at each `killrace` level (850 configured rounds in total). These counts show workload activity and successful assertions; rejected kills can be expected after exit/reap. Timer ticks are not milliseconds, and kill counts need not grow monotonically with rounds. There is no race-window hit counter or statistical confidence estimate, so PASS does not prove every possible race interleaving was exercised.

**Saved evidence:** [evaluation, full command output and analysis](evaluate/week-8-task-2-member-b-candidate-evaluation.md), [chart](evaluate/week-8-task-2-member-b-candidate-evaluation.svg), [killrace CSV](evaluate/week-8-task-2-member-b-candidate-killrace.csv), [gate CSV](evaluate/week-8-task-2-member-b-candidate-gates.csv), [structured candidate results](evaluate/week-8-task-2-member-b-candidate-results.json), [build log](evaluate/week-8-task-2-member-b-candidate-build.log), [QEMU log](evaluate/week-8-task-2-member-b-candidate-qemu.log), and [tested source patch](evaluate/week-8-task-2-member-b-candidate-source.patch). Week 6/7 evaluation files remain separate historical runs.

To capture a new run and regenerate this task's table/chart:

```sh
python3 evaluate/week-8-task-2-member-b-candidate-tests.py --overwrite
python3 evaluate/week-8-task-2-member-b-candidate-evaluation.py
```

The first command replaces this task's evidence and runs a clean build plus the entire suite; the second reads the saved measurements and redraws the report without running tests. The capture script requires `pexpect` and the existing RISC-V/QEMU toolchain.

## Week 7 verification snapshot — 4 Dec 2026 (historical)

**Historical snapshot:** the pending cross-review and failed `clonecheck` below describe this earlier run. Member A's subsequent review is recorded in PR #21; see Week 8 for the corrected test and current gate status.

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

**Member B review disposition at this snapshot:** no kernel code change was indicated by this review. A's later independent confirmation appears in `docs/design/memory-management-architecture.md`, section 3.1, commit `b7579dd` (PR #21).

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

## Code Freeze v1.0 entry conditions — current

The source-freeze entry conditions are recorded below. Final report writing and
demo preparation follow source freeze in the project schedule; condition 5 is
therefore made explicit as a tag-pinned handoff/checklist, with final deliverable
acceptance still pending.

1. The exact candidate commit is identified and all intended member PRs are merged into the shared integration branch; no unreviewed source changes are present.
2. Member A completes the lock/reap cross-review with Member B; each finding is either fixed and retested or documented with an agreed disposition.
3. A clean build completes without unaddressed compiler warnings (or each accepted warning has an owner and disposition recorded).
4. On the same candidate image with `CPUS=4`, `threadtest`, `clonecheck`, `joinkillwait`, `killrace` (100/250/500), `lifecyclecheck`, `leaktest`, and `usertests -q` pass; commands and output are saved. The PR #28 library regression additionally requires concurrent `threadrace` coverage at 100/500 rounds, with CPUS=1 as supplemental coverage.
5. The freeze handoff, test evidence and demo checklist identify the frozen revision/tag; the final report and contribution statements must use that identity when completed. This does not mark unfinished final deliverables as accepted.

**Current disposition (14 Dec):** conditions 1–4 are satisfied for source commit `9c27bdd`: intended implementation/test PRs are merged, A's cross-review is recorded, the local gates match the frozen source, and integrated Linux/macOS CI passed. Condition 5 is recorded in the tag-pinned freeze handoff; final report/demo acceptance is a later milestone. The user authorized `code-freeze-v1.0` at that tested commit. This documentation PR retains the different-member review requirement and does not claim new peer approvals. Status: **source Code Freeze declared; final deliverable acceptance pending**. Subsequent implementation fixes require review, affected regression reruns and a new tag; never move this tag.

## Original revised project schedule (planning baseline)

| Week | Revised target | Status / timing |
| --- | --- | --- |
| 1 | Repository and build environment | Complete |
| 2 | Design proposal and ownership/API decisions | Complete |
| 3 | Architecture review and lifecycle/address-space design | Complete |
| 4 | Integrated kernel lifecycle, shared address space, user library, and first tests | Complete; implementation stage reached about 1–2 weeks ahead of the original Week 6–7 coding schedule |
| 5 | Midterm checkpoint; demo integrated thread lifecycle and benchmark; capture final CPUS=4 evidence; review coverage matrix | Historical checkpoint; consult the corresponding weekly report |
| 6 | Stabilization sprint: resolve review findings, rerun A/B/C-owned tests on merged `riscv`, improve benchmark timing confidence | Historical stabilization; current gates are in the Week 8 snapshot above |
| 7 | Target code-freeze candidate; full regression, documentation, and final acceptance review | A's cross-review integrated in PR #21; the clonecheck test defect was carried into Week 8 |
| 8 | Final code corrections, candidate regression and freeze handoff | PR #29 integrated; source frozen as `code-freeze-v1.0` at `9c27bdd`, with matching local regression and successful Linux/macOS CI. Documentation handoff follows PR review. |
| 9 | Official final demo and report | Keep course deadline |

## Initial implementation workload tracker (historical)

The table below records the original implementation work breakdown. Current Week 8 gate status and remaining conditions are recorded above; the old “Not started” labels are not the live status.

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

The original schedule was an initial estimate. PR #13 remains the historical implementation baseline; live Member B regression status now comes from the Week 8 candidate identified above, including integrated PRs #21/#22 and the recorded local clonecheck fix. A passing technical suite is distinct from the team's final freeze/commit/tag decision. The remaining final week is reserved for the report, demo preparation and code reading after the final code handoff.
