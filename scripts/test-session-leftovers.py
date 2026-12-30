"""Offline tests for scripts/session-leftovers, on synthetic and isolated data.

Synthetic cases put fake `ps`, `ss`, `lsof`, `uname` and `xcrun` first on PATH,
so no result depends on the real processes of the machine. The live case spawns
its own processes and its own listening socket, shows the real `ps` only those
processes, and checks that the script lists them, exits non-zero and leaves
every process, socket and file untouched. Run: python3 -B scripts/test-session-leftovers.py
"""

import ast
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "session-leftovers"
REAL_PS = shutil.which("ps")
FAILURES = []

PS_SHIM = """
import json, re, subprocess, sys
config = json.load(open({tmp!r} + "/psshim.json"))
if not config["pids"]:
    sys.exit(0)
out = subprocess.run([{real!r}, "-p", config["pids"], "-ww", "-o", "pid=", "-o", "ppid=", "-o", "etime=",
                      "-o", "tty=", "-o", "args="], stdout=subprocess.PIPE, universal_newlines=True).stdout
for line in out.splitlines():
    match = re.match(r"^(\\s*(\\d+)\\s+\\d+\\s+\\S+\\s+\\S+\\s+)(.*)$", line)
    if match and match.group(2) in config["present"]:
        line = match.group(1) + config["present"][match.group(2)]
    print(line)
"""


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def load_module():
    loader = importlib.machinery.SourceFileLoader("session_leftovers", str(SCRIPT))
    spec = importlib.util.spec_from_loader("session_leftovers", loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def shim(directory, name, body):
    path = Path(directory) / name
    path.write_text("#!/bin/sh\n" + body)
    path.chmod(0o755)


class Sandbox:
    """A temp dir with a main repo, a linked worktree and fake system tools."""

    def __init__(self):
        self.tmp = Path(os.path.realpath(tempfile.mkdtemp(prefix="leftovers-test-")))
        self.bin = self.tmp / "shims"
        self.bin.mkdir()
        self.main = self.tmp / "main"
        self.other = self.tmp / "wt-other"
        self.git("init", "-q", str(self.main), cwd=self.tmp)
        self.git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false",
                 "commit", "-q", "--allow-empty", "-m", "init", cwd=self.main)
        self.git("worktree", "add", "-q", "-b", "other", str(self.other), cwd=self.main)
        self.files = {}
        self.set_system("", "", "linux", "", live_pids=None)

    def git(self, *args, cwd):
        env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
        subprocess.run(["git", *args], cwd=cwd, env=env, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def set_system(self, ps, listeners, uname, simulators, live_pids, present=None):
        """Write fixtures. live_pids is None for synthetic ps, else a PID list for the real ps.

        `present` maps a live PID to the command line the fake ps shows for it. The
        process, its PID and its start time stay real; only the displayed command
        line is replaced, because macOS rewrites argv[0] of a framework Python to
        its own app path, so a Python fake cannot keep a chosen process name there.
        """
        for name, text in (("ps", ps), ("listeners", listeners), ("simulators", simulators)):
            (self.tmp / f"{name}.txt").write_text(text)
        (self.tmp / "xcrun.log").unlink(missing_ok=True)
        if live_pids is None:
            shim(self.bin, "ps", f'cat "{self.tmp}/ps.txt"\n')
            shim(self.bin, "ss", f'cat "{self.tmp}/listeners.txt"\n')
            shim(self.bin, "lsof", f'cat "{self.tmp}/listeners.txt"\n')
        else:
            pids = ",".join(map(str, live_pids))
            (self.tmp / "psshim.json").write_text(json.dumps({"pids": pids, "present": {str(k): v for k, v in (present or {}).items()}}))
            (self.tmp / "psshim.py").write_text(PS_SHIM.format(tmp=str(self.tmp), real=REAL_PS))
            shim(self.bin, "ps", f'exec "{sys.executable}" "{self.tmp}/psshim.py"\n')
            for name in ("ss", "lsof"):
                (self.bin / name).unlink(missing_ok=True)
        shim(self.bin, "uname", f"echo {uname}\n")
        shim(self.bin, "xcrun", f'echo called >> "{self.tmp}/xcrun.log"\ncat "{self.tmp}/simulators.txt"\n')

    def run(self, *args, cwd=None, expect=None):
        env = {**os.environ, "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}"}
        result = subprocess.run(
            [sys.executable, "-B", str(SCRIPT), *args],
            cwd=cwd or self.main, env=env, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        )
        text = result.stdout.decode()
        if expect is not None:
            require(result.returncode == expect, f"exit {result.returncode}, expected {expect}:\n{text}")
        return result.returncode, text

    def snapshot(self):
        state = {}
        for path in sorted(self.tmp.rglob("*")):
            if path.is_file() and not path.is_symlink() and "shims" not in path.parts \
                    and path != self.tmp / "xcrun.log":  # written by the fake xcrun, not by the script
                info = path.stat()
                state[str(path)] = (info.st_size, info.st_mtime_ns, path.read_bytes())
        return state

    def cleanup(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


def ps_line(pid, ppid, etime, args, tty="?"):
    return f"{pid:>7} {ppid:>7} {etime:>11} {tty:<8} {args}\n"


def utc(epoch):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(epoch))


def write_manifest(worktree, *entries):
    path = Path(worktree) / ".agents" / "run-manifest"
    path.parent.mkdir(exist_ok=True)
    path.write_text("".join(json.dumps(entry) + "\n" for entry in entries))
    return path


def entry(pid, start, command, worktree, purpose="test fixture", **extra):
    return {"pid": pid, "start": start, "command": command, "worktree": str(worktree), "purpose": purpose, **extra}


def with_sandbox(function):
    def wrapper():
        box = Sandbox()
        try:
            function(box)
        finally:
            box.cleanup()
    wrapper.__name__ = function.__name__
    return wrapper


@with_sandbox
def test_clean_linux_skips_simulators(box):
    code, out = box.run(expect=0)
    require("findings=0" in out and "SKIP simulators" in out, out)
    require(not (box.tmp / "xcrun.log").exists(), "xcrun was called on Linux")


@with_sandbox
def test_clean_macos(box):
    box.set_system("", "", "Darwin", "== Devices ==\n-- iOS 17.0 --\n", None)
    box.run(expect=0)
    require((box.tmp / "xcrun.log").exists(), "xcrun was not used on macOS")


@with_sandbox
def test_macos_lists_everything(box):
    ps = (
        ps_line(500, 1, "10:30:00", "/opt/dev/bin/opencode --auto")
        + ps_line(501, 1, "05:00", "/sdk/emulator/emulator -avd Pixel_Fixture")
        + ps_line(502, 1, "05:00", "node /app/node_modules/metro/src/cli.js start")
        + ps_line(503, 502, "05:00", "node /app/node_modules/jest-worker/build/processChild.js")
    )
    sims = "== Devices ==\n-- iOS 17.0 --\n    Fixture Phone (11111111-2222-3333-4444-555555555555) (Booted)\n"
    box.set_system(ps, "p4242\ncnode\nn*:8081\np9\ncother\nn*:9999\n", "Darwin", sims, None)
    _, out = box.run("--ports", "8081", expect=1)
    for needle in ("category=opencode-idle pid=500", "category=emulator pid=501", "category=bundler pid=502",
                   "category=bundler pid=503", "category=port port=8081 pid=4242", "category=simulator kind=device"):
        require(needle in out, f"missing {needle!r}:\n{out}")
    require("9999" not in out.split("RESULT")[0].split("ports=")[1].split()[0], "unexpected port selected")
    require("port=9999" not in out, "a port outside --ports was listed")


@with_sandbox
def test_idle_threshold(box):
    ps = (
        ps_line(601, 1, "03:59:00", "/opt/dev/bin/opencode")
        + ps_line(602, 1, "59:30", "/opt/dev/bin/opencode")
        + ps_line(603, 1, "04:00:30", "/opt/dev/bin/opencode")
        + ps_line(604, 1, "2-01:00:00", "/opt/dev/bin/opencode")
    )
    box.set_system(ps, "", "Linux", "", None)
    _, out = box.run(expect=1)
    require("category=opencode-idle pid=603" in out and "category=opencode-idle pid=604" in out, out)
    require("pid=601" not in out and "pid=602" not in out, out)
    _, out = box.run("--idle-hours", "1", expect=1)
    require("pid=601" in out and "pid=602" not in out, out)


@with_sandbox
def test_active_session_is_left_out_but_real_leftovers_are_not(box):
    me = os.getpid()
    ps = (
        ps_line(me, 900003, "20:00:00", "/opt/dev/bin/opencode --auto")
        + ps_line(900003, 1, "21:00:00", "/opt/dev/bin/opencode")
        + ps_line(900001, 1, f"20:00:00", f"/opt/dev/bin/opencode {box.main}")
        + ps_line(900002, 1, "20:00:00", "/opt/dev/bin/opencode")
    )
    box.set_system(ps, "", "Linux", "", None)
    _, out = box.run("--ignore-pid", "900002", expect=1)
    require("pid=900001" in out, "a leftover in the same worktree was hidden:\n" + out)
    for hidden in (str(me), "pid=900003", "pid=900002"):
        require(f"opencode-idle {hidden}" not in out and f"category=opencode-idle pid={hidden.split('=')[-1]}" not in out, f"{hidden} was reported:\n{out}")


@with_sandbox
def test_opencode_launched_through_node_or_bun(box):
    ps = (
        ps_line(1101, 1, "10:00:00", "node /opt/x/bin/opencode run")
        + ps_line(1102, 1, "10:00:00", "/usr/bin/node --no-warnings /opt/x/bin/opencode2 --auto")
        + ps_line(1103, 1, "10:00:00", "bun /opt/x/opencode --auto")
        + ps_line(1104, 1, "10:00:00", "node /app/server.js --dir /repo/opencode")
        + ps_line(1105, 1, "10:00:00", "python3 /app/opencode-notes.py")
        + ps_line(1106, 1, "10:00:00", "node opencode")
        + ps_line(1107, 1, "10:00:00", "bun run /opt/x/opencode --auto")
        + ps_line(1108, 1, "10:00:00", "node /opt/x/opencode.js serve")
        + ps_line(1109, 1, "10:00:00", "node --no-warnings opencode.mjs")
        + ps_line(1110, 1, "10:00:00", "node opencode-notes.js")
        + ps_line(1111, 1, "10:00:00", "node /opt/x/opencode/bin/main.js")
        + ps_line(1112, 1, "10:00:00", "bun run build opencode")
    )
    box.set_system(ps, "", "Linux", "", None)
    _, out = box.run(expect=1)
    for pid in (1101, 1102, 1103, 1106, 1107, 1108, 1109):
        require(f"category=opencode-idle pid={pid}" in out, f"{pid} not matched:\n{out}")
    for pid in (1104, 1105, 1110, 1111, 1112):
        require(f"pid={pid} " not in out, f"{pid} must not match:\n{out}")


@with_sandbox
def test_other_worktrees_are_only_listed(box):
    gone = box.tmp / "wt-gone"
    box.git("worktree", "add", "-q", "-b", "gone", str(gone), cwd=box.main)
    shutil.rmtree(gone)
    ps = (
        ps_line(701, 1, "01:00", f"node {box.other}/node_modules/.bin/vite")
        + ps_line(702, 1, "01:00", f"python3 {gone}/app/server.py")
        + ps_line(703, 1, "01:00", f"python3 {box.main}/tools/own.py")
        + ps_line(704, 1, "01:00", f"python3 {box.tmp}/main-extra/x.py")
    )
    box.set_system(ps, "", "Linux", "", None)
    _, out = box.run(expect=1)
    require("category=other-worktree pid=701" in out and "scope=other" in out, out)
    require("category=bundler" in out, "a bundler in another worktree must still be listed:\n" + out)
    require("scope=deleted" in out and "pid=702" in out, out)
    require("pid=703" not in out and "pid=704" not in out, out)


@with_sandbox
def test_manifest_states_and_two_sessions(box):
    now = time.time()
    own_cmd, other_cmd = "node /fixture/own-server.js", "node /fixture/other-server.js"
    ps = (
        ps_line(801, 1, "10:00", own_cmd)
        + ps_line(802, 1, "10:00", other_cmd)
        + ps_line(803, 1, "10:00", "different command now")
    )
    box.set_system(ps, "", "Linux", "", None)
    own = write_manifest(box.main, entry(801, utc(now - 600), own_cmd, box.main, keep=True, purpose="left on purpose"))
    other = write_manifest(
        box.other,
        entry(802, utc(now - 600), other_cmd, box.other),
        entry(803, utc(now - 600), "recorded command", box.other),
        entry(804, utc(now - 600), "node /fixture/dead.js", box.other),
        entry(802, utc(now - 3600), other_cmd, box.other),
    )
    before = (own.read_bytes(), own.stat().st_mtime_ns, other.read_bytes(), other.stat().st_mtime_ns)
    _, out = box.run(expect=1)
    require("scope=current" in out and "pid=801 keep=yes" in out and "state=alive-match" in out, out)
    require("state=pid-reused scope=other" in out and "pid=803" in out, out)
    require("state=gone scope=other" in out and "pid=804" in out, out)
    require(out.count("pid=802") == 2 and "state=pid-reused scope=other file=" in out, "same PID with another start time must be pid-reused:\n" + out)
    require(before == (own.read_bytes(), own.stat().st_mtime_ns, other.read_bytes(), other.stat().st_mtime_ns), "manifests changed")


@with_sandbox
def test_corrupt_manifests_are_reported(box):
    path = box.main / ".agents" / "run-manifest"
    path.parent.mkdir()
    good = '{"pid": 1, "start": "2026-01-01T00:00:00Z", "command": "c", "worktree": "/w", "purpose": "p"}\n'
    cases = {
        "garbage": b"\xff\xfe\x00not json",
        "bad-json": b"{not json}\n",
        "missing-field": b'{"pid": 1, "start": "2026-01-01T00:00:00Z"}\n',
        "bad-start": good.replace("2026-01-01T00:00:00Z", "yesterday").encode(),
        "bad-pid": good.replace('"pid": 1', '"pid": "1"').encode(),
        "one-bad-line": good.encode() + b"oops\n",
        "relative-worktree": good.replace('"/w"', '"relative/wt"').encode(),
    }
    for name, data in cases.items():
        path.write_bytes(data)
        _, out = box.run(expect=1)
        require("state=corrupt" in out, f"{name}:\n{out}")
        require(path.read_bytes() == data, f"{name}: manifest was modified")
    path.write_bytes(b"")
    box.run(expect=0)
    path.unlink()
    path.mkdir()
    _, out = box.run(expect=1)
    require("state=corrupt" in out, "directory in place of the manifest:\n" + out)
    path.rmdir()
    if hasattr(os, "geteuid") and os.geteuid() != 0:
        path.write_text(good)
        path.chmod(0)
        try:
            _, out = box.run(expect=1)
            require("state=corrupt" in out and "unreadable" in out, out)
        finally:
            path.chmod(0o600)


@with_sandbox
def test_command_lines_do_not_leak_secrets(box):
    secrets = ["SECRETVALUE123", "abcdef999", "hunter2xx", "abc.def.ghi", "pw9pw9", "sk-ABCDEFGHIJKL123", "TOKENXYZ"]
    args = (
        "node /app/node_modules/vite/bin/vite.js --token=SECRETVALUE123 API_KEY=abcdef999 --password hunter2xx "
        "Authorization: Bearer abc.def.ghi https://user:pw9pw9@example.invalid/x sk-ABCDEFGHIJKL123 --api-key TOKENXYZ"
    )
    box.set_system(ps_line(950, 1, "01:00", args), "", "Linux", "", None)
    _, out = box.run(expect=1)
    require("category=bundler pid=950" in out, out)
    for secret in secrets:
        require(secret not in out, f"{secret!r} leaked:\n{out}")


@with_sandbox
def test_errors_exit_two(box):
    outside = box.tmp / "plain"
    outside.mkdir()
    box.run(cwd=outside, expect=2)
    shim(box.bin, "ps", "exit 1\n")
    box.run(expect=2)
    shim(box.bin, "ps", "exit 0\n")
    box.run("--ports", "abc", expect=2)
    box.run("--idle-hours", "-1", expect=2)
    shim(box.bin, "ss", "exit 1\n")
    shim(box.bin, "lsof", "exit 2\n")
    code, out = box.run()
    require(code == 2 and "ERROR ports" in out, out)


def test_helpers():
    module = load_module()
    for text, seconds in (("05:10", 310), ("01:05:10", 3910), ("2-00:00:01", 172801), ("x", None)):
        require(module.parse_etime(text) == seconds, f"etime {text}")
    require("hunter2" not in module.redact("tool --password hunter2"), "redact")


def test_script_is_read_only_by_construction():
    tree = ast.parse(SCRIPT.read_text())
    banned_attrs = {"kill", "killpg", "terminate", "send_signal", "unlink", "remove", "rmdir", "rename", "replace",
                    "write", "writelines", "truncate", "chmod", "chown", "utime", "mkdir", "makedirs", "symlink",
                    "link", "rmtree", "touch", "write_text", "write_bytes"}
    allowed_tools = {"ps", "uname", "git", "ss", "lsof", "xcrun"}
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [alias.name for alias in node.names] + [getattr(node, "module", None) or ""]
            require(not {"signal", "shutil", "ctypes"} & set(names), "forbidden import")
        if isinstance(node, ast.Attribute):
            require(node.attr not in banned_attrs, f"forbidden attribute .{node.attr}")
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id == "open":
                mode = node.args[1].value if len(node.args) > 1 and isinstance(node.args[1], ast.Constant) else "r"
                require(mode == "rb", f"open() with mode {mode!r}")
            if node.func.id == "run" and node.args and isinstance(node.args[0], ast.List):
                first = node.args[0].elts[0]
                require(isinstance(first, ast.Constant) and first.value in allowed_tools, "unexpected command")
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            require(node.value not in {"kill", "pkill", "killall", "rm", "-9", "-TERM"}, "kill-like constant")


def test_live_processes_are_listed_and_left_alone():
    box = Sandbox()
    children, sock = [], None
    try:
        fake = box.tmp / "fakebin"  # only names the displayed command lines
        hold = [sys.executable, "-c", "import time; time.sleep(300)"]
        opencode, reused = subprocess.Popen(hold), subprocess.Popen(hold)
        present = {opencode.pid: f"{fake}/opencode 300", reused.pid: f"{fake}/reused 300"}
        dead = subprocess.Popen([sys.executable, "-c", "pass"])
        dead.wait()
        children = [opencode, reused]
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        sock.listen(1)
        port = sock.getsockname()[1]
        time.sleep(1.2)

        module = load_module()

        def recorded(proc):
            etime = subprocess.check_output([REAL_PS, "-o", "etime=", "-p", str(proc.pid)]).decode().strip()
            return utc(time.time() - module.parse_etime(etime)), present[proc.pid]

        start, command = recorded(opencode)
        reused_start, _ = recorded(reused)
        manifest = write_manifest(
            box.other,
            entry(opencode.pid, start, command, box.other),
            entry(reused.pid, reused_start, "an older command that is not this process", box.other),
            entry(dead.pid, start, "sleep 0", box.other),
        )
        box.set_system("", "", "Linux" if sys.platform != "darwin" else "Darwin", "== Devices ==\n", [opencode.pid, reused.pid], present)
        before = box.snapshot()
        require(opencode.poll() is None and reused.poll() is None, "the fake processes are not alive before the check")
        code, out = box.run("--idle-hours", "0", "--ports", str(port), expect=1)
        for needle in (f"category=opencode-idle pid={opencode.pid}", f"category=port port={port}",
                       f"state=alive-match scope=other file={manifest} pid={opencode.pid}",
                       f"state=pid-reused scope=other file={manifest} pid={reused.pid}",
                       f"state=gone scope=other file={manifest} pid={dead.pid}"):
            require(needle in out, f"missing {needle!r}:\n{out}")
        require(opencode.poll() is None and reused.poll() is None, "a listed process was stopped")
        probe = socket.create_connection(("127.0.0.1", port), timeout=3)
        probe.close()
        after = box.snapshot()
        changed = sorted(name for name in before.keys() | after.keys() if before.get(name) != after.get(name))
        require(not changed, f"files changed while the script ran: {changed}")

        manifest.unlink()  # the clean case starts from a state with no leftovers
        box.set_system("", "", "Linux", "", [])
        box.run("--ports", str(port + 1 if port < 65535 else port - 1), expect=0)
    finally:
        for child in children:
            child.kill()
            child.wait()
        if sock:
            sock.close()
        box.cleanup()


TESTS = [
    test_clean_linux_skips_simulators, test_clean_macos, test_macos_lists_everything, test_idle_threshold,
    test_active_session_is_left_out_but_real_leftovers_are_not, test_opencode_launched_through_node_or_bun,
    test_other_worktrees_are_only_listed,
    test_manifest_states_and_two_sessions, test_corrupt_manifests_are_reported,
    test_command_lines_do_not_leak_secrets, test_errors_exit_two, test_helpers,
    test_script_is_read_only_by_construction, test_live_processes_are_listed_and_left_alone,
]


def main():
    for test in TESTS:
        try:
            test()
            print(f"ok   {test.__name__}")
        except Exception as exc:  # report every failing case, then fail once
            FAILURES.append(test.__name__)
            print(f"FAIL {test.__name__}: {exc}")
    print(f"{len(TESTS) - len(FAILURES)}/{len(TESTS)} passed")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
