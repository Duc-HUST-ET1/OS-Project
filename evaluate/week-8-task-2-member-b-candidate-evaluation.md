# Week 8 Task 2 — Member B candidate regression, CPUS=4 — evaluation

Owner: **Trần Anh Đức — 20233337 (Member B)**. Recorded date: **2026-12-11T16:37:59.261610+07:00**. Environment: **QEMU xv6, CPUS=4**.

Recorded technical gates: **PASS**. Code Freeze: **PENDING final candidate integration, immutable commit/tag, and final report/demo acceptance**.

A passing local run identifies this HEAD plus its recorded working-tree patch. It does not identify an already merged final release commit. If integration changes the tested source, rerun the gates against that candidate.

## Candidate identity

| Item | Recorded value |
|---|---|
| HEAD | `6c5f69a0e141fb48c87bcaf1b7a77f5d03f83f00` |
| Source SHA-256 | `7f33e7a6c359fb62f2071f6f6a002a5ed33f5967a9a2e787f6b07d367c3ea4c4` |
| Source unchanged during session | YES |
| Working-tree patch SHA-256 | `d4a694be3e2c74966d0823447da2d3b2d4f2a14b2d671a626400a3ec05e4d32c` |
| Kernel SHA-256 | `a03b0110a029d0db9e39d9af9907795599491954c6cbcddcc514a3a0ecd3f9fa` |
| Initial filesystem image SHA-256 | `1fd4dcb31c0dff13b4100deed8db9c5cc7cb04276f145a838f903927c718dce3` |

The filesystem hash describes the image before the test session; xv6 tests can modify the mounted image.

## Build and warning disposition

| Check | Result | Disposition |
|---|---|---|
| Build | PASS | See the raw build log. |
| Compiler warnings | 0 | None recorded. |
| Linker warnings | 0 | None recorded. |

## Regression gate matrix

| Command | Result | Evidence |
|---|---|---|
| `clonecheck` | PASS | clonecheck: PASS (worker ran and exact TID 4 joined, retval=0x123456789ABCDEF0) |
| `joinkillwait` | PASS | joinkillwait: PASS 10 concurrent join/kill/wait rounds; joinkillwait: PASS wait reaped child while join reaped its exact TID and 64-bit retval; joinkillwait: PASS kill stopped each child process group including its worker; joinkillwait: SUMMARY PASS (concurrent join/kill/wait) |
| `killrace 100` | PASS | killrace: PASS 100 concurrent kill/reap and addrspace-reuse rounds; killrace: PASS clone/join in every reused child address space; killrace: METRICS rounds=100 kill_ok=1466 kill_rejected=1798 elapsed_ticks=6; killrace: SUMMARY PASS (2 stress checks) |
| `killrace 250` | PASS | killrace: PASS 250 concurrent kill/reap and addrspace-reuse rounds; killrace: PASS clone/join in every reused child address space; killrace: METRICS rounds=250 kill_ok=2141 kill_rejected=4533 elapsed_ticks=13; killrace: SUMMARY PASS (2 stress checks) |
| `killrace 500` | PASS | killrace: PASS 500 concurrent kill/reap and addrspace-reuse rounds; killrace: PASS clone/join in every reused child address space; killrace: METRICS rounds=500 kill_ok=1984 kill_rejected=9068 elapsed_ticks=28; killrace: SUMMARY PASS (2 stress checks) |
| `lifecyclecheck` | PASS | lifecyclecheck: PASS wait does not reap thread contexts; lifecyclecheck: PASS exact-TID join returned 0x123456789ABCDEF0; lifecyclecheck: PASS exec rejected while sibling thread exists; lifecyclecheck: PASS worker fork child exec; lifecyclecheck: PASS worker forked, waited for, and exec'd child; lifecyclecheck: PASS failed exec released clone reservation; lifecyclecheck: PASS clone/exec exclusion; 100 clone/join cycles; lifecyclecheck: PASS kill(pid) stopped group and wait reaped leader; lifecyclecheck: SUMMARY PASS (7 policy checks) |
| `threadtest` | PASS | [PASS] Test 1 hoan tat!; [PASS] Test 2: Mutex amoswap bao ve tuyet doi chinh xac!; [PASS] Test 3: Vuot qua 1.000 chu ky, khong ro ri stack/proc! |
| `leaktest` | PASS | [PASS] Hoan tat 1000 chu ky! Khong ro ri Trapframe slot hay trang vat ly.; [PASS] Hoan tat 400 luong song song! Co che refcount & as->lock an toan tuyet doi.; [PASS] Mo rong va thu hoi 4 trang Heap thanh cong, khong gay panic freewalk: leaf!; [PASS] Hoan tat 20 chu ky worker thread goi fork/exec/exit! Khong crash, khong panic.; [PASS] Tran slot & rollback an toan tuyet doi! Khong ro ri RAM hay slot.; [PASS] 80 luong sbrk() & exit() dong thoi an toan tuyet doi! Khong race, khong leak.; [PASS] 15 chu ky group kill() thu hoi sach 100% RAM, khong double-free/deadlock!; [SUMMARY] Free pages: before = 32530, after = 32530, diff = 0; === [XAC THUC] TAT CA 7 BAI TEST RO RI BO NHO DEU PASS 100%! === |
| `usertests -q` | PASS | ALL TESTS PASSED |

