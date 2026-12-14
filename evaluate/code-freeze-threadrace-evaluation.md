# Code Freeze — concurrent user-library stress evaluation

Owner: **Trần Anh Đức — 20233337 (Member B; test and evidence)**. Library credit: **Đỗ Phương Điệp — 20233315 (Member C; user thread/mutex library and table_lock fix)**.

Recorded: 2026-12-14T22:01:39+07:00. Technical gates: **PASS**.

This evidence identifies the recorded HEAD plus source patch and per-file manifest. Release approval and an immutable release tag remain separate project decisions.

## Candidate and runtime

| Item | Recorded value |
|---|---|
| HEAD | f44842f09f6a1547c2aa77c2e19a82e6e2474d5d |
| Source SHA-256 | 1931d2e840c858c5aeae250c0c3973269a1c81b98cb41dcaf0a825301faab555 |
| Source unchanged | True |
| Kernel SHA-256 | db265cdc7873143521f6b6100eabae86fdc64c0ae67e23aa7689935a253eb547 |
| Initial fs.img SHA-256 | c585f6197f208aaf85b0b1ca28e41bea7fb288929288b584837b2eb7a697d327 |
| python | 3.10.12 (main, Dec  2 2026, 15:13:05) [GCC 11.4.0] |
| platform | Linux-7.2.5-x86_64-with-glibc2.35 |
| qemu_path | /usr/local/bin/qemu-system-riscv64 |
| qemu | QEMU emulator version 7.2.22<br>Copyright (c) 2003-2022 Fabrice Bellard and the QEMU Project developers |
| compiler_path | /usr/bin/riscv64-unknown-elf-gcc |
| compiler | riscv64-unknown-elf-gcc () 10.2.0<br>Copyright (C) 2020 Free Software Foundation, Inc.<br>This is free software; see the source for copying conditions.  There is NO<br>warranty; not even for MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. |
| make | GNU Make 4.3<br>Built for x86_64-pc-linux-gnu<br>Copyright (C) 1988-2020 Free Software Foundation, Inc.<br>License GPLv3+: GNU GPL version 3 or later <http://gnu.org/licenses/gpl.html><br>This is free software: you are free to change and redistribute it.<br>There is NO WARRANTY, to the extent permitted by law. |
| host_cpu_affinity | [0, 1, 2, 3, 4, 5, 6, 7] |

One clean build precedes a single CPUS=4 session with five 100-round runs, one 500-round run, then all regression gates. A separate CPUS=1 session runs two supplemental 100-round cases using the same filesystem image. There are no discarded warm-up runs. The initial filesystem hash precedes tests; later image hashes are recorded per session in JSON.

Build: **PASS**. Compiler warnings: 0; linker warnings: 0. Inspect the raw build log for warning disposition.

## Gate matrix

| Case | Command | CPUs | Result | Seconds |
|---|---|---:|---|---:|
| cpus4-100-01 | `threadrace 100` | 4 | PASS | 20.436 |
| cpus4-100-02 | `threadrace 100` | 4 | PASS | 20.253 |
| cpus4-100-03 | `threadrace 100` | 4 | PASS | 20.252 |
| cpus4-100-04 | `threadrace 100` | 4 | PASS | 20.453 |
| cpus4-100-05 | `threadrace 100` | 4 | PASS | 20.359 |
| cpus4-500-01 | `threadrace 500` | 4 | PASS | 100.477 |
| cpus4-gate-01 | `clonecheck` | 4 | PASS | 0.086 |
| cpus4-gate-02 | `joinkillwait` | 4 | PASS | 4.144 |
| cpus4-gate-03 | `killrace 100` | 4 | PASS | 0.755 |
| cpus4-gate-04 | `killrace 250` | 4 | PASS | 1.605 |
| cpus4-gate-05 | `killrace 500` | 4 | PASS | 2.917 |
| cpus4-gate-06 | `lifecyclecheck` | 4 | PASS | 20.792 |
| cpus4-gate-07 | `threadtest` | 4 | PASS | 0.614 |
| cpus4-gate-08 | `leaktest` | 4 | PASS | 15.598 |
| cpus4-gate-09 | `usertests -q` | 4 | PASS | 70.64 |
| cpus4-gate-10 | `parallel_sum` | 4 | PASS | 9.818 |
| cpus1-100-01 | `threadrace 100` | 1 | PASS | 20.242 |
| cpus1-100-02 | `threadrace 100` | 1 | PASS | 20.174 |

The threadrace scenario has an explicit child-process exit-status-zero check, six required assertions, and numeric invariants. Existing regression programs are checked by their assertions, shell return, metrics where available, and absence of FAIL/panic tokens; their process exit statuses are not independently inspected. Any missing case, missing marker, changed artifact, timeout, or source change prevents a technical PASS.

