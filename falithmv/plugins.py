# -*- coding: utf-8 -*-
"""Which algorithm files may run, and how.

    built-in    the files listed in BUILT_IN; part of this project
    trusted     an external file its operator has read and approved; runs inside the bot with everything the bot can do
    sandboxed   an external file approved for the sandbox; never imported by the bot, see ``Sandbox``
    (nothing)   any other file: reported, not executed

An approval names the SHA-256 of the file, so a changed file needs a new approval. Restrictions inside one Python
process are not a security boundary and this module does not pretend they are: a *trusted* algorithm can read
everything. For code nobody has reviewed there is only the sandbox, and without a working one it stays off.
"""
import ast
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from .base import BaseAlgorithm, Result
from .files import write_private

BUILT_IN = frozenset(f"algorithm_{x}.py" for x in (
    "001_identity 002_social 003_datetime 004_weather 005_math 006_memory 007_web_research 008_learner 009_emotion 010_recommend 011_chitchat 012_clarify "
    "013_privacy_guard 014_user_memory 015_user_recall 016_group_info 017_group_insight 018_conversation 019_verification 020_onboarding 021_limits "
    "022_projects 023_member_profile 024_servers 025_context 026_recollection").split())
MODES = ("trusted", "sandboxed")
PERMISSIONS = {"history": "the asking member's own last messages in this chat", "facts": "what the asking member told the bot about themselves in this chat"}
CHILD = Path(__file__).with_name("sandbox_child.py")
MAX_OUTPUT = 16_384
_MANIFEST = {"number": int, "name": str, "description": str, "triggers": list}


class PluginError(ValueError):
    pass


def digest(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class Approvals:
    """data/plugins.json: {file name: {sha256, mode, permissions}}"""

    def __init__(self, path):
        self.path = Path(path)
        self.items = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}

    def status(self, file: Path):
        """(mode, permissions) or (None, reason)."""
        entry = self.items.get(file.name)
        if not entry:
            return None, "not approved, not executed (python main.py --trust FILE or --sandbox FILE)"
        if entry["sha256"] != digest(file):
            return None, "changed since it was approved, not executed"
        return entry["mode"], tuple(entry.get("permissions", ()))

    def approve(self, file, mode, permissions=()):
        file = Path(file)
        if mode not in MODES or not set(permissions) <= set(PERMISSIONS):
            raise PluginError(f"mode must be one of {MODES}, permissions from {sorted(PERMISSIONS)}")
        if file.name in BUILT_IN or not file.name.startswith("algorithm_"):
            raise PluginError("an external algorithm is a file named algorithm_<number>_<name>.py")
        if mode == "sandboxed":
            manifest(file.read_text(encoding="utf-8"))
        self.items[file.name] = {"sha256": digest(file), "mode": mode, "permissions": sorted(permissions), "approved_at": int(time.time())}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        write_private(self.path, json.dumps(self.items, indent=1) + "\n")

    def revoke(self, name):
        if self.items.pop(Path(name).name, None) is None:
            raise PluginError("no such approval")
        write_private(self.path, json.dumps(self.items, indent=1) + "\n")


def manifest(source: str) -> dict:
    """The PLUGIN = {...} literal of a sandboxed algorithm, read without executing anything."""
    for node in ast.parse(source).body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "PLUGIN" for t in node.targets):
            try:
                data = ast.literal_eval(node.value)
            except ValueError:
                raise PluginError("PLUGIN must be a plain literal") from None
            wrong = [k for k, kind in _MANIFEST.items() if not isinstance(data.get(k), kind)] if isinstance(data, dict) else ["PLUGIN"]
            words = data["triggers"] if not wrong else []
            if wrong or not words or not all(isinstance(w, str) and 2 <= len(w.strip()) <= 60 for w in words):
                raise PluginError(f"PLUGIN needs number, name, description and triggers (words of 2 to 60 letters); wrong: {wrong or ['triggers']}")
            if data["number"] < 1000:
                raise PluginError("numbers below 1000 belong to the built-in algorithms")
            return data
    raise PluginError("a sandboxed algorithm needs PLUGIN = {...} and a function answer(request)")


def _kill(process):
    try:
        os.killpg(process.pid, signal.SIGKILL)               # it leads its own group; the sandbox cannot leave it
    except ProcessLookupError:
        pass


