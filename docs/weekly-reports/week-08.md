# Week 8 report — Member B

## Goals

- **Task 2 — Trần Anh Đức (20233337):** sửa thứ tự tham số `clone()` trong `clonecheck`, chạy lại test; cập nhật trạng thái cross-review, regression gates và điều kiện freeze trong `PROJECT_PLAN.md`.
- Chạy `joinkillwait`, `killrace` 100/250/500, `lifecyclecheck`, `clonecheck` và `usertests -q` trên cùng candidate `CPUS=4`; chạy thêm `threadtest` và `leaktest` để kiểm tra đầy đủ bộ gate trước freeze.
- Lưu lệnh, output, nhận diện source/image, bảng số liệu và biểu đồ riêng cho task tuần 8 trong `evaluate/`.

## Status

**Phần Member B đã hoàn thành trên candidate local, ngày 11/12/2026.** Toàn bộ 9 lệnh test PASS sau clean build; không có compiler/linker warning. Chưa công bố Code Freeze hay tạo tag phát hành.

### Source code enhanced

- `user/clonecheck.c`: sửa `clone(worker, child_sp, 0)` thành `clone(worker, 0, child_sp)` theo đúng khai báo `clone(fcn, arg, stack)`.
- Worker trả `0x123456789abcdef0ULL` bằng `thread_exit_sys()`; coordinator dùng `join(tid, &retval)` và xác minh cả TID lẫn toàn bộ giá trị 64-bit. Giữ `exit()`/`wait()` như test cũ sẽ vẫn không phù hợp với vòng đời thread dù đã sửa thứ tự tham số.
- Kết quả in rõ phần đã kiểm tra: `clonecheck: PASS (worker ran and exact TID 4 joined, retval=0x123456789ABCDEF0)`.
- Thêm hai script riêng cho tuần 8: [capture test](../../evaluate/week-8-task-2-member-b-candidate-tests.py) và [tạo bảng/biểu đồ](../../evaluate/week-8-task-2-member-b-candidate-evaluation.py). Không dùng lại số liệu tuần 6/7 cho tuần này.

### Cross-review và quyết định xử lý

Đã đối chiếu xác nhận của Member A trong [tài liệu kiến trúc, mục 3.1](../design/memory-management-architecture.md): commit `b7579dd`, merge PR #21 (`c8e6408`). Review đã ghi nhận tương tác `group_lock` → proc lock → addrspace lock trong `kkill`, `wait`/`join` với đường reap/trapframe/refcount và kiểm tra reservation/`exiting` khi commit `exec`. Không có finding chưa xử lý được ghi lại trong phạm vi này. Đã cập nhật trạng thái cũ “A pending” trong phần hiện hành của `PROJECT_PLAN.md`.

Quyết định: giữ implementation kernel đã tích hợp, sửa lỗi ở test caller và kiểm thử lại. Lý do là nguyên nhân `clonecheck` thất bại thuộc thứ tự tham số và thao tác exit/reap của test; kết quả review không chỉ ra thay đổi kernel bổ sung cần thực hiện. `thread_exit` đưa context sang ZOMBIE; tài nguyên worker được thu hồi khi reap qua `freeproc` → `as_release`. Xác nhận kỹ thuật của A không được dùng thay cho quyết định freeze/tag cuối của nhóm.

### Testing results

Candidate: HEAD `6c5f69a0e141fb48c87bcaf1b7a77f5d03f83f00` cộng bản sửa local `user/clonecheck.c`, đã chứa các merge `c8e6408` và `cb94421`. Source SHA-256 là `7f33e7a6c359fb62f2071f6f6a002a5ed33f5967a9a2e787f6b07d367c3ea4c4`, không đổi trong suốt lượt build/test. Patch cùng hash của kernel và image trước kiểm thử được lưu trong [results JSON](../../evaluate/week-8-task-2-member-b-candidate-results.json).