## killrace measurements

One run per configured round count (**n=1**, CPUS=4).

| Rounds | kill() returned 0 | kill() rejected | Elapsed ticks | Result |
|---:|---:|---:|---:|---|
| 100 | 1466 | 1798 | 6 | PASS |
| 250 | 2141 | 4533 | 13 | PASS |
| 500 | 1984 | 9068 | 28 | PASS |

![Week 8 Member B candidate measurements](week-8-task-2-member-b-candidate-evaluation.svg)

Elapsed time is measured in **xv6 timer ticks**, not milliseconds. Successful and rejected kill calls count workload activity; rejection can be an expected result when a target has already exited or been reaped. The rejection count is not a test failure count.

Each round count has only one observation, so this table cannot estimate variance, confidence intervals, or a reliable performance trend. The chart uses separate scales for each metric. Scheduling and timer granularity can change both call counts and elapsed ticks between runs.

killrace has no counter for entry into the narrow PID lookup/reuse race window. A passing run confirms the assertions exercised during this session; it does not prove that the race window was hit or that all races are absent. The lock-order and reap review remains complementary evidence.

## Recorded command output

### `clonecheck` — PASS

```text
clonecheck
clonecheck: PASS (worker ran and exact TID 4 joined, retval=0x123456789ABCDEF0)
```

### `joinkillwait` — PASS

```text
joinkillwait
joinkillwait: PASS 10 concurrent join/kill/wait rounds
joinkillwait: PASS wait reaped child while join reaped its exact TID and 64-bit retval
joinkillwait: PASS kill stopped each child process group including its worker
joinkillwait: SUMMARY PASS (concurrent join/kill/wait)
```

### `killrace 100` — PASS

```text
killrace 100
killrace: PASS 100 concurrent kill/reap and addrspace-reuse rounds
killrace: PASS clone/join in every reused child address space
killrace: METRICS rounds=100 kill_ok=1466 kill_rejected=1798 elapsed_ticks=6
killrace: SUMMARY PASS (2 stress checks)
```

### `killrace 250` — PASS

```text
killrace 250
killrace: PASS 250 concurrent kill/reap and addrspace-reuse rounds
killrace: PASS clone/join in every reused child address space
killrace: METRICS rounds=250 kill_ok=2141 kill_rejected=4533 elapsed_ticks=13
killrace: SUMMARY PASS (2 stress checks)
```

### `killrace 500` — PASS

```text
killrace 500
killrace: PASS 500 concurrent kill/reap and addrspace-reuse rounds
killrace: PASS clone/join in every reused child address space
killrace: METRICS rounds=500 kill_ok=1984 kill_rejected=9068 elapsed_ticks=28
killrace: SUMMARY PASS (2 stress checks)
```

### `lifecyclecheck` — PASS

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

### `threadtest` — PASS

