# Kiến trúc Quản lý Bộ nhớ Dùng chung & Kiểm thử Rò rỉ (Member A)

- **Phạm vi:** Shared Address Space (`struct addrspace`), Multi-core `THREAD_TRAPFRAME`, Reference Counting, Lock Ordering và kiểm thử định lượng qua `freepages()`.
- **Thực hiện:** Đỗ Trọng Nam – 20233541 (Member A)
- **Phiên bản:** Pre-Code-Freeze v1.0 (Tuần 7)

---

## 1. Shared Address Space (`struct addrspace`) & Reference Counting

Trong xv6 gốc, mỗi `struct proc` sở hữu riêng một bảng trang (`pagetable_t`) và kích thước bộ nhớ (`sz`). Để hỗ trợ nhiều luồng nhân chia sẻ cùng không gian địa chỉ, quyền sở hữu bộ nhớ được tách ra thành đối tượng độc lập `struct addrspace`:

- **Quản lý vòng đời bằng `as->refcount`:**
  - Khi tiến trình khởi tạo (`allocproc` / `fork` / `exec`), `as->refcount = 1`.
  - Khi tạo luồng mới qua `clone()`, `as_acquire()` tăng `as->refcount++` dưới sự bảo vệ của `as->lock`.
  - Khi một luồng thoát (`kthread_exit()` / `kexit()`) hoặc bị ngắt bởi `kill()`, `as_release()` giảm `as->refcount--`. Chỉ khi `refcount` giảm về `0` (luồng cuối cùng của nhóm rời đi), kernel mới giải phóng bảng trang (`uvmfree`) và toàn bộ trang vật lý Heap/User stack, loại trừ hoàn toàn lỗi double-free hoặc `panic: freewalk: leaf`.
- **An toàn khi `exec()` và `fork()` từ luồng con:**
  - Khi một worker thread (`tf_slot > 0`) gọi `fork()`, `as_copy_for_fork()` sao chép bảng trang sang `child_p->as` mới độc lập mà không làm ảnh hưởng các luồng anh em.
  - Khi `exec()` được phép thực thi (chỉ khi không còn luồng anh em), không gian địa chỉ cũ được giải phóng sạch qua `as_release()` sau khi ảnh mới commit thành công.

---

## 2. Cơ chế `THREAD_TRAPFRAME` đa nhân (16 Slots)

Trên hệ thống đa nhân (`CPUS=4`), các luồng cùng nhóm chia sẻ một `pagetable` nhưng chạy song song trên nhiều hart nên **không thể dùng chung một địa chỉ ảo `TRAPFRAME` cố định**.

- **Phân bổ slot:** Mỗi `struct addrspace` hỗ trợ tối đa `MAX_THREADS_PER_AS = 16` luồng (slot `0` cho main thread, slot `1..15` cho các worker threads), quản lý bằng bitmap/trạng thái slot trong `addrspace`.
- **Ánh xạ địa chỉ ảo (VA):** Mỗi slot `i` được ánh xạ vào một trang trapframe riêng biệt ngay dưới vùng `TRAMPOLINE`, đảm bảo khi luồng `i` rơi vào `uservec`/`userret`, trạng thái thanh ghi được lưu/khôi phục đúng vùng nhớ vật lý của riêng luồng đó.
- **Tái sử dụng & Rollback khi tràn slot:**
  - Khi luồng kết thúc và được `join`/thu hồi, trang trapframe được unmap và trả về `kfree()`, đồng thời giải phóng bit slot để tái sử dụng.
  - Nếu cả 16 slot đã đầy, lời gọi `clone()` thứ 17 trả về `-1` và thực hiện rollback sạch sẽ (không rò rỉ trang vật lý, không kẹt slot, không lệch `refcount`).

---

## 3. Quy tắc Thứ tự Khóa (Lock Ordering Invariant)

Để loại trừ nguy cơ deadlock (AB-BA lock inversion) khi các thao tác `clone()`, `sbrk()`, `exec()`, `exit()` và `kill()` chạy đồng thời trên 4 nhân, hệ thống tuân thủ nghiêm ngặt thứ tự khóa toàn cục:

```text
as->group_lock  --->  p->lock  --->  as->lock
```

