"""Collects the metadata every result file must carry."""
import os
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import DATASET_VERSION, SEED

ROOT = Path(__file__).resolve().parent.parent


def _git(*args):
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def _read(path, key):
    try:
        for line in Path(path).read_text().splitlines():
            if line.startswith(key):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return "unknown"


def environment(commit=None):
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "git_commit": commit or _git("rev-parse", "HEAD"),
        "git_dirty": False if commit else bool(_git("status", "--porcelain", "--", ":!benchmarks/results", ":!benchmarks/REPORT.md")),
        "python": sys.version.split()[0], "os": platform.platform(),
        "cpu": _read("/proc/cpuinfo", "model name"), "cpu_count": os.cpu_count(),
        "ram": _read("/proc/meminfo", "MemTotal"), "dataset_version": DATASET_VERSION, "seed": SEED,
    }