| Lệnh / gate | Kết quả | Nội dung được xác minh |
|---|---|---|
| Clean build | PASS, 0 warning | `make clean`, `make kernel/kernel fs.img CPUS=4`. |
| `clonecheck` | PASS | Worker chạy, join đúng TID, retval đủ 64-bit. |
| `joinkillwait` | PASS, 10/10 vòng | Join/wait/kill đồng thời; wait reap child, join reap đúng thread; kill dừng nhóm có worker. |
| `killrace 100/250/500` | PASS cả 3 mức | Mỗi mức có 2 stress checks: kill/reap và clone/join sau tái sử dụng addrspace. |
| `lifecyclecheck` | PASS, 7/7 | Policy kill/wait/fork/exec, exact-TID join, retval 64-bit, rollback exec và loại trừ clone/exec. |
| `threadtest` | PASS, 3/3 | Retval 42, mutex counter 40.000 và 1.000 chu kỳ tạo/join. Test của C, được B chạy lại để kiểm tra tích hợp. |
| `leaktest` | PASS, 7/7 | Free pages 32.530 → 32.530, `diff=0`. Test của A, được B chạy lại để kiểm tra tích hợp. |
| `usertests -q` | PASS | `ALL TESTS PASSED`. |

**Bảng: Kết quả đánh giá killrace của Member B trên candidate tuần 8, CPUS=4.**

| Số vòng | kill trả 0 | kill bị từ chối | Timer ticks | Kết quả |
|---:|---:|---:|---:|---|
| 100 | 1.466 | 1.798 | 6 | PASS |
| 250 | 2.141 | 4.533 | 13 | PASS |
| 500 | 1.984 | 9.068 | 28 | PASS |

![Biểu đồ killrace tuần 8 — Task 2, Member B, CPUS=4](../../evaluate/week-8-task-2-member-b-candidate-evaluation.svg)

**Phân tích:** đã hoàn thành tổng 850 vòng cấu hình ở ba mức; tất cả assertion của các kịch bản được chạy đều đạt. Kill bị từ chối có thể do PID đã exit/reap, không phải số lần test thất bại. Mỗi mức chỉ có một lượt đo; timer ticks có độ phân giải thô, số lời gọi phụ thuộc scheduling, nên không suy ra speedup hay độ tin cậy thống kê từ ba hàng này. `killrace` chưa đếm số lần đi vào cửa sổ race lookup/tái sử dụng descriptor; kết quả PASS là minh chứng cho workload đã chạy, kết hợp với review thứ tự khóa, không phải chứng minh đã bao phủ mọi interleaving.

Các sản phẩm đánh giá: [báo cáo và output chi tiết](../../evaluate/week-8-task-2-member-b-candidate-evaluation.md), [CSV killrace](../../evaluate/week-8-task-2-member-b-candidate-killrace.csv), [CSV regression gates](../../evaluate/week-8-task-2-member-b-candidate-gates.csv), [build log](../../evaluate/week-8-task-2-member-b-candidate-build.log), [QEMU log](../../evaluate/week-8-task-2-member-b-candidate-qemu.log), [source patch đã test](../../evaluate/week-8-task-2-member-b-candidate-source.patch). Các file này nằm trong `evaluate/` và được phép commit theo `.gitignore` hiện tại.

## Planned work

- Commit/merge bản sửa cùng minh chứng; ghi commit ứng viên cuối vào bảng release của nhóm.
- Sau tích hợp, đối chiếu source với digest/patch đã test; chạy lại suite nếu mã nguồn hay đầu vào build thay đổi.
- Gắn báo cáo, ảnh minh chứng và kịch bản demo với đúng candidate cuối, rồi chốt quyết định freeze/tag. Phần đọc lại code và hoàn thiện báo cáo được thực hiện trong tuần cuối.

Chạy tự động từ thư mục gốc dự án (cần `pexpect` và toolchain đang dùng):

```sh
python3 evaluate/week-8-task-2-member-b-candidate-tests.py --overwrite
python3 evaluate/week-8-task-2-member-b-candidate-evaluation.py
```

Lệnh đầu chạy lại toàn bộ và thay minh chứng tuần 8; lệnh sau chỉ vẽ lại từ JSON đã lưu. Để demo thủ công:

```sh
make qemu CPUS=4
```

Trong shell xv6:

```text
clonecheck
joinkillwait
killrace 100
killrace 250
killrace 500
lifecyclecheck
threadtest
leaktest
usertests -q
```

Thoát QEMU: nhấn `Ctrl+A`, thả ra rồi nhấn `X`.

## Risks

- Bản sửa đang ở working tree; chưa được coi là commit phát hành đã merge hoặc tag freeze cuối.
- Lượt test hiện tại chỉ bảo đảm cho source/image đã ghi nhận. Các thay đổi runtime tiếp theo cần được review và kiểm thử lại.
- Giới hạn thống kê và coverage của `killrace` đã nêu trong phần phân tích; không dùng số rejected/ticks để khẳng định đã loại bỏ mọi race.
