"""Free public HTTPS tunnels for webhook mode.

Supports Cloudflare quick tunnels (``trycloudflare.com``) and free SSH reverse
tunnels (localhost.run -> serveo -> pinggy). Everything is standard library
only; ``cloudflared`` is downloaded automatically when needed.
"""

import logging
import os
import platform
import re
import shutil
import socket
import stat
import subprocess
import tarfile
import tempfile
import threading
import time
import urllib.request
from pathlib import Path
from typing import Optional, Tuple
from urllib.parse import urlparse

log = logging.getLogger(__name__)

DEB_BASE = "https://pkg.cloudflare.com"
GH_RELEASE = "https://github.com/cloudflare/cloudflared/releases/latest/download"
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) idk-rubika/1.0"
CACHE_DIR = Path.home() / ".cache" / "idk_rubika"

SSH_URL_PATTERNS = {
    "localhost.run": re.compile(r"https://[A-Za-z0-9][A-Za-z0-9.-]*\.lhr\.life"),
    # Serveo now hands out *.serveousercontent.com. Do NOT match
    # console.serveo.net (its control panel) which is not a tunnel.
    "serveo": re.compile(
        r"https://[A-Za-z0-9][A-Za-z0-9.-]*\.serveousercontent\.com"
    ),
    "pinggy": re.compile(r"https://[A-Za-z0-9][A-Za-z0-9.-]*\.pinggy\.(?:link|io)"),
}

SSH_COMMON = [
    # Force a pseudo-terminal (-tt). Some providers (e.g. serveo) buffer their
    # output and never print the public URL when connected with plain -T.
    "-tt",
    "-o",
    "StrictHostKeyChecking=no",
    "-o",
    "UserKnownHostsFile=/dev/null",
    "-o",
    "ExitOnForwardFailure=yes",
    "-o",
    "ServerAliveInterval=20",
    "-o",
    "ServerAliveCountMax=3",
]


class Tunnel:
    def __init__(self, process: subprocess.Popen, url: Optional[str], mode: str) -> None:
        self.process = process
        self.url = url
        self.mode = mode

    def is_alive(self) -> bool:
        return self.process is not None and self.process.poll() is None

    def stop(self) -> None:
        if self.process and self.process.poll() is None:
            log.info("Stopping tunnel (%s)", self.mode)
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()


def _arch_slug() -> str:
    machine = platform.machine().lower()
    if machine in ("x86_64", "amd64"):
        return "amd64"
    if machine in ("aarch64", "arm64"):
        return "arm64"
    if machine.startswith(("armv7", "armv6")):
        return "armhf"
    return "amd64"


def _fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def _download(url: str, dest: Path) -> None:
    log.info("Downloading cloudflared from %s", url)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response, dest.open("wb") as handle:
        shutil.copyfileobj(response, handle)


def find_cloudflared(explicit: Optional[str] = None) -> Optional[str]:
    if explicit and Path(explicit).is_file() and os.access(explicit, os.X_OK):
        return explicit
    found = shutil.which("cloudflared")
    if found:
        return found
    cached = CACHE_DIR / "cloudflared"
    if cached.is_file() and os.access(cached, os.X_OK):
        return str(cached)
    return None


def _github_asset_name(arch: str) -> str:
    return {"amd64": "amd64", "arm64": "arm64", "armhf": "arm"}.get(arch, "amd64")