## Actual threadrace measurements

| Case | creators | rounds | created | joined | peak_api | mixed_observations | stack_checks | pages_before | pages_after |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| cpus4-100-01 | 4 | 100 | 436 | 436 | 4 | 398 | 400 | 32531 | 32531 |
| cpus4-100-02 | 4 | 100 | 436 | 436 | 4 | 398 | 400 | 32531 | 32531 |
| cpus4-100-03 | 4 | 100 | 436 | 436 | 4 | 398 | 400 | 32531 | 32531 |
| cpus4-100-04 | 4 | 100 | 436 | 436 | 4 | 399 | 400 | 32531 | 32531 |
| cpus4-100-05 | 4 | 100 | 436 | 436 | 4 | 398 | 400 | 32531 | 32531 |
| cpus4-500-01 | 4 | 500 | 2036 | 2036 | 4 | 1998 | 2000 | 32531 | 32531 |
| cpus1-100-01 | 4 | 100 | 436 | 436 | 4 | 398 | 400 | 32531 | 32531 |
| cpus1-100-02 | 4 | 100 | 436 | 436 | 4 | 398 | 400 | 32531 | 32531 |

![Recorded threadrace counts](code-freeze-threadrace-evaluation.svg)

The chart uses observed counts and separate scales. peak_api records overlapping API activity, mixed_observations records the guest's creation/join overlap observation, and stack_checks counts guest stack checks. These finite runs do not estimate race probability, guarantee an internal race window was hit, or prove all races absent. CPUS=1 is supplemental scheduling coverage. Host elapsed seconds are test duration, not a performance comparison.

The created/joined counts include four creator actors, four nested workers per round, and 32 post-stress reuse probes. Stack checks count only nested workers. Probe addresses come from the same worker function and must be at least 4096 bytes apart while all four buffers are live; canary checks complement that observation, not an exhaustive memory-overlap proof.

This regression covers the library's internal stack allocator calls under table_lock. Arbitrary direct malloc/free calls still use xv6's unsynchronized allocator and are outside this verified scope. The single parallel_sum correctness run is not the repeated CPUS=1/4 performance benchmark required by the project plan. A technical PASS here is not a freeze/tag declaration; the tested working-tree changes still require integration and hosted CI on the resulting commit.

## Reproduction and raw evidence

```sh
python3 evaluate/code-freeze-threadrace-evaluation.py --run --overwrite
python3 evaluate/code-freeze-threadrace-evaluation.py --overwrite
```

Do not run concurrently with another QEMU/test process using fs.img. Render-only mode reads saved evidence and verifies raw artifact hashes; it does not rebuild or modify xv6.

- [code-freeze-threadrace-results.json](code-freeze-threadrace-results.json)
- [code-freeze-threadrace-results.csv](code-freeze-threadrace-results.csv)
- [code-freeze-threadrace-build.log](code-freeze-threadrace-build.log)
- [code-freeze-threadrace-cpus4.log](code-freeze-threadrace-cpus4.log)
- [code-freeze-threadrace-cpus1.log](code-freeze-threadrace-cpus1.log)
- [code-freeze-threadrace-source.patch](code-freeze-threadrace-source.patch)
- [code-freeze-threadrace-source-manifest.json](code-freeze-threadrace-source-manifest.json)

## Recorded command output

### cpus4-100-01 — `threadrace 100`

```text
threadrace 100
threadrace: BEGIN creators=4 rounds=100
threadrace: PASS concurrent creators and joins
threadrace: PASS live stack probes separated and canaries intact
threadrace: PASS exact TIDs and 64-bit return values
threadrace: PASS allocator reusable after stress
threadrace: PASS scenario process exited status=0
threadrace: PASS physical pages restored after process exit
threadrace: METRICS creators=4 rounds=100 created=436 joined=436 peak_api=4 mixed_observations=398 stack_checks=400 pages_before=32531 pages_after=32531
threadrace: SUMMARY PASS (6 checks)
```

### cpus4-100-02 — `threadrace 100`

```text
threadrace 100
threadrace: BEGIN creators=4 rounds=100
threadrace: PASS concurrent creators and joins
threadrace: PASS live stack probes separated and canaries intact
threadrace: PASS exact TIDs and 64-bit return values
threadrace: PASS allocator reusable after stress
threadrace: PASS scenario process exited status=0
threadrace: PASS physical pages restored after process exit
threadrace: METRICS creators=4 rounds=100 created=436 joined=436 peak_api=4 mixed_observations=398 stack_checks=400 pages_before=32531 pages_after=32531
threadrace: SUMMARY PASS (6 checks)
```

