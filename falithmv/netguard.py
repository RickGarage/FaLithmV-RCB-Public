# -*- coding: utf-8 -*-
"""SSRF guard: which URLs may the research engine open, and to which addresses may it connect?"""
import ipaddress
import re
import socket
import threading
import time
import urllib.parse

ALLOWED_PORTS = {80, 443}
DNS_TTL = 600
_DNS = {}                       # (host, port) -> (expires, [ip, ...])
_DNS_LOCK = threading.Lock()
_LOCAL_SUFFIX = (".local", ".localhost", ".internal", ".intranet", ".lan", ".home", ".corp", ".onion", ".arpa")


class UnsafeURL(ValueError):
    """The URL points somewhere the bot must never connect to."""


def is_public_ip(ip: str) -> bool:
    addr = ipaddress.ip_address(ip.split("%")[0])
    if isinstance(addr, ipaddress.IPv6Address):
        inner = addr.ipv4_mapped or addr.sixtofour or (addr.teredo[1] if addr.teredo else None)
        if addr in ipaddress.ip_network("64:ff9b::/96"):
            inner = ipaddress.IPv4Address(int(addr) & 0xFFFFFFFF)
        if inner is not None:
            return is_public_ip(str(inner))
    return addr.is_global and not addr.is_multicast and not addr.is_reserved


def _numeric_host(host: str):
    """2130706433 / 0x7f.1 / 0177.0.0.1 are all accepted by inet_aton, so check them as addresses."""
    if re.fullmatch(r"(?:0x[0-9a-f]+|\d+)(?:\.(?:0x[0-9a-f]+|\d+)){0,3}", host, re.I):
        try:
            return socket.inet_ntoa(socket.inet_aton(host))
        except OSError:
            raise UnsafeURL("malformed numeric host") from None
    return None


def resolve_public(host: str, port: int):
    """Resolve (cached) and return the addresses, IPv4 first; every one must be public."""
    key = (host, port)
    with _DNS_LOCK:
        hit = _DNS.get(key)
    if hit and hit[0] > time.time():
        return hit[1]
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP)
    infos.sort(key=lambda i: i[0] != socket.AF_INET)
    addrs = list(dict.fromkeys(i[4][0] for i in infos))
    bad = [a for a in addrs if not is_public_ip(a)]
    if bad or not addrs:
        raise UnsafeURL("host resolves to a non-public address")
    with _DNS_LOCK:
        if len(_DNS) > 500:
            _DNS.clear()
        _DNS[key] = (time.time() + DNS_TTL, addrs)
    return addrs


def validate_url(url: str, resolve: bool = True) -> str:
    """Return the URL when it is safe to open, raise UnsafeURL otherwise."""
    if re.search(r"[\x00-\x20\\]", url or "\x00"):
        raise UnsafeURL("control characters in URL")
    try:
        p = urllib.parse.urlsplit(url)
        port = p.port
    except ValueError:
        raise UnsafeURL("malformed URL") from None
    if p.scheme.lower() not in ("http", "https"):
        raise UnsafeURL("scheme not allowed")
    if "@" in p.netloc:
        raise UnsafeURL("credentials in URL")
    host = (p.hostname or "").rstrip(".").lower()
    if not host:
        raise UnsafeURL("missing host")
    port = port or (443 if p.scheme.lower() == "https" else 80)
    if port not in ALLOWED_PORTS:
        raise UnsafeURL("port not allowed")
    literal = _numeric_host(host)
    if literal is None and ":" in host:
        literal = host
    if literal is not None:
        if not is_public_ip(literal):
            raise UnsafeURL("non-public address")
        return url
    if host == "localhost" or host.endswith(_LOCAL_SUFFIX) or "." not in host:
        raise UnsafeURL("local host name")
    if resolve:
        try:
            resolve_public(host, port)
        except OSError:
            raise UnsafeURL("host does not resolve") from None
    return url
