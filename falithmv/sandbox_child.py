# -*- coding: utf-8 -*-
"""Runs inside the sandbox process: locks itself in, then executes one external algorithm once.

Started by sandbox.py through ``unshare`` as «root» of an empty user namespace. The order matters: file system,
limits, capabilities, system-call filter, and only then the first line of foreign code.
"""
import ctypes
import json
import os
import resource
import struct
import sys

MS_RDONLY, MS_NOSUID, MS_NODEV, MS_REMOUNT, MS_BIND, MS_REC, MS_PRIVATE = 1, 2, 4, 32, 4096, 16384, 1 << 18
# (audit architecture, pivot_root, denied system calls): network, new processes, namespaces, mounts, tracing, kernel interfaces,
# shared memory (outside the memory limit), and what could detach the process from its killer (sessions, prctl)
ARCH = {
    "x86_64": (0xC000003E, 155, (41, 42, 53, 56, 57, 58, 59, 322, 435, 101, 161, 165, 166, 155, 272, 308, 321, 298, 248, 249, 250, 425, 323, 246, 175, 313, 310, 311, 304,
                                  29, 64, 68, 240, 109, 112, 157)),
    "aarch64": (0xC00000B7, 41, (198, 199, 203, 220, 221, 281, 435, 117, 51, 40, 39, 41, 97, 268, 280, 241, 217, 218, 219, 425, 282, 104, 105, 273, 270, 271, 265,
                                 194, 190, 186, 180, 154, 157, 167)),
}
libc = ctypes.CDLL(None, use_errno=True)


def call(result):
    if result != 0:
        raise OSError(ctypes.get_errno(), "sandbox setup failed")


def mount(source, target, kind=None, flags=0, data=None):
    enc = lambda s: s.encode() if s is not None else None                          # noqa: E731
    call(libc.mount(enc(source), enc(target), enc(kind), ctypes.c_ulong(flags), enc(data)))


def file_system(root, visible, pivot):
    """A new empty root that shows only the Python installation and system libraries, read-only."""
    mount(None, "/", None, MS_REC | MS_PRIVATE)
    mount("none", root, "tmpfs", MS_NOSUID | MS_NODEV, "size=1m,mode=755")
    for path in visible:
        target = root + path
        if os.path.islink(path):
            os.makedirs(os.path.dirname(target), exist_ok=True)
            os.symlink(os.readlink(path), target)
        elif os.path.isdir(path) and not os.path.isdir(target):
            os.makedirs(target)
            mount(path, target, None, MS_BIND | MS_REC)
            keep = os.statvfs(path).f_flag & (MS_NOSUID | MS_NODEV | 8 | 1024 | 2048)       # flags of the outer mount are locked
            mount(None, target, None, MS_BIND | MS_REMOUNT | MS_RDONLY | MS_NOSUID | MS_NODEV | keep)
    os.chdir(root)
    call(libc.syscall(pivot, b".", b"."))
    call(libc.umount2(b".", 2))
    os.chdir("/")
    mount(None, "/", None, MS_REMOUNT | MS_RDONLY | MS_NOSUID | MS_NODEV)


def limits(memory_mb, cpu_seconds):
    for what, value in ((resource.RLIMIT_AS, memory_mb << 20), (resource.RLIMIT_CPU, cpu_seconds), (resource.RLIMIT_FSIZE, 0),
                        (resource.RLIMIT_NOFILE, 32), (resource.RLIMIT_CORE, 0), (resource.RLIMIT_NPROC, 0)):
        resource.setrlimit(what, (value, value))


def drop_privileges():
    call(libc.prctl(38, 1, 0, 0, 0))                                                  # no_new_privs
    for cap in range(64):
        if libc.prctl(24, cap, 0, 0, 0) != 0:                                         # bounding set, until the last known one
            break
    header, empty = struct.pack("Ii", 0x20080522, 0), bytes(24)
    call(libc.capset(ctypes.create_string_buffer(header, 8), ctypes.create_string_buffer(empty, 24)))


def filter_calls(arch, denied):
    op = lambda code, jt, jf, k: struct.pack("HBBI", code, jt, jf, k)                 # noqa: E731
    deny, allow = op(0x06, 0, 0, 0x00050001), op(0x06, 0, 0, 0x7FFF0000)              # EPERM / allow
    prog = [op(0x20, 0, 0, 4), op(0x15, 1, 0, arch), op(0x06, 0, 0, 0x80000000),      # another architecture: kill
            op(0x20, 0, 0, 0), op(0x35, 0, 1, 0x40000000), deny]                      # x32 numbers
    for number in (*denied, *range(428, 434)):                                        # 428-433: the newer mount interface
        prog += [op(0x15, 0, 1, number), deny]
    code = ctypes.create_string_buffer(b"".join(prog + [allow]))
    call(libc.prctl(22, 2, ctypes.create_string_buffer(struct.pack("HxxxxxxP", len(prog) + 1, ctypes.addressof(code))), 0, 0))


def main():
    job = json.loads(sys.stdin.buffer.readline())
    arch, pivot, denied = ARCH[os.uname().machine]
    file_system(job["root"], job["visible"], pivot)
    limits(job["memory_mb"], job["cpu_seconds"])
    drop_privileges()
    filter_calls(arch, denied)
    space = {"__name__": "plugin"}
    exec(compile(job["code"], "plugin", "exec"), space)                               # noqa: S102 - the reason this process exists
    out = space["answer"](job["request"])
    out = {"response": out} if isinstance(out, str) else out
    sys.stdout.write(json.dumps({"response": str(out["response"]), "confidence": float(out.get("confidence", 1.0))}) if out else "{}")
    sys.stdout.flush()


if __name__ == "__main__":
    main()