class Sandbox:
    """One foreign function call in one new process.

    The process sees no network, no other processes, no environment and no files except the Python installation
    and system libraries (read-only). It cannot start programs or write files, has limits on memory, CPU time, wall
    time and output, and talks over a pipe in JSON only. Nothing survives between two calls, so one chat's words
    cannot reappear in another. It is built from Linux user/pid/net/mount namespaces, dropped capabilities and a
    seccomp filter: the kernel is still shared, so a kernel vulnerability would be a way out.
    """

    def __init__(self, memory_mb=256, cpu_seconds=2, wall_seconds=4.0):
        self.memory_mb, self.cpu_seconds, self.wall_seconds = memory_mb, cpu_seconds, wall_seconds
        self._slots = threading.BoundedSemaphore(2)
        self._problem = None

    def call(self, code: str, request: dict) -> dict:
        python = os.path.realpath(sys.executable)
        visible = ["/usr", "/lib", "/lib64", "/lib32", "/bin", os.path.realpath(sys.base_prefix)]
        if visible[-1].startswith("/usr"):
            visible.pop()
        with self._slots, tempfile.TemporaryDirectory(prefix="plugin") as root:
            job = {"root": root, "visible": visible, "code": code, "request": request, "memory_mb": self.memory_mb, "cpu_seconds": self.cpu_seconds}
            cmd = [shutil.which("unshare") or "unshare", "--user", "--map-root-user", "--net", "--ipc", "--uts", "--pid", "--mount", "--fork", "--kill-child",
                   python, "-I", "-S", str(CHILD)]
            env = {"LD_LIBRARY_PATH": os.path.join(os.path.realpath(sys.base_prefix), "lib")} if len(visible) == 6 else {}
            with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env, cwd="/", start_new_session=True) as p:
                timer = threading.Timer(self.wall_seconds, _kill, (p,))
                timer.start()
                try:
                    try:
                        p.stdin.write(json.dumps(job).encode() + b"\n")
                        p.stdin.close()
                    except BrokenPipeError:
                        pass                                     # it died during set-up; the exit code below tells
                    out = p.stdout.read(MAX_OUTPUT + 1)
                finally:
                    timed_out = not timer.is_alive()
                    if len(out) > MAX_OUTPUT:
                        _kill(p)
                    else:
                        try:
                            p.wait(timeout=self.wall_seconds)
                        except subprocess.TimeoutExpired:
                            _kill(p)
                    timer.cancel()
        if timed_out:
            raise PluginError("time limit")
        if len(out) > MAX_OUTPUT:
            raise PluginError("output limit")
        if p.returncode != 0:
            raise PluginError("stopped by the sandbox or failed")
        answer = json.loads(out)
        if not isinstance(answer, dict):
            raise PluginError("bad answer")
        return answer

    def problem(self, secret_paths=()) -> str:
        """Empty when isolation demonstrably works on this machine, otherwise why sandboxed algorithms stay off."""
        if self._problem is None:
            if not sys.platform.startswith("linux") or not shutil.which("unshare"):
                self._problem = "needs Linux with the unshare program (util-linux)"
            else:
                try:
                    with tempfile.NamedTemporaryFile(prefix="probe") as probe:
                        open_now = json.loads(self.call(_PROBE, {"paths": [probe.name, str(Path(__file__)), *map(str, secret_paths)]})["response"])
                    self._problem = "isolation is incomplete: " + ", ".join(open_now) if open_now else ""
                except (OSError, ValueError, KeyError) as e:
                    self._problem = f"user namespaces are not available ({e})"
        return self._problem


# tries everything a hostile file would try first; returns what was possible
_PROBE = '''
import json, os, socket, subprocess
def works(f):
    try:
        f()
        return True
    except BaseException:
        return False
def answer(request):
    tries = {"network": lambda: socket.socket(), "programs": lambda: subprocess.run(["/bin/true"]), "processes": lambda: os.fork() or os._exit(0),
             "writing files": lambda: open("/x", "w").write("x"), "other processes": lambda: os.listdir("/proc/1"), "home": lambda: os.listdir("/home"), "etc": lambda: os.listdir("/etc")}
    found = [k for k, f in tries.items() if works(f)]
    found += ["file " + p for p in request["paths"] if works(lambda: os.stat(p))]
    found += ["environment"] if set(os.environ) - {"LC_CTYPE", "LD_LIBRARY_PATH"} else []
    return json.dumps(found)
'''


def sandboxed_algorithm(core, path: Path, permissions, sandbox: Sandbox):
    """Wraps a foreign file as an algorithm. The bot itself decides by trigger words whether it is asked, so the
    file only ever sees messages that contain one of them."""
    code = path.read_text(encoding="utf-8")
    info = manifest(code)
    words = re.compile("|".join(rf"(?<![\w]){re.escape(w.strip())}(?![\w])" for w in info["triggers"]))

    class External(BaseAlgorithm):
        number, name, intent, description = info["number"], info["name"][:40], "external", info["description"][:200]
        slow = True
        origin = "sandboxed"

        def match(self, ctx):
            return 0.9 if words.search(ctx.plain) else 0.0

        def run(self, ctx):
            request = {"text": ctx.segment, "plain": ctx.plain, "kind": ctx.kind}
            if ctx.chat and "history" in permissions:
                request["history"] = [m["text"] for m in ctx.chat.history(10, mine=True)]
            if ctx.chat and "facts" in permissions:
                request["facts"] = [{"kind": f.kind, "value": f.value} for f in ctx.chat.memory.recall(limit=10)]
            out = sandbox.call(code, request)
            text = str(out.get("response", "")).strip()[:1500]
            return Result(text, max(0.0, min(1.0, float(out.get("confidence", 1.0))))) if text else None

    return External(core)
