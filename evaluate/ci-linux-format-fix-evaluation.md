# Linux CI formatting failure: diagnosis and validation

Date: 11 Dec 2026. Maintainer: Trần Anh Đức — 20233337 (Member B).

This maintenance record covers the GitHub Actions Linux failure at source HEAD
`a8112a2`. It is separate from the Week 8 candidate evaluation: the existing Week
8 logs, tables, and graphs have not been overwritten.

## Observed GitHub failure

Both the [push job 149889471625](https://github.com/Duc-HUST-ET1/OS-Project/actions/runs/48757751422/job/149889471625)
and the [pull request job 149890385413](https://github.com/Duc-HUST-ET1/OS-Project/actions/runs/48758021284/job/149890385413)
installed their dependencies successfully, then failed at
`make fmt && git diff --exit-code`. The runner used clang-format 21.1.6; applying
it produced formatting differences in 24 C/header files. The kernel/image build,
full usertests, and crash recovery steps were skipped after that failure. These
failed jobs therefore provide no runtime test result for that revision.

## Applied fix

- Apply clang-format 21.1.6 to the 24 affected C/header files. Comparing C tokens
  before and after formatting passed for all 24 files.
- Select `clang-format-21` explicitly in CI and as the Makefile default, with a
  `CLANG_FORMAT` override for another executable path.
- Keep `make fmt` for applying formatting and add `make fmt-check` with
  `--dry-run --Werror`. Both targets cover the same existing file set:
  `kernel/*.[ch] user/*.[ch] mkfs/*.c`.
- Retain the kernel/image build, full `usertests`, and filesystem crash recovery
  checks. Run the Linux runtime checks with `CPUS=4`; name the steps and apply a
  30-minute job timeout.

## Local validation

| Check | Status | Evidence |
|---|---|---|
| C token equivalence | PASS | All 24 formatted C/header files retain the same C tokens. |
| Read-only formatting check | PASS | [Formatting log](ci-linux-format-fix-format.log) |
| Clean build of kernel and filesystem image | PASS | 0 compiler/linker warnings; [build log](ci-linux-format-fix-build.log) |
| Full `usertests` on `CPUS=4` | PASS | Includes slow tests; `ALL TESTS PASSED`. [Usertests log](ci-linux-format-fix-usertests.log) |
| Filesystem crash recovery on `CPUS=4` | PASS, 3/3 | Log recovery, `forphan`, and `dorphan`; all three report `OK`. [Crash recovery log](ci-linux-format-fix-crash.log) |

All five recorded command checks returned exit code 0. Source remained unchanged
during this run. The formatted source also matches the complete formatting diff
emitted by the failing GitHub job (`git apply --reverse --check` passed against
that diff).

Tested state: HEAD `a8112a2976c457f848ad9d6de4a3b851de28155a` plus the local
formatting/Makefile changes. Runtime/build-source SHA-256:
`73e8f0252e0a10ebd73626f61866f9ebd8e19423e49f15d73c321eaae1f3c796`.
The source digest covers tracked `kernel/`, `user/`, `mkfs/`, `Makefile` and
`README` inputs. The workflow changes and documentation are reviewed separately.

The original formatting blocker is resolved in this local candidate, and the
previously skipped runtime checks now pass locally. A new commit and push are
still required to confirm the corrected hosted GitHub checks. This record does
not declare the project's final Code Freeze or replace the earlier Week 8
candidate's lifecycle measurements.

## Reproduction and artifacts

Run from the repository root with a clang-format 21 executable:

```bash
python3 evaluate/ci-linux-format-fix-check.py --formatter /path/to/clang-format-21 --overwrite
```

The [validation script](ci-linux-format-fix-check.py) checks token equivalence,
checks formatting, performs a clean build, and runs full usertests followed by
crash recovery tests. It records machine-readable results in
[ci-linux-format-fix-results.json](ci-linux-format-fix-results.json) and saves the
tested source diff in [ci-linux-format-fix-source.patch](ci-linux-format-fix-source.patch).
The `--overwrite` option replaces only artifacts with the
`ci-linux-format-fix` prefix; it does not replace the Week 8 candidate artifacts.