def _mark_executable(target: Path) -> None:
    target.chmod(target.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def _download_github_binary(target: Path, arch: str) -> None:
    asset = _github_asset_name(arch)
    url = f"{GH_RELEASE}/cloudflared-linux-{asset}"
    _download(url, target)
    if not target.is_file() or target.stat().st_size == 0:
        raise RuntimeError("Downloaded cloudflared binary is empty")


def _extract_from_deb(target: Path, arch: str) -> None:
    packages_url = f"{DEB_BASE}/cloudflared/dists/any/main/binary-{arch}/Packages"
    log.info("Fetching %s", packages_url)
    packages = _fetch(packages_url).decode("utf-8", "replace")

    filename = None
    inside = False
    for line in packages.splitlines():
        if line.startswith("Package:"):
            inside = line.split(":", 1)[1].strip() == "cloudflared"
        elif inside and line.startswith("Filename:"):
            filename = line.split(":", 1)[1].strip()
            break
    if not filename:
        raise RuntimeError("Could not locate the cloudflared package")

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        deb = tmp_path / "cloudflared.deb"
        _download(f"{DEB_BASE}/cloudflared/{filename}", deb)

        extract_dir = tmp_path / "extract"
        extract_dir.mkdir()
        try:
            subprocess.run(["dpkg-deb", "-x", str(deb), str(extract_dir)], check=True)
        except (OSError, subprocess.CalledProcessError):
            log.info("dpkg-deb unavailable; extracting with ar + tar")
            subprocess.run(["ar", "x", str(deb)], cwd=tmp_path, check=True)
            data_archives = sorted(tmp_path.glob("data.tar.*"))
            if not data_archives:
                raise RuntimeError("No data.tar archive inside the cloudflared package")
            with tarfile.open(data_archives[0]) as tar:
                tar.extractall(extract_dir)  # noqa: S202 - trusted Cloudflare package

        binary = extract_dir / "usr" / "bin" / "cloudflared"
        if not binary.is_file():
            raise RuntimeError("cloudflared binary missing after extraction")
        shutil.copy2(binary, target)


def ensure_cloudflared(explicit: Optional[str] = None) -> str:
    existing = find_cloudflared(explicit)
    if existing:
        log.info("Using cloudflared at %s", existing)
        return existing

    target = Path(explicit) if explicit else CACHE_DIR / "cloudflared"
    target.parent.mkdir(parents=True, exist_ok=True)
    arch = _arch_slug()

    errors = []
    try:
        log.info("cloudflared not found; downloading static binary from GitHub")
        _download_github_binary(target, arch)
        _mark_executable(target)
        log.info("Installed cloudflared at %s", target)
        return str(target)
    except Exception as error:  # noqa: BLE001 - try the apt package next
        errors.append(f"github: {error}")
        log.warning("Could not download cloudflared from GitHub (%s)", error)
        if target.exists():
            target.unlink()

    try:
        log.info("Trying the Cloudflare apt package instead")
        _extract_from_deb(target, arch)
        _mark_executable(target)
        log.info("Installed cloudflared at %s", target)
        return str(target)
    except Exception as error:  # noqa: BLE001 - report both failures
        errors.append(f"deb: {error}")
        if target.exists():
            target.unlink()

    raise RuntimeError("; ".join(errors))


def _host_resolves(url: str) -> bool:
    host = urlparse(url).hostname
    if not host:
        return False
    try:
        socket.getaddrinfo(host, 443)
        return True
    except OSError:
        return False


def wait_until_reachable(
    url: str, timeout: float = 90.0, expect_marker: Optional[str] = '"ok"'
) -> bool:
    """Wait until the public URL actually serves our webhook server.

    ``expect_marker`` guards against landing/console pages (e.g. serveo's
    console) that answer 200 but are not the tunnel.
    """
    deadline = time.time() + timeout
    last_error: Optional[Exception] = None
    while time.time() < deadline:
        try:
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=10) as response:
                body = response.read(512).decode("utf-8", "replace")
                if response.status < 500 and (
                    expect_marker is None or expect_marker in body
                ):
                    log.info("Tunnel is reachable at %s", url)
                    return True
        except Exception as error:  # noqa: BLE001 - retry until timeout
            last_error = error
        time.sleep(2)
    log.warning("Tunnel not reachable after %.0fs (%s)", timeout, last_error)
    return False


def _pump_logs(
    process: subprocess.Popen,
    pattern: Optional[re.Pattern] = None,
    sink: Optional[dict] = None,
    ready: Optional[threading.Event] = None,
) -> None:
    try:
        assert process.stdout is not None
        for line in process.stdout:
            line = line.rstrip()
            if not line:
                continue
            log.debug("[tunnel] %s", line)
            if pattern is not None and sink is not None:
                match = pattern.search(line)
                if match and not sink.get("url"):
                    sink["url"] = match.group(0)
                    if ready is not None:
                        ready.set()
    finally:
        code = process.wait()
        log.warning("Tunnel process exited with code %s", code)


def _spawn_and_wait(cmd, pattern, timeout):
    log.info("Starting tunnel: %s", " ".join(cmd))
    process = subprocess.Popen(  # noqa: S603 - fixed command
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        stdin=subprocess.DEVNULL,
    )

    found: dict = {}
    ready = threading.Event()
    threading.Thread(
        target=_pump_logs, args=(process, pattern, found, ready), daemon=True
    ).start()

    deadline = time.time() + timeout
    while time.time() < deadline:
        if ready.wait(timeout=0.5):
            break
        if process.poll() is not None:
            break

    return process, found.get("url")