### 3.1. Xác nhận Cross-review các điểm giao với `kkill` & đường `reap` (cùng Member B)
- **`kkill` ↔ `addrspace`:** `kkill` lấy `group_lock` → `p->lock` → `as->lock` để revalidate PID/TGID/addrspace rồi mới đánh dấu exiting; khớp hoàn toàn với thứ tự `as->group_lock` → `as->lock` trong `kernel/addrspace.c`, không có nguy cơ AB-BA deadlock hay dùng stale `addrspace`.
- **`kthread_exit` / `wait` / `join` ↔ `trapframe` & `refcount`:** `as_release()` chỉ giải phóng bảng trang khi `as->refcount == 0` (luồng cuối cùng rời đi); trapframe slot của từng worker được unmap và trả về `kfree()` đúng thời điểm thu hồi, không va chạm với `wait_lock` khi `join`/`wait` reap zombie.
- **`exec` commit ↔ `addrspace`:** `exec` kiểm tra lại reservation và cờ `exiting` dưới `group_lock` trước khi commit, đảm bảo giải phóng sạch image/addrspace cũ mà không rò rỉ trang vật lý nếu nhóm bị `kill()` đồng thời.
---

## 4. Kiểm thử Định lượng Bộ nhớ (`freepages()` & `leaktest`)

### 4.1. Syscall `freepages()` (`SYS_freepages = 28`)
- Nối trực tiếp từ `kalloc_countfree()` (`kernel/kalloc.c`) ra user-space qua `sys_freepages()` (`kernel/sysproc.c`), cho phép đo chính xác số trang vật lý trống (4 KB/trang) tại mọi thời điểm.
- **Khử sai số `umalloc`:** Do `umalloc.c` (`morecore`) xin Heap theo khối 64 KB (16 trang) và giữ lại cho đến khi tiến trình thoát, `leaktest` áp dụng hai kỹ thuật:
  1. Đo **steady-state 2 vòng** trong cùng tiến trình (`r1 == r2`, `diff = 0`).
  2. Bọc toàn bộ chuỗi kiểm thử trong `fork()` / `wait()` để xác minh kernel thu hồi trọn vẹn 100% trang vật lý sau khi tiến trình con kết thúc (`before == after`, `diff = 0`).

### 4.2. Ma trận 7 bài kiểm thử trong `user/leaktest.c` (`CPUS=4`)

| Bài test | Kịch bản kiểm thử | Mục tiêu xác minh | Kết quả |
| :--- | :--- | :--- | :--- |
| **Test 1** | 1.000 chu kỳ `clone`/`join` liên tiếp | Tái sử dụng 15 trapframe slots, không tràn/rò rỉ slot | PASS |
| **Test 2** | 50 đợt × 8 luồng (400 luồng song song) | Đồng bộ `as->refcount` và `as->lock` đa luồng | PASS |
| **Test 3** | Cấp phát & thu hồi Heap (`sbrk +/-`) liên tục | An toàn bảng trang dùng chung, không `panic: freewalk: leaf` | PASS |
| **Test 4** | 20 chu kỳ worker (`tf_slot > 0`) gọi `fork` + `exec` | Cô lập `child_p->as`, bảo toàn trang vật lý khi worker `exec` | PASS |
| **Test 5** | 15 workers + 3 luồng vượt ngưỡng (tràn 16 slots) | Rollback sạch khi `clone()` thất bại (`r1 = r2`, `diff = 0`) | PASS |
| **Test 6** | 10 đợt × 8 luồng (80 luồng) `sbrk(4096)` + `exit` đồng thời | Tranh chấp cao trên `as->lock`, lazy allocation & `refcount--` (`diff = 0`) | PASS |
| **Test 7** | 15 chu kỳ `group kill()` lên nhóm 6 luồng đang ghi Heap | `as_release()` thu hồi đúng 1 lần khi bị ngắt giữa chừng (`diff = 0`) | PASS |

### 4.3. Kết quả nghiệm thu Pre-Code-Freeze (`CPUS=4`, commit `4d9d57d`)
- Biên dịch sạch (`make clean && make`): **0 C compiler warnings**.
- `leaktest`: **PASS 7/7** (`Free pages: before = 32530, after = 32530, diff = 0`).
- Kiểm thử tích hợp & hồi quy: `joinkillwait` PASS, `killrace 250` PASS, `usertests -q` đạt `ALL TESTS PASSED`.