```text
threadtest
=== BAT DAU KIEM THU USER THREAD & MUTEX ===
Sinh vien thuc hien: Do Phuong Diep - MSSV: 20233315

[TEST 1] Kiem tra tao luong va nhan ket qua tra ve:
  [Thread] Running with arg = 21
  -> Thread da join xong: TID = 2723, Retval = 42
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

### `leaktest` — PASS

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

### `usertests -q` — PASS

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
test kernmem: usertrap(): unexpected scause 0xd pid=11887
            sepc=0x1a64 stval=0x80000000
usertrap(): unexpected scause 0xd pid=11888
            sepc=0x1a64 stval=0x8000c350
usertrap(): unexpected scause 0xd pid=11889
            sepc=0x1a64 stval=0x800186a0
usertrap(): unexpected scause 0xd pid=11890
            sepc=0x1a64 stval=0x800249f0
usertrap(): unexpected scause 0xd pid=11891
            sepc=0x1a64 stval=0x80030d40
usertrap(): unexpected scause 0xd pid=11892
            sepc=0x1a64 stval=0x8003d090
usertrap(): unexpected scause 0xd pid=11893
            sepc=0x1a64 stval=0x800493e0
usertrap(): unexpected scause 0xd pid=11894
            sepc=0x1a64 stval=0x80055730
usertrap(): unexpected scause 0xd pid=11895
            sepc=0x1a64 stval=0x80061a80
usertrap(): unexpected scause 0xd pid=11896
            sepc=0x1a64 stval=0x8006ddd0
usertrap(): unexpected scause 0xd pid=11897
            sepc=0x1a64 stval=0x8007a120
usertrap(): unexpected scause 0xd pid=11898
            sepc=0x1a64 stval=0x80086470
usertrap(): unexpected scause 0xd pid=11899
            sepc=0x1a64 stval=0x800927c0
usertrap(): unexpected scause 0xd pid=11900
            sepc=0x1a64 stval=0x8009eb10
usertrap(): unexpected scause 0xd pid=11901
            sepc=0x1a64 stval=0x800aae60
usertrap(): unexpected scause 0xd pid=11902
            sepc=0x1a64 stval=0x800b71b0
usertrap(): unexpected scause 0xd pid=11903
            sepc=0x1a64 stval=0x800c3500
usertrap(): unexpected scause 0xd pid=11904
            sepc=0x1a64 stval=0x800cf850
usertrap(): unexpected scause 0xd pid=11905
            sepc=0x1a64 stval=0x800dbba0
usertrap(): unexpected scause 0xd pid=11906
            sepc=0x1a64 stval=0x800e7ef0
usertrap(): unexpected scause 0xd pid=11907
            sepc=0x1a64 stval=0x800f4240
usertrap(): unexpected scause 0xd pid=11908
            sepc=0x1a64 stval=0x80100590
usertrap(): unexpected scause 0xd pid=11909
            sepc=0x1a64 stval=0x8010c8e0
usertrap(): unexpected scause 0xd pid=11910
            sepc=0x1a64 stval=0x80118c30
usertrap(): unexpected scause 0xd pid=11911
            sepc=0x1a64 stval=0x80124f80
usertrap(): unexpected scause 0xd pid=11912
            sepc=0x1a64 stval=0x801312d0
usertrap(): unexpected scause 0xd pid=11913
            sepc=0x1a64 stval=0x8013d620
usertrap(): unexpected scause 0xd pid=11914
            sepc=0x1a64 stval=0x80149970
usertrap(): unexpected scause 0xd pid=11915
            sepc=0x1a64 stval=0x80155cc0
usertrap(): unexpected scause 0xd pid=11916
            sepc=0x1a64 stval=0x80162010
usertrap(): unexpected scause 0xd pid=11917
            sepc=0x1a64 stval=0x8016e360
usertrap(): unexpected scause 0xd pid=11918
            sepc=0x1a64 stval=0x8017a6b0
usertrap(): unexpected scause 0xd pid=11919
            sepc=0x1a64 stval=0x80186a00
usertrap(): unexpected scause 0xd pid=11920
            sepc=0x1a64 stval=0x80192d50
usertrap(): unexpected scause 0xd pid=11921
            sepc=0x1a64 stval=0x8019f0a0
usertrap(): unexpected scause 0xd pid=11922
            sepc=0x1a64 stval=0x801ab3f0
usertrap(): unexpected scause 0xd pid=11923
            sepc=0x1a64 stval=0x801b7740
usertrap(): unexpected scause 0xd pid=11924
            sepc=0x1a64 stval=0x801c3a90
usertrap(): unexpected scause 0xd pid=11925
            sepc=0x1a64 stval=0x801cfde0
usertrap(): unexpected scause 0xd pid=11926
            sepc=0x1a64 stval=0x801dc130
OK
test MAXVAplus: usertrap(): unexpected scause 0xf pid=11928
            sepc=0x1af4 stval=0x4000000000
usertrap(): unexpected scause 0xf pid=11929
            sepc=0x1af4 stval=0x8000000000
usertrap(): unexpected scause 0xf pid=11930
            sepc=0x1af4 stval=0x10000000000
usertrap(): unexpected scause 0xf pid=11931
            sepc=0x1af4 stval=0x20000000000
usertrap(): unexpected scause 0xf pid=11932
            sepc=0x1af4 stval=0x40000000000
usertrap(): unexpected scause 0xf pid=11933
            sepc=0x1af4 stval=0x80000000000
usertrap(): unexpected scause 0xf pid=11934
            sepc=0x1af4 stval=0x100000000000
usertrap(): unexpected scause 0xf pid=11935
            sepc=0x1af4 stval=0x200000000000
usertrap(): unexpected scause 0xf pid=11936
            sepc=0x1af4 stval=0x400000000000
usertrap(): unexpected scause 0xf pid=11937
            sepc=0x1af4 stval=0x800000000000
usertrap(): unexpected scause 0xf pid=11938
            sepc=0x1af4 stval=0x1000000000000
usertrap(): unexpected scause 0xf pid=11939
            sepc=0x1af4 stval=0x2000000000000
usertrap(): unexpected scause 0xf pid=11940
            sepc=0x1af4 stval=0x4000000000000
usertrap(): unexpected scause 0xf pid=11941
            sepc=0x1af4 stval=0x8000000000000
usertrap(): unexpected scause 0xf pid=11942
            sepc=0x1af4 stval=0x10000000000000
usertrap(): unexpected scause 0xf pid=11943
            sepc=0x1af4 stval=0x20000000000000
usertrap(): unexpected scause 0xf pid=11944
            sepc=0x1af4 stval=0x40000000000000
usertrap(): unexpected scause 0xf pid=11945
            sepc=0x1af4 stval=0x80000000000000
usertrap(): unexpected scause 0xf pid=11946
            sepc=0x1af4 stval=0x100000000000000
usertrap(): unexpected scause 0xf pid=11947
            sepc=0x1af4 stval=0x200000000000000
usertrap(): unexpected scause 0xf pid=11948
            sepc=0x1af4 stval=0x400000000000000
usertrap(): unexpected scause 0xf pid=11949
            sepc=0x1af4 stval=0x800000000000000
usertrap(): unexpected scause 0xf pid=11950
            sepc=0x1af4 stval=0x1000000000000000
usertrap(): unexpected scause 0xf pid=11951
            sepc=0x1af4 stval=0x2000000000000000
usertrap(): unexpected scause 0xf pid=11952
            sepc=0x1af4 stval=0x4000000000000000
usertrap(): unexpected scause 0xf pid=11953
            sepc=0x1af4 stval=0x8000000000000000
OK
test sbrkfail: OK
test sbrkarg: OK
test validatetest: OK
test bsstest: OK
test bigargtest: OK
test argptest: OK
test stacktest: usertrap(): unexpected scause 0xd pid=11973
            sepc=0x1b48 stval=0x11e80
OK
test nowrite: usertrap(): unexpected scause 0xf pid=11975
            sepc=0x1bec stval=0x0
usertrap(): unexpected scause 0xf pid=11976
            sepc=0x1bec stval=0x80000000
usertrap(): unexpected scause 0xf pid=11977
            sepc=0x1bec stval=0x3fffffe000
usertrap(): unexpected scause 0xf pid=11978
            sepc=0x1bec stval=0x3ffffff000
usertrap(): unexpected scause 0xf pid=11979
            sepc=0x1bec stval=0x4000000000
usertrap(): unexpected scause 0xf pid=11980
            sepc=0x1bec stval=0xffffffffffffffff
OK
test pgbug: OK
test sbrkbugs: usertrap(): unexpected scause 0xc pid=11983
            sepc=0x5500 stval=0x5500
usertrap(): unexpected scause 0xc pid=11984
            sepc=0x5500 stval=0x5500
usertrap(): unexpected scause 0xd pid=11985
            sepc=0x544c stval=0x12e98
OK
test sbrklast: OK
test sbrk8000: OK
test badarg: OK
test lazy_alloc: OK
test lazy_unmap: usertrap(): unexpected scause 0xf pid=11991
            sepc=0x4832 stval=0x14000
usertrap(): unexpected scause 0xf pid=11992
            sepc=0x4832 stval=0x1014000
usertrap(): unexpected scause 0xf pid=11993
            sepc=0x4832 stval=0x2014000
usertrap(): unexpected scause 0xf pid=11994
            sepc=0x4832 stval=0x3014000
usertrap(): unexpected scause 0xf pid=11995
            sepc=0x4832 stval=0x4014000
usertrap(): unexpected scause 0xf pid=11996
            sepc=0x4832 stval=0x5014000
usertrap(): unexpected scause 0xf pid=11997
            sepc=0x4832 stval=0x6014000
usertrap(): unexpected scause 0xf pid=11998
            sepc=0x4832 stval=0x7014000
usertrap(): unexpected scause 0xf pid=11999
            sepc=0x4832 stval=0x8014000
usertrap(): unexpected scause 0xf pid=12000
            sepc=0x4832 stval=0x9014000
usertrap(): unexpected scause 0xf pid=12001
            sepc=0x4832 stval=0xa014000
usertrap(): unexpected scause 0xf pid=12002
            sepc=0x4832 stval=0xb014000
usertrap(): unexpected scause 0xf pid=12003
            sepc=0x4832 stval=0xc014000
usertrap(): unexpected scause 0xf pid=12004
            sepc=0x4832 stval=0xd014000
usertrap(): unexpected scause 0xf pid=12005
            sepc=0x4832 stval=0xe014000
usertrap(): unexpected scause 0xf pid=12006
            sepc=0x4832 stval=0xf014000
usertrap(): unexpected scause 0xf pid=12007
            sepc=0x4832 stval=0x10014000
usertrap(): unexpected scause 0xf pid=12008
            sepc=0x4832 stval=0x11014000
usertrap(): unexpected scause 0xf pid=12009
            sepc=0x4832 stval=0x12014000
usertrap(): unexpected scause 0xf pid=12010
            sepc=0x4832 stval=0x13014000
usertrap(): unexpected scause 0xf pid=12011
            sepc=0x4832 stval=0x14014000
usertrap(): unexpected scause 0xf pid=12012
            sepc=0x4832 stval=0x15014000
usertrap(): unexpected scause 0xf pid=12013
            sepc=0x4832 stval=0x16014000
usertrap(): unexpected scause 0xf pid=12014
            sepc=0x4832 stval=0x17014000
usertrap(): unexpected scause 0xf pid=12015
            sepc=0x4832 stval=0x18014000
usertrap(): unexpected scause 0xf pid=12016
            sepc=0x4832 stval=0x19014000
usertrap(): unexpected scause 0xf pid=12017
            sepc=0x4832 stval=0x1a014000
usertrap(): unexpected scause 0xf pid=12018
            sepc=0x4832 stval=0x1b014000
usertrap(): unexpected scause 0xf pid=12019
            sepc=0x4832 stval=0x1c014000
usertrap(): unexpected scause 0xf pid=12020
            sepc=0x4832 stval=0x1d014000
usertrap(): unexpected scause 0xf pid=12021
            sepc=0x4832 stval=0x1e014000
usertrap(): unexpected scause 0xf pid=12022
            sepc=0x4832 stval=0x1f014000
usertrap(): unexpected scause 0xf pid=12023
            sepc=0x4832 stval=0x20014000
usertrap(): unexpected scause 0xf pid=12024
            sepc=0x4832 stval=0x21014000
usertrap(): unexpected scause 0xf pid=12025
            sepc=0x4832 stval=0x22014000
usertrap(): unexpected scause 0xf pid=12026
            sepc=0x4832 stval=0x23014000
usertrap(): unexpected scause 0xf pid=12027
            sepc=0x4832 stval=0x24014000
usertrap(): unexpected scause 0xf pid=12028
            sepc=0x4832 stval=0x25014000
usertrap(): unexpected scause 0xf pid=12029
            sepc=0x4832 stval=0x26014000
usertrap(): unexpected scause 0xf pid=12030
            sepc=0x4832 stval=0x27014000
usertrap(): unexpected scause 0xf pid=12031
            sepc=0x4832 stval=0x28014000
usertrap(): unexpected scause 0xf pid=12032
            sepc=0x4832 stval=0x29014000
usertrap(): unexpected scause 0xf pid=12033
            sepc=0x4832 stval=0x2a014000
usertrap(): unexpected scause 0xf pid=12034
            sepc=0x4832 stval=0x2b014000
usertrap(): unexpected scause 0xf pid=12035
            sepc=0x4832 stval=0x2c014000
usertrap(): unexpected scause 0xf pid=12036
            sepc=0x4832 stval=0x2d014000
usertrap(): unexpected scause 0xf pid=12037
            sepc=0x4832 stval=0x2e014000
usertrap(): unexpected scause 0xf pid=12038
            sepc=0x4832 stval=0x2f014000
usertrap(): unexpected scause 0xf pid=12039
            sepc=0x4832 stval=0x30014000
usertrap(): unexpected scause 0xf pid=12040
            sepc=0x4832 stval=0x31014000
usertrap(): unexpected scause 0xf pid=12041
            sepc=0x4832 stval=0x32014000
usertrap(): unexpected scause 0xf pid=12042
            sepc=0x4832 stval=0x33014000
usertrap(): unexpected scause 0xf pid=12043
            sepc=0x4832 stval=0x34014000
usertrap(): unexpected scause 0xf pid=12044
            sepc=0x4832 stval=0x35014000
usertrap(): unexpected scause 0xf pid=12045
            sepc=0x4832 stval=0x36014000
usertrap(): unexpected scause 0xf pid=12046
            sepc=0x4832 stval=0x37014000
usertrap(): unexpected scause 0xf pid=12047
            sepc=0x4832 stval=0x38014000
usertrap(): unexpected scause 0xf pid=12048
            sepc=0x4832 stval=0x39014000
usertrap(): unexpected scause 0xf pid=12049
            sepc=0x4832 stval=0x3a014000
usertrap(): unexpected scause 0xf pid=12050
            sepc=0x4832 stval=0x3b014000
usertrap(): unexpected scause 0xf pid=12051
            sepc=0x4832 stval=0x3c014000
usertrap(): unexpected scause 0xf pid=12052
            sepc=0x4832 stval=0x3d014000
usertrap(): unexpected scause 0xf pid=12053
            sepc=0x4832 stval=0x3e014000
usertrap(): unexpected scause 0xf pid=12054
            sepc=0x4832 stval=0x3f014000
OK
test lazy_copy: OK
test lazy_copyinstr: OK
test lazy_sbrk: OK
test partial_write: OK
test unlinkcwd: OK
ALL TESTS PASSED
```