### cpus4-100-03 — `threadrace 100`

```text
threadrace 100
threadrace: BEGIN creators=4 rounds=100
threadrace: PASS concurrent creators and joins
threadrace: PASS live stack probes separated and canaries intact
threadrace: PASS exact TIDs and 64-bit return values
threadrace: PASS allocator reusable after stress
threadrace: PASS scenario process exited status=0
threadrace: PASS physical pages restored after process exit
threadrace: METRICS creators=4 rounds=100 created=436 joined=436 peak_api=4 mixed_observations=398 stack_checks=400 pages_before=32531 pages_after=32531
threadrace: SUMMARY PASS (6 checks)
```

### cpus4-100-04 — `threadrace 100`

```text
threadrace 100
threadrace: BEGIN creators=4 rounds=100
threadrace: PASS concurrent creators and joins
threadrace: PASS live stack probes separated and canaries intact
threadrace: PASS exact TIDs and 64-bit return values
threadrace: PASS allocator reusable after stress
threadrace: PASS scenario process exited status=0
threadrace: PASS physical pages restored after process exit
threadrace: METRICS creators=4 rounds=100 created=436 joined=436 peak_api=4 mixed_observations=399 stack_checks=400 pages_before=32531 pages_after=32531
threadrace: SUMMARY PASS (6 checks)
```

### cpus4-100-05 — `threadrace 100`

```text
threadrace 100
threadrace: BEGIN creators=4 rounds=100
threadrace: PASS concurrent creators and joins
threadrace: PASS live stack probes separated and canaries intact
threadrace: PASS exact TIDs and 64-bit return values
threadrace: PASS allocator reusable after stress
threadrace: PASS scenario process exited status=0
threadrace: PASS physical pages restored after process exit
threadrace: METRICS creators=4 rounds=100 created=436 joined=436 peak_api=4 mixed_observations=398 stack_checks=400 pages_before=32531 pages_after=32531
threadrace: SUMMARY PASS (6 checks)
```

### cpus4-500-01 — `threadrace 500`

```text
threadrace 500
threadrace: BEGIN creators=4 rounds=500
threadrace: PASS concurrent creators and joins
threadrace: PASS live stack probes separated and canaries intact
threadrace: PASS exact TIDs and 64-bit return values
threadrace: PASS allocator reusable after stress
threadrace: PASS scenario process exited status=0
threadrace: PASS physical pages restored after process exit
threadrace: METRICS creators=4 rounds=500 created=2036 joined=2036 peak_api=4 mixed_observations=1998 stack_checks=2000 pages_before=32531 pages_after=32531
threadrace: SUMMARY PASS (6 checks)
```

### cpus4-gate-01 — `clonecheck`

```text
clonecheck
clonecheck: PASS (worker ran and exact TID 4238 joined, retval=0x123456789ABCDEF0)
```

### cpus4-gate-02 — `joinkillwait`

```text
joinkillwait
joinkillwait: PASS 10 concurrent join/kill/wait rounds
joinkillwait: PASS wait reaped child while join reaped its exact TID and 64-bit retval
joinkillwait: PASS kill stopped each child process group including its worker
joinkillwait: SUMMARY PASS (concurrent join/kill/wait)
```

### cpus4-gate-03 — `killrace 100`

```text
killrace 100
killrace: PASS 100 concurrent kill/reap and addrspace-reuse rounds
killrace: PASS clone/join in every reused child address space
killrace: METRICS rounds=100 kill_ok=1441 kill_rejected=1890 elapsed_ticks=6
killrace: SUMMARY PASS (2 stress checks)
```

### cpus4-gate-04 — `killrace 250`

```text
killrace 250
killrace: PASS 250 concurrent kill/reap and addrspace-reuse rounds
killrace: PASS clone/join in every reused child address space
killrace: METRICS rounds=250 kill_ok=1210 kill_rejected=4733 elapsed_ticks=15
killrace: SUMMARY PASS (2 stress checks)
```

### cpus4-gate-05 — `killrace 500`

```text
killrace 500
killrace: PASS 500 concurrent kill/reap and addrspace-reuse rounds
killrace: PASS clone/join in every reused child address space
killrace: METRICS rounds=500 kill_ok=2075 kill_rejected=9223 elapsed_ticks=28
killrace: SUMMARY PASS (2 stress checks)
```

### cpus4-gate-06 — `lifecyclecheck`

