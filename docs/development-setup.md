# Development setup

This document records the project environment and the required setup for building and testing xv6-riscv with the kernel-thread project.

## Supported host environment

The project is intended for a Unix-like development environment, typically:

- Linux (Ubuntu, Debian, or similar)
- macOS with a compatible RISC-V toolchain and QEMU setup
- A machine with at least 8 GB RAM for repeated build/test cycles

## Required toolchain

Install the RISC-V GNU toolchain and ensure the compiler tools are on `PATH`.

Typical prefixes are:

- `riscv64-unknown-elf-`
- `riscv64-linux-gnu-`
- `riscv64-unknown-linux-gnu-`

Check availability with:

```bash
which riscv64-unknown-elf-gcc
which qemu-system-riscv64
```

The upstream xv6 Makefile auto-detects one of the supported tool prefixes.

## QEMU requirements

The project expects QEMU to support RISC-V virtual machines, specifically `qemu-system-riscv64`.

Minimum supported version:

- QEMU 7.2 or newer

Check:

```bash
qemu-system-riscv64 --version
```

## Build commands

From the repository root:

```bash
git status
make clean
make qemu CPUS=1
```

For multiprocessing tests:

```bash
make qemu CPUS=4
```

## C source formatting

Use **clang-format 21** to match the Linux CI formatter and the options in
`.clang-format`. On Ubuntu 26.04, install it with
`sudo apt-get install clang-format-21`.

```bash
make fmt        # Apply formatting to kernel, user, and mkfs C sources/headers.
make fmt-check  # Check the same files without changing them; fail on differences.
```

Both targets default to `clang-format-21`. If the version 21 executable has a
different name or location, override `CLANG_FORMAT`, for example:

```bash
make fmt-check CLANG_FORMAT=/path/to/clang-format-21
```

Run `make fmt-check` before pushing. CI runs this check before building and
executing the full usertests and filesystem crash recovery tests on `CPUS=4`.

## Filesystem crash recovery checks

```bash
CPUS=4 ./test-xv6.py crash
CPUS=4 ./test-xv6.py usertests
```

The harness waits for the actual xv6 shell before issuing commands. For log
recovery it runs `logstress --crash`. After their initial write, all six workers
wait on a START pipe so the parent can sync without continuous writers. The
parent reports INITIALIZED, SYNCED, and READY as it collects acknowledgements,
finishes sync, and releases the workers. All three phases share a 30-second
startup deadline. The harness then pauses QEMU to observe a nonempty committed journal
before killing it. The reboot must report journal replay and list `f5` with the
expected size of 2,000 bytes. The orphan-file and orphan-directory tests must
also report inode reclamation. The host reads the journal without modifying it.

The `--crash` workload repeatedly overwrites six 2,000-byte files so the stress
continues without exhausting the image. The ordinary `logstress file...` mode
still performs the finite append workload. The write buffer is sized to match
the actual 2,000-byte writes.

Guest boot/workload/recovery transcripts are saved in
`evaluate/ci-crash-recovery/<run-id>/`. Set `XV6_TEST_LOG_DIR` to choose a run's
directory. Errors also print the recent guest output in the CI job log. QEMU is
terminated and awaited before the next image reset.

To repeat the startup-barrier fix under normal startup, a controlled four-second
QEMU startup delay, `CPUS=1`, and four guest CPUs sharing one host CPU, then
generate its table and chart:

```bash
python3 evaluate/ci-crash-ready-barrier-evaluation.py --run --overwrite
```

The earlier `ci-crash-recovery-evaluation.*` files retain the original nine-run
measurements. They predate the startup barrier and did not expose the later CI
READY timeout; use `ci-crash-ready-barrier-*` for the new candidate.

Run one test process at a time against this repository's `fs.img`. Repetition
confirms the recorded smoke checks; it does not validate the newest unique file
contents or every possible power-loss point.

## Common troubleshooting

### Toolchain not found

If `make` reports that it cannot find a RISC-V compiler or binutils, install the toolchain and add it to your `PATH`.

### QEMU version too old

If `make` exits with a version check failure, install a newer QEMU release or point the environment to the correct binary.

### Build fails after project changes

- Check whether the modification touched upstream build files.
- Confirm the repository remains based on the upstream `riscv` branch.
- Run `git status` and review uncommitted changes before editing.

### Serial output not visible

The default xv6 qemu target is `-nographic`, which is appropriate for serial debugging.

## CI limitation note

A GitHub Actions workflow may install the toolchain and QEMU automatically, but it must be validated in the actual CI environment. If the runner does not provide QEMU or the RISC-V toolchain, the workflow should document that limitation rather than claim the tests pass.

## Initial project environment status

At the time of initialization, the repository is a clean upstream checkout aside from local modifications already present in the working tree. No project-specific kernel or user implementation should be applied until the design review is complete.