## Reproduction and raw evidence

Capture a new clean build and CPUS=4 test session, then render its evidence:

```sh
python3 evaluate/week-8-task-2-member-b-candidate-tests.py --overwrite
python3 evaluate/week-8-task-2-member-b-candidate-evaluation.py
```

The capture command replaces this task's existing raw results and logs. Run only the second command to redraw the current recorded results without rebuilding or executing kernel tests.

- Structured measurements: [/home/trananhduc_20233337/HDH/OS-Project/evaluate/week-8-task-2-member-b-candidate-results.json](<week-8-task-2-member-b-candidate-results.json>)
- QEMU transcript: [week-8-task-2-member-b-candidate-qemu.log](<week-8-task-2-member-b-candidate-qemu.log>)
- Build transcript: [week-8-task-2-member-b-candidate-build.log](<week-8-task-2-member-b-candidate-build.log>)
- Candidate source patch: [week-8-task-2-member-b-candidate-source.patch](<week-8-task-2-member-b-candidate-source.patch>)
- Gate table: [week-8-task-2-member-b-candidate-gates.csv](week-8-task-2-member-b-candidate-gates.csv)
- killrace table: [week-8-task-2-member-b-candidate-killrace.csv](week-8-task-2-member-b-candidate-killrace.csv)

This renderer reads recorded measurements and never substitutes sample results. Re-rendering does not rerun the kernel tests.