```text
lifecyclecheck
lifecyclecheck: begin policy checks (run with CPUS=4)
lifecyclecheck: PASS wait does not reap thread contexts
lifecyclecheck: PASS exact-TID join returned 0x123456789ABCDEF0
lifecyclecheck: PASS exec rejected while sibling thread exists
lifecyclecheck: PASS worker fork child exec
lifecyclecheck: PASS worker forked, waited for, and exec'd child
lifecyclecheck: PASS failed exec released clone reservation
lifecyclecheck: PASS clone/exec exclusion; 100 clone/join cycles
lifecyclecheck: PASS kill(pid) stopped group and wait reaped leader
lifecyclecheck: SUMMARY PASS (7 policy checks)
```

### cpus4-gate-07 — `threadtest`

```text
threadtest
=== BAT DAU KIEM THU USER THREAD & MUTEX ===
Sinh vien thuc hien: Do Phuong Diep - MSSV: 20233315

[TEST 1] Kiem tra tao luong va nhan ket qua tra ve:
  [Thread] Running with arg = 21
  -> Thread da join xong: TID = 6957, Retval = 42
[PASS] Test 1 hoan tat!

[TEST 2] Kiem tra dong bo Mutex (4 luong x 10000 lan cong):
  -> Gia tri cuoi cung cua shared_counter = 40000 (Ky vong: 40000)
[PASS] Test 2: Mutex amoswap bao ve tuyet doi chinh xac!

[TEST 3] Stress test tao va thu hoi 1000 chu ky luong lien tiep:
  -> Da hoan tat 250 / 1000 chu ky...
  -> Da hoan tat 500 / 1000 chu ky...
  -> Da hoan tat 750 / 1000 chu ky...
  -> Da hoan tat 1000 / 1000 chu ky...
[PASS] Test 3: Vuot qua 1.000 chu ky, khong ro ri stack/proc!

=== HOAN TAT TAT CA CAC BAI TEST CHUC NANG ===
```

### cpus4-gate-08 — `leaktest`

```text
leaktest
=== BAT DAU KIEM THU RO RI BO NHO & REFCOUNT (LEAKTEST) ===
Sinh vien thuc hien: Do Trong Nam - MSSV: 20233541

[INFO] Free pages truoc toan bo bai test: 32530

[TEST 1] Kiem tra 1000 chu ky clone/join lien tiep (Tai su dung 15 Trapframe Slots)...
  -> Da hoan thanh 250 / 1000 chu ky...
  -> Da hoan thanh 500 / 1000 chu ky...
  -> Da hoan thanh 750 / 1000 chu ky...
  -> Da hoan thanh 1000 / 1000 chu ky...
  [PASS] Hoan tat 1000 chu ky! Khong ro ri Trapframe slot hay trang vat ly.

[TEST 2] Kiem tra dong bo as->refcount da luong (50 dot x 8 threads = 400 threads)...
  [PASS] Hoan tat 400 luong song song! Co che refcount & as->lock an toan tuyet doi.

[TEST 3] Kiem tra cap phat & thu hoi dong bo Heap (sbrk +/-) tren Shared Address Space...
  [PASS] Mo rong va thu hoi 4 trang Heap thanh cong, khong gay panic freewalk: leaf!

[TEST 4] Kiem tra luong con (tf_slot > 0) goi fork(), exec() & exit() an toan...
  -> [OK] Worker fork+exec image moi thanh cong!
  -> [OK] Worker fork+exec image moi thanh cong!
  [PASS] Hoan tat 20 chu ky worker thread goi fork/exec/exit! Khong crash, khong panic.

[TEST 5] Kiem tra tran Trapframe Slot (15 workers + 3 luong vuot nguong) & Rollback...
  -> Free pages (Test 5 steady-state): r1 = 32486, r2 = 32486, diff = 0
  [PASS] Tran slot & rollback an toan tuyet doi! Khong ro ri RAM hay slot.

[TEST 6] Kiem tra tranh chap sbrk() + thoat 8 luong dong thoi (10 dot = 80 luong)...
  -> Free pages (Test 6): before = 32486, after = 32486, diff = 0
  [PASS] 80 luong sbrk() & exit() dong thoi an toan tuyet doi! Khong race, khong leak.

[TEST 7] Kiem tra group kill() tren nhom 6 luong dang dung Heap (15 chu ky)...
  -> Free pages (Test 7): before = 32486, after = 32486, diff = 0
  [PASS] 15 chu ky group kill() thu hoi sach 100% RAM, khong double-free/deadlock!

[SUMMARY] Free pages: before = 32530, after = 32530, diff = 0
=== [XAC THUC] TAT CA 7 BAI TEST RO RI BO NHO DEU PASS 100%! ===
```

### cpus4-gate-09 — `usertests -q`

