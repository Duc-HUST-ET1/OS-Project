# CI crash readiness barrier — evaluation

Owner: **Trần Anh Đức — Member B — 20233337**.

Recorded session: 2026-12-11T17:55:48+07:00 → 2026-12-11T17:57:49+07:00 (Asia/Ho_Chi_Minh).

12-case gate: **PASS**. Recorded cases: **12 / 12**; passing recorded cases: **12 / 12**. Missing observations are not filled in.

## Why another fix was needed

After the first crash-harness fix (local baseline revision `e5549a1990edf5e8fbefd90ed0999daf93e96e57`), the user reported a CI run failing after 31 seconds while waiting for `^logstress: READY workers=6 bytes=2000$`. Its captured guest output reached the shell and echoed the logstress command, but did not print READY before termination. Formatting was not the reported failing stage. This transcript localizes the observed timeout to the readiness wait; it does not show exactly which worker or kernel operation blocked.

The [previous local evaluation](ci-crash-recovery-evaluation.md) recorded 9/9 passing runs for the earlier candidate. That evidence remains historical and has not been overwritten. The subsequent CI failure demonstrates that the earlier sample and profiles were insufficient to establish CI stability; a 9/9 sample did not prove the readiness protocol was race-free.

The first 12-case run of the new readiness barrier returned 0 and printed three OK lines in all 12 commands. Evaluator version 1 classified 4 cases PASS and 8 cases FAIL solely because its saved-guest f5 parser required a newline after 2000. In those eight transcripts QEMU's signal-15 shutdown diagnostic was appended directly after the correct size; the host size assertion had already passed. The [complete parser-v1 evidence archive](ci-crash-ready-barrier-parser-v1/README.md) preserves that script, classifications and raw logs. Those results have not been relabeled. This evaluator accepts only a complete 2000-byte row or the exact known shutdown-diagnostic suffix; it still rejects size 20000 and arbitrary suffixes. The measurements below come from a separate new 12-case run with the corrected evaluator; the host's numeric size assertion is unchanged.

Source review found that the initial implementation let workers enter their continuous write loop immediately after acknowledging initialization. The coordinator then called sync while those workers could continue generating journal activity. This was a protocol weakness. The user-provided guest transcript alone cannot establish that this was the exact blocked operation in the failed CI run.

## Readiness protocol under test

1. Each worker creates its file, writes 2000 initial bytes, closes its file descriptor, and acknowledges initialization through the readiness pipe.
2. Each worker waits on a separate start pipe and cannot begin its continuous overwrite loop yet.
3. After all six acknowledgements, the coordinator prints INITIALIZED, syncs the initial files while workers remain blocked, and prints SYNCED.
4. The coordinator releases all workers, prints READY, and the workers begin the bounded overwrite workload.
5. The host requires INITIALIZED → SYNCED → READY within one shared 30-second deadline before it looks for a committed journal checkpoint. Extending one phase cannot reset the total deadline.

The existing crash assertions remain active: the real journal header must be nonempty at the checkpoint and after kill; reboot must show actual replay; f5 must have size 2000; and both orphan recovery tests must pass. The harness does not fabricate the journal or add a test hook to the kernel.

## Candidate identity

| Item | Recorded value |
|---|---|
| HEAD at start | `e5549a1990edf5e8fbefd90ed0999daf93e96e57` |
| HEAD at end | `e5549a1990edf5e8fbefd90ed0999daf93e96e57` |
| Source SHA-256 at start | `2b5e1b6dbd22eb94a6d5e33a1c56f6a8aafb6333b8123a21445f9bce4e18ae7a` |
| Source SHA-256 at end | `2b5e1b6dbd22eb94a6d5e33a1c56f6a8aafb6333b8123a21445f9bce4e18ae7a` |
| Tracked source patch SHA-256 | `56ccc102d58650eee8d9b1fa8eb2615873fdee64bc2179eb45118b88fac78ef0` |
| HEAD and source unchanged | True |

The source digest includes tracked files in kernel/, user/ and mkfs/, Makefile, README, test-xv6.py, and this evaluator (including before its first commit). JSON stores per-file hashes, runtime versions and guest-transcript hashes. The source patch records tracked runtime changes against HEAD. A working-tree candidate is identified by HEAD plus these hashes; it is not an already merged release revision.

## Case measurements

