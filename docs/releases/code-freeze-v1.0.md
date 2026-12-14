# Code Freeze v1.0 — source baseline and handoff

## Declaration

On **14 December 2026**, Trần Anh Đức (Member B, 20233337) requested the
Code Freeze handoff and publication of the annotated tag
**`code-freeze-v1.0`** for the integrated project.

| Item | Frozen value |
|---|---|
| Shared integration branch | `riscv` |
| Tag | `code-freeze-v1.0` |
| Frozen commit | `9c27bddd9723e785a7ce1bfcd741929b78872329` (merge PR #29) |
| Original evaluation source digest, 92 files | `1931d2e840c858c5aeae250c0c3973269a1c81b98cb41dcaf0a825301faab555` |
| Runtime/build/verification digest, 91 files | `271662de6824651f87ba705897c56590047906e207ed68dd99d08472fa33e527` |
| Local regression | 18/18 cases PASS, clean build with 0 compiler/linker warnings |
| Hosted CI on the frozen commit | Linux and macOS SUCCESS, run 49325537242 |

The tag identifies the previously integrated, tested source commit. This handoff
document and subsequent report/benchmark documentation may be committed after
that source baseline. Resolve the tag explicitly when preparing a demo or a
report; the latest branch tip is not a substitute for the frozen identity.

This declaration records the user's release instruction and verified technical
gates. It does not invent additional human review or final-report acceptance
by Members A/C. The documentation PR follows the repository's different-member
review requirement before merge.

## Technical acceptance and provenance

- The [18-case local evaluation](../../evaluate/code-freeze-threadrace-evaluation.md)
  captured HEAD `f44842f` plus its recorded source patch. PR #29 integrated that
  exact test/build/verification source at the frozen commit: all 92 saved file
  hashes matched before the documentation handoff was prepared.
- The eight `threadrace` runs passed on CPUS=4 (five runs at 100 rounds and one
  at 500 rounds) and CPUS=1 (two runs at 100 rounds). They recorded 5,088 creates
  and exact joins, 4,800 canary checks, and equal before/after physical-page
  counts in every run.
- The same clean-built candidate passed `clonecheck`, `joinkillwait`, `killrace`
  at 100/250/500 rounds, `lifecyclecheck`, `threadtest`, `leaktest`,
  `usertests -q`, and one `parallel_sum` correctness run.
- [Hosted CI run 49325537242](https://github.com/Duc-HUST-ET1/OS-Project/actions/runs/49325537242)
  ran on `riscv` at the frozen commit. Linux passed formatting, kernel/image
  build, full `usertests`, the new concurrent create/join regression, and all
  three filesystem crash-recovery checks. macOS passed its kernel/image build.
- Member A's lock/reap cross-review is recorded in section 3.1 of
  [memory-management-architecture.md](../design/memory-management-architecture.md).
  Member C implemented the library, mutex and PR #28 allocator fix; Member B
  supplied the integration regression and source/evidence audit.

The [freeze source manifest](code-freeze-v1.0-source-manifest.json) derives a
91-file runtime/build/verification set from the original 92-file evaluation.
It excludes only `README.md`, which is documentation. `README` without the
suffix remains included because `Makefile` copies it into `fs.img`. This lets
the documentation handoff update onboarding text while retaining an exact
comparison of all recorded executable/build/verification inputs. Historical
evaluation files and their original digests remain unchanged.

The kernel hash and initial filesystem hash in the evaluation identify the
recorded build. A working `fs.img` is mutable during tests; it is not the source
freeze artifact. Rebuild from the tag when preparing a clean demonstration.

## Frozen behavior and limits

The source baseline includes shared address-space ownership, kernel thread
create/exit/join, exact-TID join with 64-bit results, process-group lifecycle
policy, clone/exec exclusion, the user-thread library and atomic mutex, and the
recorded functional/stress tests.

The PR #28 lock serializes internal library stack malloc/free calls. Arbitrary
direct calls to xv6's unsynchronized allocator remain outside that verified
scope. Overlapping API lifetimes and stack probes do not prove coverage of
every allocator instruction interleaving. Repeated same-byte crash workloads
do not establish every real-device power-loss case. TLS remains the documented
stretch goal, not a completed feature claimed by this freeze.

## Tag-pinned demo handoff

These are final-demo preparation tasks, separate from the technical gates
already recorded above. The final report and demo must cite
`code-freeze-v1.0` and commit `9c27bdd`.

- [ ] Use a clean worktree and confirm the frozen revision:

  ```sh
  git switch --detach code-freeze-v1.0
  git rev-parse HEAD
  # Expected: 9c27bddd9723e785a7ce1bfcd741929b78872329
  make clean
  make qemu CPUS=4
  ```

- [ ] From the xv6 shell, rehearse `threadrace 100`, `clonecheck`,
  `joinkillwait`, `killrace 100`, `killrace 250`, `killrace 500`,
  `lifecyclecheck`, `threadtest`, `leaktest`, `usertests -q`, and `parallel_sum`.
  Wait for each command to return before running the next. Exit QEMU with
  `Ctrl-A`, then `x`.
- [ ] Present the lock/reap and memory-ownership explanation with Member A,
  lifecycle policies and regression evidence with Member B, and the user
  library/mutex and benchmark interpretation with Member C.
- [ ] Add the final report and contribution statements using
  [the report outline](../report/outline.md) and
  [contribution template](../report/contribution-statement-template.md), with
  every screenshot/table tied to the tag or an explicitly identified historical
  run. Documents maintained outside the repository must use the same revision.

## Post-freeze completion and change policy

- Member C still needs repeated `parallel_sum` performance measurements at
  CPUS=1 and CPUS=4 on the frozen source, at least five runs per workload as
  specified in the [benchmark plan](../../tests/benchmark/benchmark-plan.md).
  Existing Week 7 CPUS=4 timings remain historical; the single new correctness
  run is not a substitute for this performance dataset.
- Complete the 15–20 page final report, individual contribution statements,
  code reading and final demo. **Final project/deliverable acceptance remains
  pending** until those outputs are completed.
- Collecting evidence and editing reports/docs may continue after the code
  freeze. Keep the frozen source identity in those outputs.
- Any required implementation fix must go through a feature branch and
  different-member review, with affected regression gates rerun and the new
  source identity recorded. Issue a new tag for an amended baseline; never
  move or overwrite `code-freeze-v1.0`.