```text
usertests -q
usertests starting
test copyin: OK
test copyout: OK
test copyinstr1: OK
test copyinstr2: OK
test copyinstr3: OK
test rwsbrk: OK
test truncate1: OK
test truncate2: OK
test truncate3: OK
test openiput: OK
test exitiput: OK
test iput: OK
test opentest: OK
test writetest: OK
test writebig: OK
test createtest: OK
test dirtest: OK
test exectest: OK
test pipe1: OK
test killstatus: OK
test killzero: OK
test preempt: kill... wait... OK
test exitwait: OK
test reparent: OK
test twochildren: OK
test forkfork: OK
test forkforkfork: OK
test reparent2: OK
test mem: OK
test sharedfd: OK
test fourfiles: OK
test createdelete: OK
test unlinkread: OK
test linktest: OK
test concreate: OK
test linkunlink: OK
test subdir: OK
test bigwrite: OK
test bigfile: OK
test fourteen: OK
test rmdot: OK
test dirfile: OK
test iref: OK
test forktest: OK
test sbrkbasic: OK
test sbrkmuch: OK
test kernmem: usertrap(): unexpected scause 0xd pid=16121
            sepc=0x1a64 stval=0x80000000
usertrap(): unexpected scause 0xd pid=16122
            sepc=0x1a64 stval=0x8000c350
usertrap(): unexpected scause 0xd pid=16123
            sepc=0x1a64 stval=0x800186a0
usertrap(): unexpected scause 0xd pid=16124
            sepc=0x1a64 stval=0x800249f0
usertrap(): unexpected scause 0xd pid=16125
            sepc=0x1a64 stval=0x80030d40
usertrap(): unexpected scause 0xd pid=16126
            sepc=0x1a64 stval=0x8003d090
usertrap(): unexpected scause 0xd pid=16127
            sepc=0x1a64 stval=0x800493e0
usertrap(): unexpected scause 0xd pid=16128
            sepc=0x1a64 stval=0x80055730
usertrap(): unexpected scause 0xd pid=16129
            sepc=0x1a64 stval=0x80061a80
usertrap(): unexpected scause 0xd pid=16130
            sepc=0x1a64 stval=0x8006ddd0
usertrap(): unexpected scause 0xd pid=16131
            sepc=0x1a64 stval=0x8007a120
usertrap(): unexpected scause 0xd pid=16132
            sepc=0x1a64 stval=0x80086470
usertrap(): unexpected scause 0xd pid=16133
            sepc=0x1a64 stval=0x800927c0
usertrap(): unexpected scause 0xd pid=16134
            sepc=0x1a64 stval=0x8009eb10
usertrap(): unexpected scause 0xd pid=16135
            sepc=0x1a64 stval=0x800aae60
usertrap(): unexpected scause 0xd pid=16136
            sepc=0x1a64 stval=0x800b71b0
usertrap(): unexpected scause 0xd pid=16137
            sepc=0x1a64 stval=0x800c3500
usertrap(): unexpected scause 0xd pid=16138
            sepc=0x1a64 stval=0x800cf850
usertrap(): unexpected scause 0xd pid=16139
            sepc=0x1a64 stval=0x800dbba0
usertrap(): unexpected scause 0xd pid=16140
            sepc=0x1a64 stval=0x800e7ef0
usertrap(): unexpected scause 0xd pid=16141
            sepc=0x1a64 stval=0x800f4240
usertrap(): unexpected scause 0xd pid=16142
            sepc=0x1a64 stval=0x80100590
usertrap(): unexpected scause 0xd pid=16143
            sepc=0x1a64 stval=0x8010c8e0
usertrap(): unexpected scause 0xd pid=16144
            sepc=0x1a64 stval=0x80118c30
usertrap(): unexpected scause 0xd pid=16145
            sepc=0x1a64 stval=0x80124f80
usertrap(): unexpected scause 0xd pid=16146
            sepc=0x1a64 stval=0x801312d0
usertrap(): unexpected scause 0xd pid=16147
            sepc=0x1a64 stval=0x8013d620
usertrap(): unexpected scause 0xd pid=16148
            sepc=0x1a64 stval=0x80149970
usertrap(): unexpected scause 0xd pid=16149
            sepc=0x1a64 stval=0x80155cc0
usertrap(): unexpected scause 0xd pid=16150
            sepc=0x1a64 stval=0x80162010
usertrap(): unexpected scause 0xd pid=16151
            sepc=0x1a64 stval=0x8016e360
usertrap(): unexpected scause 0xd pid=16152
            sepc=0x1a64 stval=0x8017a6b0
usertrap(): unexpected scause 0xd pid=16153
            sepc=0x1a64 stval=0x80186a00
usertrap(): unexpected scause 0xd pid=16154
            sepc=0x1a64 stval=0x80192d50
usertrap(): unexpected scause 0xd pid=16155
            sepc=0x1a64 stval=0x8019f0a0
usertrap(): unexpected scause 0xd pid=16156
            sepc=0x1a64 stval=0x801ab3f0
usertrap(): unexpected scause 0xd pid=16157
            sepc=0x1a64 stval=0x801b7740
usertrap(): unexpected scause 0xd pid=16158
            sepc=0x1a64 stval=0x801c3a90
usertrap(): unexpected scause 0xd pid=16159
            sepc=0x1a64 stval=0x801cfde0
usertrap(): unexpected scause 0xd pid=16160
            sepc=0x1a64 stval=0x801dc130
OK
test MAXVAplus: usertrap(): unexpected scause 0xf pid=16162
            sepc=0x1af4 stval=0x4000000000
usertrap(): unexpected scause 0xf pid=16163
            sepc=0x1af4 stval=0x8000000000
usertrap(): unexpected scause 0xf pid=16164
            sepc=0x1af4 stval=0x10000000000
usertrap(): unexpected scause 0xf pid=16165
            sepc=0x1af4 stval=0x20000000000
usertrap(): unexpected scause 0xf pid=16166
            sepc=0x1af4 stval=0x40000000000
usertrap(): unexpected scause 0xf pid=16167
            sepc=0x1af4 stval=0x80000000000
usertrap(): unexpected scause 0xf pid=16168
            sepc=0x1af4 stval=0x100000000000
usertrap(): unexpected scause 0xf pid=16169
            sepc=0x1af4 stval=0x200000000000
usertrap(): unexpected scause 0xf pid=16170
            sepc=0x1af4 stval=0x400000000000
usertrap(): unexpected scause 0xf pid=16171
            sepc=0x1af4 stval=0x800000000000
usertrap(): unexpected scause 0xf pid=16172
            sepc=0x1af4 stval=0x1000000000000
usertrap(): unexpected scause 0xf pid=16173
            sepc=0x1af4 stval=0x2000000000000
usertrap(): unexpected scause 0xf pid=16174
            sepc=0x1af4 stval=0x4000000000000
usertrap(): unexpected scause 0xf pid=16175
            sepc=0x1af4 stval=0x8000000000000
usertrap(): unexpected scause 0xf pid=16176
            sepc=0x1af4 stval=0x10000000000000
usertrap(): unexpected scause 0xf pid=16177
            sepc=0x1af4 stval=0x20000000000000
usertrap(): unexpected scause 0xf pid=16178
            sepc=0x1af4 stval=0x40000000000000
usertrap(): unexpected scause 0xf pid=16179
            sepc=0x1af4 stval=0x80000000000000
usertrap(): unexpected scause 0xf pid=16180
            sepc=0x1af4 stval=0x100000000000000
usertrap(): unexpected scause 0xf pid=16181
            sepc=0x1af4 stval=0x200000000000000
usertrap(): unexpected scause 0xf pid=16182
            sepc=0x1af4 stval=0x400000000000000
usertrap(): unexpected scause 0xf pid=16183
            sepc=0x1af4 stval=0x800000000000000
usertrap(): unexpected scause 0xf pid=16184
            sepc=0x1af4 stval=0x1000000000000000
usertrap(): unexpected scause 0xf pid=16185
            sepc=0x1af4 stval=0x2000000000000000
usertrap(): unexpected scause 0xf pid=16186
            sepc=0x1af4 stval=0x4000000000000000
usertrap(): unexpected scause 0xf pid=16187
            sepc=0x1af4 stval=0x8000000000000000
OK
test sbrkfail: OK
test sbrkarg: OK
test validatetest: OK
test bsstest: OK
test bigargtest: OK
test argptest: OK
test stacktest: usertrap(): unexpected scause 0xd pid=16207
            sepc=0x1b48 stval=0x11e80
OK
test nowrite: usertrap(): unexpected scause 0xf pid=16209
            sepc=0x1bec stval=0x0
usertrap(): unexpected scause 0xf pid=16210
            sepc=0x1bec stval=0x80000000
usertrap(): unexpected scause 0xf pid=16211
            sepc=0x1bec stval=0x3fffffe000
usertrap(): unexpected scause 0xf pid=16212
            sepc=0x1bec stval=0x3ffffff000
usertrap(): unexpected scause 0xf pid=16213
            sepc=0x1bec stval=0x4000000000
usertrap(): unexpected scause 0xf pid=16214
            sepc=0x1bec stval=0xffffffffffffffff
OK
test pgbug: OK
test sbrkbugs: usertrap(): unexpected scause 0xc pid=16217
            sepc=0x5500 stval=0x5500
usertrap(): unexpected scause 0xc pid=16218
            sepc=0x5500 stval=0x5500
usertrap(): unexpected scause 0xd pid=16219
            sepc=0x544c stval=0x12e98
OK
test sbrklast: OK
test sbrk8000: OK
test badarg: OK
test lazy_alloc: OK
test lazy_unmap: usertrap(): unexpected scause 0xf pid=16225
            sepc=0x4832 stval=0x14000
usertrap(): unexpected scause 0xf pid=16226
            sepc=0x4832 stval=0x1014000
usertrap(): unexpected scause 0xf pid=16227
            sepc=0x4832 stval=0x2014000
usertrap(): unexpected scause 0xf pid=16228
            sepc=0x4832 stval=0x3014000
usertrap(): unexpected scause 0xf pid=16229
            sepc=0x4832 stval=0x4014000
usertrap(): unexpected scause 0xf pid=16230
            sepc=0x4832 stval=0x5014000
usertrap(): unexpected scause 0xf pid=16231
            sepc=0x4832 stval=0x6014000
usertrap(): unexpected scause 0xf pid=16232
            sepc=0x4832 stval=0x7014000
usertrap(): unexpected scause 0xf pid=16233
            sepc=0x4832 stval=0x8014000
usertrap(): unexpected scause 0xf pid=16234
            sepc=0x4832 stval=0x9014000
usertrap(): unexpected scause 0xf pid=16235
            sepc=0x4832 stval=0xa014000
usertrap(): unexpected scause 0xf pid=16236
            sepc=0x4832 stval=0xb014000
usertrap(): unexpected scause 0xf pid=16237
            sepc=0x4832 stval=0xc014000
usertrap(): unexpected scause 0xf pid=16238
            sepc=0x4832 stval=0xd014000
usertrap(): unexpected scause 0xf pid=16239
            sepc=0x4832 stval=0xe014000
usertrap(): unexpected scause 0xf pid=16240
            sepc=0x4832 stval=0xf014000
usertrap(): unexpected scause 0xf pid=16241
            sepc=0x4832 stval=0x10014000
usertrap(): unexpected scause 0xf pid=16242
            sepc=0x4832 stval=0x11014000
usertrap(): unexpected scause 0xf pid=16243
            sepc=0x4832 stval=0x12014000
usertrap(): unexpected scause 0xf pid=16244
            sepc=0x4832 stval=0x13014000
usertrap(): unexpected scause 0xf pid=16245
            sepc=0x4832 stval=0x14014000
usertrap(): unexpected scause 0xf pid=16246
            sepc=0x4832 stval=0x15014000
usertrap(): unexpected scause 0xf pid=16247
            sepc=0x4832 stval=0x16014000
usertrap(): unexpected scause 0xf pid=16248
            sepc=0x4832 stval=0x17014000
usertrap(): unexpected scause 0xf pid=16249
            sepc=0x4832 stval=0x18014000
usertrap(): unexpected scause 0xf pid=16250
            sepc=0x4832 stval=0x19014000
usertrap(): unexpected scause 0xf pid=16251
            sepc=0x4832 stval=0x1a014000
usertrap(): unexpected scause 0xf pid=16252
            sepc=0x4832 stval=0x1b014000
usertrap(): unexpected scause 0xf pid=16253
            sepc=0x4832 stval=0x1c014000
usertrap(): unexpected scause 0xf pid=16254
            sepc=0x4832 stval=0x1d014000
usertrap(): unexpected scause 0xf pid=16255
            sepc=0x4832 stval=0x1e014000
usertrap(): unexpected scause 0xf pid=16256
            sepc=0x4832 stval=0x1f014000
usertrap(): unexpected scause 0xf pid=16257
            sepc=0x4832 stval=0x20014000
usertrap(): unexpected scause 0xf pid=16258
            sepc=0x4832 stval=0x21014000
usertrap(): unexpected scause 0xf pid=16259
            sepc=0x4832 stval=0x22014000
usertrap(): unexpected scause 0xf pid=16260
            sepc=0x4832 stval=0x23014000
usertrap(): unexpected scause 0xf pid=16261
            sepc=0x4832 stval=0x24014000
usertrap(): unexpected scause 0xf pid=16262
            sepc=0x4832 stval=0x25014000
usertrap(): unexpected scause 0xf pid=16263
            sepc=0x4832 stval=0x26014000
usertrap(): unexpected scause 0xf pid=16264
            sepc=0x4832 stval=0x27014000
usertrap(): unexpected scause 0xf pid=16265
            sepc=0x4832 stval=0x28014000
usertrap(): unexpected scause 0xf pid=16266
            sepc=0x4832 stval=0x29014000
usertrap(): unexpected scause 0xf pid=16267
            sepc=0x4832 stval=0x2a014000
usertrap(): unexpected scause 0xf pid=16268
            sepc=0x4832 stval=0x2b014000
usertrap(): unexpected scause 0xf pid=16269
            sepc=0x4832 stval=0x2c014000
usertrap(): unexpected scause 0xf pid=16270
            sepc=0x4832 stval=0x2d014000
usertrap(): unexpected scause 0xf pid=16271
            sepc=0x4832 stval=0x2e014000
usertrap(): unexpected scause 0xf pid=16272
            sepc=0x4832 stval=0x2f014000
usertrap(): unexpected scause 0xf pid=16273
            sepc=0x4832 stval=0x30014000
usertrap(): unexpected scause 0xf pid=16274
            sepc=0x4832 stval=0x31014000
usertrap(): unexpected scause 0xf pid=16275
            sepc=0x4832 stval=0x32014000
usertrap(): unexpected scause 0xf pid=16276
            sepc=0x4832 stval=0x33014000
usertrap(): unexpected scause 0xf pid=16277
            sepc=0x4832 stval=0x34014000
usertrap(): unexpected scause 0xf pid=16278
            sepc=0x4832 stval=0x35014000
usertrap(): unexpected scause 0xf pid=16279
            sepc=0x4832 stval=0x36014000
usertrap(): unexpected scause 0xf pid=16280
            sepc=0x4832 stval=0x37014000
usertrap(): unexpected scause 0xf pid=16281
            sepc=0x4832 stval=0x38014000
usertrap(): unexpected scause 0xf pid=16282
            sepc=0x4832 stval=0x39014000
usertrap(): unexpected scause 0xf pid=16283
            sepc=0x4832 stval=0x3a014000
usertrap(): unexpected scause 0xf pid=16284
            sepc=0x4832 stval=0x3b014000
usertrap(): unexpected scause 0xf pid=16285
            sepc=0x4832 stval=0x3c014000
usertrap(): unexpected scause 0xf pid=16286
            sepc=0x4832 stval=0x3d014000
usertrap(): unexpected scause 0xf pid=16287
            sepc=0x4832 stval=0x3e014000
usertrap(): unexpected scause 0xf pid=16288
            sepc=0x4832 stval=0x3f014000
OK
test lazy_copy: OK
test lazy_copyinstr: OK
test lazy_sbrk: OK
test partial_write: OK
test unlinkcwd: OK
ALL TESTS PASSED
```