| Case | Guest CPUs | Delay (s) | Host affinity | Result | Elapsed (s) | OK | INIT/SYNC/READY | Checkpoint blocks | Post-kill blocks | Replay lines | f5 bytes |
|---|---:|---:|---|---|---:|---:|---|---|---|---:|---|
| cpus4-normal-01 | 4 | 0 | 8 allowed CPUs (JSON) | PASS | 6.929 | 3 | 1/1/1 | 9 | 9 | 9 | 2000 |
| cpus4-normal-02 | 4 | 0 | 8 allowed CPUs (JSON) | PASS | 6.929 | 3 | 1/1/1 | 9 | 9 | 9 | 2000 |
| cpus4-normal-03 | 4 | 0 | 8 allowed CPUs (JSON) | PASS | 8.084 | 3 | 1/1/1 | 11 | 11 | 11 | 2000 |
| cpus4-normal-04 | 4 | 0 | 8 allowed CPUs (JSON) | PASS | 7.18 | 3 | 1/1/1 | 11 | 11 | 11 | 2000 |
| cpus4-normal-05 | 4 | 0 | 8 allowed CPUs (JSON) | PASS | 4.824 | 3 | 1/1/1 | 11 | 11 | 11 | 2000 |
| cpus4-delay4s-01 | 4 | 4 | 8 allowed CPUs (JSON) | PASS | 31.261 | 3 | 1/1/1 | 11 | 11 | 11 | 2000 |
| cpus4-delay4s-02 | 4 | 4 | 8 allowed CPUs (JSON) | PASS | 28.597 | 3 | 1/1/1 | 11 | 11 | 11 | 2000 |
| cpus4-onehostcpu-01 | 4 | 0 | CPU 0 | PASS | 6.981 | 3 | 1/1/1 | 3 | 3 | 3 | 2000 |
| cpus4-onehostcpu-02 | 4 | 0 | CPU 0 | PASS | 6.981 | 3 | 1/1/1 | 3 | 3 | 3 | 2000 |
| cpus4-onehostcpu-03 | 4 | 0 | CPU 0 | PASS | 7.334 | 3 | 1/1/1 | 3 | 3 | 3 | 2000 |
| cpus1-normal-01 | 1 | 0 | 8 allowed CPUs (JSON) | PASS | 2.871 | 3 | 1/1/1 | 3 | 3 | 3 | 2000 |
| cpus1-normal-02 | 1 | 0 | 8 allowed CPUs (JSON) | PASS | 2.872 | 3 | 1/1/1 | 3 | 3 | 3 | 2000 |

![Observed readiness-barrier runs](ci-crash-ready-barrier-evaluation.svg)

Each passing case must return 0, print exactly three plain OK lines, observe all three readiness phases in order in both host and saved guest output, and satisfy the real-checkpoint, post-kill, replay and f5 assertions. All six guest transcripts must be saved, every QEMU launch must confirm the profile's guest CPU count and configured host affinity/delay, and no FAIL or kernel panic may appear. The session gate also requires all 12 planned cases and unchanged source/HEAD.

Elapsed time includes build/image reset and every QEMU reboot; it is not filesystem latency. Delay=4s adds four seconds before every actual QEMU launch; version/help queries stay immediate. The one-host-CPU profile keeps four guest CPUs but pins the QEMU process to the first CPU in the evaluator's allowed host affinity set. That changes host scheduling pressure; it does not simulate a four-core physical board. The wrapper records the effective affinity immediately before exec, and QEMU threads inherit it. Normal profiles inherit all CPUs available to this evaluator.

## Baseline and local reproduction

The CI readiness timeout is the user-reported failure above. A single separate local run of the original revision passed all three crash subtests; it did not reproduce the timeout locally. This difference is recorded, not treated as a reproduction or as evidence that the CI report was invalid. Local QEMU/compiler versions are saved in JSON; their equality to the failed CI runner's versions has not been established.

Original-revision local command log: [evaluate/ci-crash-ready-barrier-baseline-cpus4.log](<ci-crash-ready-barrier-baseline-cpus4.log>).

User-provided CI failure excerpt: [evaluate/ci-crash-ready-barrier-ci-failure.txt](<ci-crash-ready-barrier-ci-failure.txt>).

## Limits

The measured pass/fail counts characterize these runs only. They do not estimate a reliability probability, prove all crash windows, or prove that all races are absent. A hosted CI run of the new revision is still required before calling the CI issue resolved.

INITIALIZED/SYNCED/READY establish the coordinator's progress and ordering. They do not expose every worker program counter. Source review of the blocked start pipe provides the separate explanation for why writes cannot start before the sync phase.

Workers write the same 2000-byte contents repeatedly after synced initial creation. The f5 size assertion is a replay-path smoke check; it does not verify persistence of the newest unique contents or every replayed byte. Allocation-at-crash, file growth across a crash, real device cache behavior and physical power loss need separate tests. Journal/probe counts can vary with scheduling and in-flight I/O.

## Separate full usertests evidence

Recorded full-usertests status for this evidence prefix: **PASS**.

[evaluate/ci-crash-ready-barrier-usertests-full.log](<ci-crash-ready-barrier-usertests-full.log>).

This crash matrix does not rerun full usertests. Historical full-usertests logs are not relabeled as new-candidate results. If a separate new log exists, its contents are inspected independently and its source identity must be checked separately.

## Commands and evidence

