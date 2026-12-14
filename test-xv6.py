#!/usr/bin/env python3

#
# python script that tests xv6 without having to boot it and type to its shell
#
# ./test-xv6.py usertests  (runs usertests)
# ./test-xv6.py -q usertests (runs the quick tests of usertests)
# ./test-xv6.py crash  (runs the crash tests)
# ./test-xv6.py log (runs the log crash test)

import argparse, os, inspect, re, select, signal, struct, subprocess, sys, time
from pathlib import Path
from subprocess import run

sys.stdout.reconfigure(line_buffering=True)

parser = argparse.ArgumentParser()
parser.add_argument('testrex', help="test name or regular expression")
parser.add_argument("-q", action='store_true', help="usertests quick")
args = parser.parse_args()
LOG_DIR = Path(os.environ.get(
    "XV6_TEST_LOG_DIR",
    "evaluate/ci-crash-recovery/" + time.strftime("%Y%m%d-%H%M%S") + f"-{os.getpid()}"))

class QEMU(object):

    def __init__(self, reset=False, label="qemu"):
        self.label = label
        if reset:
            self.build_xv6()
            self.reset_fs()
        q = ["make", "qemu"]
        self.proc = subprocess.Popen(q, stdin=subprocess.PIPE,
                                      stdout=subprocess.PIPE,
                                      stderr=subprocess.STDOUT,
                                      start_new_session=True)
        os.set_blocking(self.proc.stdout.fileno(), False)
        self.output = ""
        self.outbytes = bytearray()
        self.reported = 0
        self.stopped = False
        # Boot time depends on the runner. Keep the whole boot transcript,
        # including recovery messages, and issue commands only at the shell.
        self.monitor(r'^\$ ', timeout=60)

    def reset_fs(self):
        Path("fs.img").unlink(missing_ok=True)
        run(["make", "fs.img"], check=True)

    def build_xv6(self):
        run(["make", "kernel/kernel"], check=True)

    def save_output(self):
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        path = LOG_DIR / (self.label + ".log")
        path.write_text(self.output)
        print("Guest transcript:", path)
        
    def cmd(self, c):
        if isinstance(c, str):
            c = c.encode('utf-8')
        self.proc.stdin.write(c)
        self.proc.stdin.flush()
        
    def qemu_pid(self):
        ps = run(['ps', '-opid', '--no-headers', '--ppid', str(self.proc.pid)],
                 check=True, stdout=subprocess.PIPE, encoding='utf8')
        kids = [int(line) for line in ps.stdout.splitlines()]
        if len(kids) != 1:
            self.error("expected one QEMU child", kids)
        return kids[0]

    def crash(self, pid=None):
        pid = self.qemu_pid() if pid is None else pid
        print("kill", pid)
        os.kill(pid, signal.SIGKILL)
        # make reaps its QEMU child before it exits. Do not reuse the disk early.
        self.proc.wait(timeout=10)
        self.read()

    def stop(self):
        if self.stopped:
            return
        self.stopped = True
        try:
            os.killpg(self.proc.pid, signal.SIGCONT)
            os.killpg(self.proc.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(self.proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            self.proc.wait(timeout=5)
        self.read()
        self.proc.stdin.close()
        self.proc.stdout.close()

    def read(self):
        while True:
            try:
                buf = os.read(self.proc.stdout.fileno(), 4096)
            except BlockingIOError:
                break
            if len(buf) == 0:  # qemu exited
                break
            self.outbytes.extend(buf)
        self.output = self.outbytes.decode("utf-8", "replace")

    def lines(self):
        return self.output.splitlines()

    def error(self, *regexps):
        print("FAIL: match failed", regexps)
        self.stop()
        self.save_output()
        print("\n".join(self.lines()[-40:]))
        sys.exit(1)

    def match(self, *regexps, exit=True):
        found = False
        for line in self.lines():
            if any(re.match(r, line) for r in regexps):
                print(line)
                found = True
        if not found and exit:
            self.error(*regexps)
        return found

    # Print the lines matching regexp that have arrived since the last
    # call.  A trailing partial line is left for the next call, so that
    # each line is printed once, after all of it has been read.
    def progress(self, regexp):
        end = self.output.rfind("\n") + 1
        if end <= self.reported:
            return
        for line in self.output[self.reported:end].splitlines():
            if re.match(regexp, line):
                print(line)
        self.reported = end

    def monitor(self, *regexps, progress="", timeout):
        deadline = time.monotonic() + timeout
        while True:
            self.read()
            if re.search(r'^panic:', self.output, re.MULTILINE):
                self.error("guest kernel panic", *regexps)
            if progress:
                self.progress(progress)
            if self.match(*regexps, exit=False):
                return
            if self.proc.poll() is not None:
                self.error("QEMU exited before expected output", *regexps)
            timeleft = deadline - time.monotonic()
            if timeleft <= 0:
                self.error(*regexps)
            select.select([self.proc.stdout], [], [], min(0.1, timeleft))

def journal_blocks():
    # xv6 superblock: eight little-endian uints in block 1 (BSIZE=1024).
    # Read only: the test never fabricates a committed transaction.
    with open("fs.img", "rb", buffering=0) as image:
        image.seek(1024)
        magic, size, _, _, nlog, logstart, _, _ = struct.unpack("<8I", image.read(32))
        if magic != 0x10203040 or not 0 < logstart < size or nlog < 2:
            raise RuntimeError("invalid xv6 superblock")
        image.seek(logstart * 1024)
        blocks, = struct.unpack("<I", image.read(4))
        if blocks >= nlog:
            raise RuntimeError("invalid xv6 journal header")
        return blocks


def crash_log(attempt):
    q = QEMU(True, label=f"log-{attempt:02d}-before-crash")
    try:
        q.cmd("logstress --crash f0 f1 f2 f3 f4 f5\n")
        ready_deadline = time.monotonic() + 30
        for phase in ("INITIALIZED", "SYNCED", "READY"):
            q.monitor(rf'^logstress: {phase} workers=6 bytes=2000$',
                      timeout=max(0, ready_deadline - time.monotonic()))
        pid = q.qemu_pid()
        deadline = time.monotonic() + 15
        probes = 0
        while time.monotonic() < deadline:
            os.kill(pid, signal.SIGSTOP)
            # Observe the stopped QEMU leader before reading the journal; the
            # post-kill check below rejects a header cleared by in-flight I/O.
            paused = time.monotonic() + 1
            while not re.search(r'^State:\s+T', Path(f"/proc/{pid}/status").read_text(), re.MULTILINE):
                if time.monotonic() >= paused:
                    q.error("QEMU did not pause for crash checkpoint")
                time.sleep(0.001)
            probes += 1
            blocks = journal_blocks()
            if blocks:
                print(f"Crash checkpoint: committed_blocks={blocks}, paused_probes={probes}")
                q.crash(pid)
                remaining = journal_blocks()
                print(f"Journal after kill: committed_blocks={remaining}")
                return remaining > 0
            os.kill(pid, signal.SIGCONT)
            time.sleep(0.005)
        q.error("no committed journal observed during active writes")
    finally:
        q.stop()
        q.save_output()

def recover_log(attempt):
    q = QEMU(label=f"log-{attempt:02d}-reboot")
    try:
        ok = q.match('^recovering', exit=False)
        if ok:
            q.cmd("ls\n")
            q.monitor(r'^f5\s+2\s+\d+\s+2000\s*$', timeout=30)
        else:
            print("No journal replay observed; boot transcript follows:")
            print(q.output)
        return ok
    finally:
        q.stop()
        q.save_output()

def forphan():
    q = QEMU(True, label="forphan-before-crash")
    try:
        q.cmd("forphan\n")
        q.monitor('wait for kill and reclaim', timeout=30)
        q.crash()
    finally:
        q.stop()
        q.save_output()

def dorphan():
    q = QEMU(True, label="dorphan-before-crash")
    try:
        q.cmd("dorphan\n")
        q.monitor('wait for kill and reclaim', timeout=30)
        q.crash()
    finally:
        q.stop()
        q.save_output()

def recover_orphan(label):
    q = QEMU(label=label + "-reboot")
    try:
        q.monitor('^ireclaim', timeout=30)
    finally:
        q.stop()
        q.save_output()

def test_log():
    print("Test recovery of log")
    for i in range(20):
        checkpoint = crash_log(i + 1)
        ok = checkpoint and recover_log(i + 1)
        if ok:
            print("OK")
            return
        print("log attempt ", i+1)
    print("FAIL")
    sys.exit(1)
    
def test_forphan():
    print("Test recovery of an orphaned file")
    forphan()
    recover_orphan("forphan")
    print("OK")

def test_dorphan():
    print("Test recovery of an orphaned file")
    dorphan()
    recover_orphan("dorphan")
    print("OK")

def test_crash():
    test_log()
    test_forphan()
    test_dorphan()

def test_threadrace():
    q = QEMU(True, label="threadrace")
    try:
        q.cmd("threadrace 100\n")
        q.monitor(r'^threadrace: SUMMARY PASS \(6 checks\)$',
                  progress=r'^threadrace: (BEGIN|PASS|METRICS)', timeout=180)
        if q.match(r'^threadrace: FAIL', exit=False):
            q.error("threadrace reported failure")
    finally:
        q.stop()
        q.save_output()

def test_usertests(test=""):
    timeout = 600
    opt = ""
    if args.q:
        opt = " -q"
        timeout = 300
    elif test != "":
        opt += " " + test
    q = QEMU(True, label="usertests")
    try:
        q.cmd("usertests" + opt + "\n")
        q.monitor('^ALL TESTS PASSED', progress='test', timeout=timeout)
    finally:
        q.stop()
        q.save_output()

def main():
    print(args)
    rex = r'%s' % args.testrex
    funcs = [(obj,name) for name,obj in inspect.getmembers(sys.modules[__name__]) 
                     if (inspect.isfunction(obj) and 
                         name.startswith('test'))]
    none = True
    for (f,n) in funcs:
        if re.search(rex, n):
            none = False
            f()
    if none:
        test_usertests(test=args.testrex)

main()
