# Week 7 Benchmark & Timer Tick Resolution Analysis (Member C)

- **Environment:** QEMU `virt`, `CPUS=4`, `COMPUTE_LOAD=4000`, `ARRAY_SIZE=100000`, `Sum = 23630945000000` (verified PASS across all 10 runs / 50 measurements).
- **Artifacts:** `week07_parallel_sum_10runs.csv`, `week07_parallel_sum_raw.log`.

## 1. Summary of 10 Runs (Ticks)

| Config | Min | Median | Max | Mean | Speedup (Median vs 1w) | Efficiency |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Baseline | 23 | 23.00 | 26 | 23.60 | — | — |
| 1 worker | 23 | 23.00 | 25 | 23.30 | 1.00x | 100.0% |
| 2 workers | 11 | 12.00 | 14 | 12.10 | 1.92x | 95.8% |
| 4 workers | 6 | 7.00 | 9 | 7.30 | 3.29x | 82.1% |
| 8 workers | 7 | 7.00 | 8 | 7.10 | 3.29x | 41.1% |

## 2. Timer Tick Resolution & Variance Analysis
1. **Quantization Error ($\pm 1$ tick):** Because `uptime()` measures integer timer interrupts, a start/end phase shift introduces up to $\pm 1$ tick error. At `1w` (~23 ticks), relative quantization error is $\pm 4.3\%$; at `4w` (~7 ticks), relative quantization error reaches $\pm 14.3\%$. This explains why single runs of `4w` vary between `6` ticks (`Min`, ~3.8–4.0x) and `8–9` ticks, while the 10-run `Median` settles cleanly at `7.00` ticks (`3.29x`).
2. **Host Scheduling Jitter:** Occasional spikes across all configs in the same run (e.g., Run 6: `26 / 25 / 14 / 9 / 7`) reflect host OS / QEMU vCPU scheduling jitter rather than kernel thread overhead; using `Median` effectively filters out these outliers.
3. **Hardware Saturation at 8 Workers:** With `P = 4` hardware harts, `8` workers cannot achieve a lower `Min` than `4` workers (`7` vs `6` ticks) and remains capped at `3.29x` median speedup (efficiency drops from `82.1%` to `41.1%`) due to oversubscription and scheduler context-switch overhead.