```sh
python3 evaluate/ci-crash-ready-barrier-evaluation.py --run --overwrite
# Render saved measurements without starting QEMU:
python3 evaluate/ci-crash-ready-barrier-evaluation.py --overwrite
```

Each case runs `CPUS=<profile> python3 test-xv6.py crash` sequentially with a 180-second timeout. Never run another VM or test that uses this repository's fs.img at the same time. --overwrite affects only this task prefix; historical ci-crash-recovery and week evidence are not changed.

Raw results: [ci-crash-ready-barrier-results.json](ci-crash-ready-barrier-results.json). CSV: [ci-crash-ready-barrier-results.csv](ci-crash-ready-barrier-results.csv).

Recorded tracked-source patch: [evaluate/ci-crash-ready-barrier-source.patch](<ci-crash-ready-barrier-source.patch>).

| Case | Host log | Guest transcripts | Failed checks |
|---|---|---|---|
| cpus4-normal-01 | [evaluate/ci-crash-ready-barrier-cpus4-normal-01.log](<ci-crash-ready-barrier-cpus4-normal-01.log>) | [evaluate/ci-crash-ready-barrier/cpus4-normal-01](<ci-crash-ready-barrier/cpus4-normal-01>) | None |
| cpus4-normal-02 | [evaluate/ci-crash-ready-barrier-cpus4-normal-02.log](<ci-crash-ready-barrier-cpus4-normal-02.log>) | [evaluate/ci-crash-ready-barrier/cpus4-normal-02](<ci-crash-ready-barrier/cpus4-normal-02>) | None |
| cpus4-normal-03 | [evaluate/ci-crash-ready-barrier-cpus4-normal-03.log](<ci-crash-ready-barrier-cpus4-normal-03.log>) | [evaluate/ci-crash-ready-barrier/cpus4-normal-03](<ci-crash-ready-barrier/cpus4-normal-03>) | None |
| cpus4-normal-04 | [evaluate/ci-crash-ready-barrier-cpus4-normal-04.log](<ci-crash-ready-barrier-cpus4-normal-04.log>) | [evaluate/ci-crash-ready-barrier/cpus4-normal-04](<ci-crash-ready-barrier/cpus4-normal-04>) | None |
| cpus4-normal-05 | [evaluate/ci-crash-ready-barrier-cpus4-normal-05.log](<ci-crash-ready-barrier-cpus4-normal-05.log>) | [evaluate/ci-crash-ready-barrier/cpus4-normal-05](<ci-crash-ready-barrier/cpus4-normal-05>) | None |
| cpus4-delay4s-01 | [evaluate/ci-crash-ready-barrier-cpus4-delay4s-01.log](<ci-crash-ready-barrier-cpus4-delay4s-01.log>) | [evaluate/ci-crash-ready-barrier/cpus4-delay4s-01](<ci-crash-ready-barrier/cpus4-delay4s-01>) | None |
| cpus4-delay4s-02 | [evaluate/ci-crash-ready-barrier-cpus4-delay4s-02.log](<ci-crash-ready-barrier-cpus4-delay4s-02.log>) | [evaluate/ci-crash-ready-barrier/cpus4-delay4s-02](<ci-crash-ready-barrier/cpus4-delay4s-02>) | None |
| cpus4-onehostcpu-01 | [evaluate/ci-crash-ready-barrier-cpus4-onehostcpu-01.log](<ci-crash-ready-barrier-cpus4-onehostcpu-01.log>) | [evaluate/ci-crash-ready-barrier/cpus4-onehostcpu-01](<ci-crash-ready-barrier/cpus4-onehostcpu-01>) | None |
| cpus4-onehostcpu-02 | [evaluate/ci-crash-ready-barrier-cpus4-onehostcpu-02.log](<ci-crash-ready-barrier-cpus4-onehostcpu-02.log>) | [evaluate/ci-crash-ready-barrier/cpus4-onehostcpu-02](<ci-crash-ready-barrier/cpus4-onehostcpu-02>) | None |
| cpus4-onehostcpu-03 | [evaluate/ci-crash-ready-barrier-cpus4-onehostcpu-03.log](<ci-crash-ready-barrier-cpus4-onehostcpu-03.log>) | [evaluate/ci-crash-ready-barrier/cpus4-onehostcpu-03](<ci-crash-ready-barrier/cpus4-onehostcpu-03>) | None |
| cpus1-normal-01 | [evaluate/ci-crash-ready-barrier-cpus1-normal-01.log](<ci-crash-ready-barrier-cpus1-normal-01.log>) | [evaluate/ci-crash-ready-barrier/cpus1-normal-01](<ci-crash-ready-barrier/cpus1-normal-01>) | None |
| cpus1-normal-02 | [evaluate/ci-crash-ready-barrier-cpus1-normal-02.log](<ci-crash-ready-barrier-cpus1-normal-02.log>) | [evaluate/ci-crash-ready-barrier/cpus1-normal-02](<ci-crash-ready-barrier/cpus1-normal-02>) | None |
