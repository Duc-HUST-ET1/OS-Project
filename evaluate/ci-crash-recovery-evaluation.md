# CI crash recovery — evaluation

Owner: **Trần Anh Đức — Member B — 20233337**.

Recorded session: 2026-12-11T17:31:50+07:00 → 2026-12-11T17:34:45+07:00 (Asia/Ho_Chi_Minh).

Nine-case gate: **PASS**. Recorded cases: **9 / 9**. These are actual measurements; missing runs are not filled in.

## Previous CI failure and changes

The previous CI run passed formatting, build and full usertests, then exhausted 20 log-recovery attempts without observing replay. Its harness used fixed host sleeps and a single output read, and did not await QEMU/make cleanup before reusing the image. These are definite observation and process-lifecycle weaknesses.

The [push job](https://github.com/Duc-HUST-ET1/OS-Project/actions/runs/48761378957/job/149901905057) failed crash recovery after 20 attempts, while the [pull-request job](https://github.com/Duc-HUST-ET1/OS-Project/actions/runs/48761940805/job/149903816308) passed every step, including crash recovery, for the same HEAD `cbdfe6804575b6e17c67d985f2205bad57d00aa4`. Formatting, build and full usertests passed in both jobs. This is direct baseline nondeterminism evidence; without the old guest transcripts it does not identify the exact timing or disk-capacity condition in the failed job, or establish slow CI boot as the definite cause.

The previous logstress also supplied a 500-byte buffer to a 2000-byte write, which read beyond that buffer. Six workers appending 250 × 2000 bytes each request about 3 MB against approximately 363 KiB of free image space; disk exhaustion was a potential additional cause. This capacity comparison does not prove that a particular failed attempt reached the disk-full condition.

The revised `logstress --crash` uses a correctly sized 2000-byte buffer and reopens each of six files to overwrite from offset zero, keeping each file at 2000 bytes. Workers report readiness through a pipe; the coordinator syncs initial writes before printing READY. The host waits for shell/output patterns, pauses QEMU with SIGSTOP, reads the real journal header without modifying fs.img, and kills only after observing a nonempty committed header. A separate post-kill read must still show committed blocks. Cleanup is awaited before reboot.

The mandatory replay and recovery assertions remain enabled: boot output must contain `^recovering`, `ls` must report f5 size 2000, and both orphan recovery tests must pass. No kernel hook or fabricated journal is used.

## Candidate identity

| Item | Recorded value |
|---|---|
| HEAD at start | `cbdfe6804575b6e17c67d985f2205bad57d00aa4` |
| HEAD at end | `cbdfe6804575b6e17c67d985f2205bad57d00aa4` |
| Tracked source SHA-256 at start | `a8ce3d37a987ec2492b05172a0cb02055b507e31064175353b254b7801b3c643` |
| Tracked source SHA-256 at end | `a8ce3d37a987ec2492b05172a0cb02055b507e31064175353b254b7801b3c643` |
| Working-tree source patch SHA-256 | `0ddd964aababbe9eb06a3985acdfc9ad58ca9bc0f7908db388fd98a38dbc6459` |
| HEAD and source unchanged | True |

The digest covers tracked files under kernel/, user/ and mkfs/, plus Makefile, README and test-xv6.py. JSON contains per-file hashes and runtime versions. A working-tree candidate is identified by HEAD plus these source hashes; it is not an already merged release revision.

## Case measurements

| Case | CPUs | Startup delay (s) | Result | Elapsed (s) | OK | Checkpoint blocks | Paused probes | Post-kill blocks | Replay lines | f5 bytes |
|---|---:|---:|---|---:|---:|---|---|---|---:|---|
| cpus4-normal-01 | 4 | 0 | PASS | 11.741 | 3 | 3 | 3 | 3 | 3 | 2000 |
| cpus4-normal-02 | 4 | 0 | PASS | 17.605 | 3 | 3 | 3 | 3 | 3 | 2000 |
| cpus4-normal-03 | 4 | 0 | PASS | 8.834 | 3 | 3 | 3 | 3 | 3 | 2000 |
| cpus4-normal-04 | 4 | 0 | PASS | 8.583 | 3 | 3 | 1 | 3 | 3 | 2000 |
| cpus4-normal-05 | 4 | 0 | PASS | 21.312 | 3 | 3 | 3 | 3 | 3 | 2000 |
| cpus4-delay4s-01 | 4 | 4 | PASS | 47.548 | 3 | 3 | 3 | 3 | 3 | 2000 |
| cpus4-delay4s-02 | 4 | 4 | PASS | 43.836 | 3 | 3 | 5 | 3 | 3 | 2000 |
| cpus1-normal-01 | 1 | 0 | PASS | 6.28 | 3 | 3 | 4 | 3 | 3 | 2000 |
| cpus1-normal-02 | 1 | 0 | PASS | 9.786 | 3 | 3 | 2 | 3 | 3 | 2000 |

![Observed crash-recovery runs](ci-crash-recovery-evaluation.svg)

A case passes only with return code 0, exactly three plain OK lines, a nonempty committed checkpoint and post-kill header, observed replay, f5 size 2000, and no FAIL or kernel panic. The session gate additionally requires all nine planned cases and unchanged source/HEAD.

Elapsed seconds measure the entire host command, including build/image reset and all reboots; they are not filesystem latency. The delay profile adds four seconds before every actual QEMU launch, while --version/-help remain immediate. CPUS=1 complements the required CPUS=4 runs.

## Limits

These small repeat counts show the recorded pass/fail observations. They do not establish a reliability probability, prove all crash windows, or establish that concurrency races are absent. Journal-block and probe counts vary with scheduling and in-flight I/O.

The f5 initial data is synced before the checkpoint and later writes repeat the same bytes. The file-size check therefore provides a replay-path smoke test; it does not verify persistence of the latest unique file contents, validate every replayed byte, or cover every power-loss window. The post-kill header and boot replay checks provide the separate evidence that actual journal recovery occurred.

The checkpoint workload performs bounded overwrites after synced initial file creation. It does not establish coverage of allocation at the instant of a crash or of file growth across a crash; those require separate cases.

## Separate full usertests evidence

Recorded full-usertests log status: **PASS**.

[evaluate/ci-crash-recovery-usertests-full.log](<ci-crash-recovery-usertests-full.log>).

The full-usertests log is produced separately. Its presence or success is checked from the file; the crash repetitions do not rerun full usertests or independently establish its source identity.

## Commands and evidence

```sh
python3 evaluate/ci-crash-recovery-evaluation.py --run --overwrite
# Render the saved measurements without starting QEMU:
python3 evaluate/ci-crash-recovery-evaluation.py --overwrite
```

Each run executes `CPUS=<profile> python3 test-xv6.py crash` sequentially with a 180-second command timeout. Run this script without another process using this repository's fs.img.

Raw results: [ci-crash-recovery-results.json](ci-crash-recovery-results.json). CSV: [ci-crash-recovery-results.csv](ci-crash-recovery-results.csv).


Recorded source patch: [evaluate/ci-crash-recovery-source.patch](<ci-crash-recovery-source.patch>).

| Case | Host log | Guest transcripts | Failed checks |
|---|---|---|---|
| cpus4-normal-01 | [evaluate/ci-crash-recovery-cpus4-normal-01.log](<ci-crash-recovery-cpus4-normal-01.log>) | [evaluate/ci-crash-recovery/cpus4-normal-01](<ci-crash-recovery/cpus4-normal-01>) | None |
| cpus4-normal-02 | [evaluate/ci-crash-recovery-cpus4-normal-02.log](<ci-crash-recovery-cpus4-normal-02.log>) | [evaluate/ci-crash-recovery/cpus4-normal-02](<ci-crash-recovery/cpus4-normal-02>) | None |
| cpus4-normal-03 | [evaluate/ci-crash-recovery-cpus4-normal-03.log](<ci-crash-recovery-cpus4-normal-03.log>) | [evaluate/ci-crash-recovery/cpus4-normal-03](<ci-crash-recovery/cpus4-normal-03>) | None |
| cpus4-normal-04 | [evaluate/ci-crash-recovery-cpus4-normal-04.log](<ci-crash-recovery-cpus4-normal-04.log>) | [evaluate/ci-crash-recovery/cpus4-normal-04](<ci-crash-recovery/cpus4-normal-04>) | None |
| cpus4-normal-05 | [evaluate/ci-crash-recovery-cpus4-normal-05.log](<ci-crash-recovery-cpus4-normal-05.log>) | [evaluate/ci-crash-recovery/cpus4-normal-05](<ci-crash-recovery/cpus4-normal-05>) | None |
| cpus4-delay4s-01 | [evaluate/ci-crash-recovery-cpus4-delay4s-01.log](<ci-crash-recovery-cpus4-delay4s-01.log>) | [evaluate/ci-crash-recovery/cpus4-delay4s-01](<ci-crash-recovery/cpus4-delay4s-01>) | None |
| cpus4-delay4s-02 | [evaluate/ci-crash-recovery-cpus4-delay4s-02.log](<ci-crash-recovery-cpus4-delay4s-02.log>) | [evaluate/ci-crash-recovery/cpus4-delay4s-02](<ci-crash-recovery/cpus4-delay4s-02>) | None |
| cpus1-normal-01 | [evaluate/ci-crash-recovery-cpus1-normal-01.log](<ci-crash-recovery-cpus1-normal-01.log>) | [evaluate/ci-crash-recovery/cpus1-normal-01](<ci-crash-recovery/cpus1-normal-01>) | None |
| cpus1-normal-02 | [evaluate/ci-crash-recovery-cpus1-normal-02.log](<ci-crash-recovery-cpus1-normal-02.log>) | [evaluate/ci-crash-recovery/cpus1-normal-02](<ci-crash-recovery/cpus1-normal-02>) | None |