def start_quick_tunnel(
    local_url: str,
    cloudflared_bin: Optional[str] = None,
    timeout: float = 60.0,
) -> Tunnel:
    binary = ensure_cloudflared(cloudflared_bin)
    cmd = [
        binary,
        "tunnel",
        "--url",
        local_url,
        "--no-autoupdate",
        "--protocol",
        "http2",
        "--edge-ip-version",
        "4",
    ]
    pattern = re.compile(r"https://[A-Za-z0-9.-]+\.trycloudflare\.com")
    process, url = _spawn_and_wait(cmd, pattern, timeout)
    if not url:
        if process.poll() is None:
            process.terminate()
        raise RuntimeError("Cloudflare quick tunnel did not publish a URL")
    log.info("Public URL: %s", url)
    return Tunnel(process, url, "cloudflare")


def _ssh_command(provider: str, port: int) -> list:
    target = f"localhost:{port}"
    if provider == "localhost.run":
        return ["ssh", *SSH_COMMON, "-R", f"80:{target}", "nokey@localhost.run"]
    if provider == "serveo":
        # Port 443 works on hosts that block outbound SSH port 22.
        return ["ssh", *SSH_COMMON, "-p", "443", "-R", f"80:{target}", "serveo.net"]
    if provider == "pinggy":
        return ["ssh", *SSH_COMMON, "-p", "443", "-R", f"0:{target}", "a.pinggy.io"]
    raise ValueError(f"Unknown SSH tunnel provider: {provider}")


def start_ssh_tunnel(
    port: int,
    providers: Tuple[str, ...] = ("localhost.run", "serveo"),
    timeout: float = 60.0,
    attempts: int = 2,
) -> Tunnel:
    for provider in providers:
        for attempt in range(1, attempts + 1):
            cmd = _ssh_command(provider, port)
            process, url = _spawn_and_wait(cmd, SSH_URL_PATTERNS[provider], timeout)
            if url:
                log.info("Public URL: %s", url)
                return Tunnel(process, url, f"ssh:{provider}")
            log.warning(
                "SSH provider %s attempt %d/%d did not publish a URL",
                provider,
                attempt,
                attempts,
            )
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
    raise RuntimeError("No SSH tunnel provider produced a public URL")


def start_named_tunnel(
    token: str,
    cloudflared_bin: Optional[str] = None,
) -> Tunnel:
    """Start a named Cloudflare tunnel using a tunnel token.

    The public hostname is configured in the Cloudflare dashboard, so it is not
    parsed from the output; pass it through ``public_url`` to the Application.
    """
    if not token:
        raise RuntimeError("tunnel_mode='token' requires a tunnel token")
    binary = ensure_cloudflared(cloudflared_bin)
    cmd = [binary, "tunnel", "--no-autoupdate", "run", "--token", token]
    log.info("Starting named Cloudflare tunnel")
    process = subprocess.Popen(  # noqa: S603 - fixed command
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        stdin=subprocess.DEVNULL,
    )
    threading.Thread(target=_pump_logs, args=(process,), daemon=True).start()
    return Tunnel(process, None, "token")


def start_tunnel(
    mode: str = "auto",
    port: int = 8787,
    host: str = "127.0.0.1",
    cloudflared_bin: Optional[str] = None,
    tunnel_token: Optional[str] = None,
) -> Optional[Tunnel]:
    """Start a free tunnel. Returns ``None`` when mode is ``none``."""
    mode = (mode or "auto").strip().lower()
    if host in ("0.0.0.0", "::", ""):
        host = "127.0.0.1"
    local_url = f"http://{host}:{port}"

    if mode == "none":
        return None

    if mode == "token":
        return start_named_tunnel(tunnel_token or "", cloudflared_bin)

    if mode in ("quick", "cloudflare"):
        return start_quick_tunnel(local_url, cloudflared_bin)

    if mode in ("ssh", "localhost.run", "localhostrun"):
        return start_ssh_tunnel(port)

    if mode == "auto":
        try:
            tunnel = start_quick_tunnel(local_url, cloudflared_bin)
            if tunnel.url and _host_resolves(tunnel.url) and wait_until_reachable(
                tunnel.url + "/health", 40
            ):
                return tunnel
            tunnel.stop()
            if tunnel.url:
                log.warning(
                    "Cloudflare tunnel %s is not reachable (DNS/network); "
                    "falling back to SSH",
                    tunnel.url,
                )
            else:
                log.warning("Cloudflare tunnel was not reachable; falling back to SSH")
        except Exception as error:  # noqa: BLE001
            log.warning("Cloudflare tunnel failed (%s); falling back to SSH", error)
        return start_ssh_tunnel(port)

    raise ValueError(f"Unknown tunnel mode: {mode}")