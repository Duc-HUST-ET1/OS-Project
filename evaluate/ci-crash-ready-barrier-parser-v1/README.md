# First evaluation parser — preserved evidence

This archive preserves the first twelve-case session and the exact evaluator used.
All twelve host crash commands returned 0 with three OK lines each (36/36 subtests).
The evaluator marked eight cases FAIL only because its raw-guest f5 regex required
an end-of-line after 2000. In those logs QEMU's normal SIGTERM diagnostic was
appended directly to that partial line. Four cases already had a newline and passed.
The original statuses, script, JSON, source patch and logs are unchanged here.

The corrected evaluator accepts only the exact known shutdown diagnostic after
2000, while still rejecting 20000 or arbitrary suffixes. A new twelve-case session
is recorded in the parent evaluate/ directory; these timings are not relabeled.

Markdown links within the archived report resolve against this archive. JSON paths
retain their original repository-relative names; archived files are copied here
under those same basenames, and guest transcripts are in ci-crash-ready-barrier/.

The evaluator copy is an archival snapshot; run the current script in the parent
evaluate/ directory instead.