### cpus4-gate-10 — `parallel_sum`

```text
parallel_sum
============================================================
  PARALLEL SUM BENCHMARK SUITE - PROJECT 26105
  Sinh vien thuc hien: Do Phuong Diep - MSSV: 20233315
============================================================

[-] Baseline (Don luong): Tong = 23630945000000 | Thoi gian = 30 ticks

------------------------------------------------------------
-> Workers: 1 | Time: 30 ticks | Sum: 23630945000000 | Status: PASS
-> Workers: 2 | Time: 16 ticks | Sum: 23630945000000 | Status: PASS
-> Workers: 4 | Time: 10 ticks | Sum: 23630945000000 | Status: PASS
-> Workers: 8 | Time: 10 ticks | Sum: 23630945000000 | Status: PASS
------------------------------------------------------------
Hoan tat benchmark!
```

### cpus1-100-01 — `threadrace 100`

```text
threadrace 100
threadrace: BEGIN creators=4 rounds=100
threadrace: PASS concurrent creators and joins
threadrace: PASS live stack probes separated and canaries intact
threadrace: PASS exact TIDs and 64-bit return values
threadrace: PASS allocator reusable after stress
threadrace: PASS scenario process exited status=0
threadrace: PASS physical pages restored after process exit
threadrace: METRICS creators=4 rounds=100 created=436 joined=436 peak_api=4 mixed_observations=398 stack_checks=400 pages_before=32531 pages_after=32531
threadrace: SUMMARY PASS (6 checks)
```

### cpus1-100-02 — `threadrace 100`

```text
threadrace 100
threadrace: BEGIN creators=4 rounds=100
threadrace: PASS concurrent creators and joins
threadrace: PASS live stack probes separated and canaries intact
threadrace: PASS exact TIDs and 64-bit return values
threadrace: PASS allocator reusable after stress
threadrace: PASS scenario process exited status=0
threadrace: PASS physical pages restored after process exit
threadrace: METRICS creators=4 rounds=100 created=436 joined=436 peak_api=4 mixed_observations=398 stack_checks=400 pages_before=32531 pages_after=32531
threadrace: SUMMARY PASS (6 checks)
```

