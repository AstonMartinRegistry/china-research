"""Fetch agent-supplied URLs without letting them reach this machine's local network.

Every hop, including redirects, must be http(s) or ftp to a host whose DNS answers are all public addresses.
"""
from __future__ import annotations

import ipaddress
import socket
import urllib.request
from urllib.parse import urljoin, urlparse

import requests

UA = {"User-Agent": "agent-research-harness/0.1"}


class UnsafeURL(ValueError):
    pass


def check_public(url: str) -> None:
    u = urlparse(url)
    if u.scheme not in ("http", "https", "ftp"):
        raise UnsafeURL("only http, https and ftp URLs are allowed")
    if not u.hostname:
        raise UnsafeURL("URL has no host")
    try:
        infos = socket.getaddrinfo(u.hostname, u.port or None, proto=socket.IPPROTO_TCP)
    except socket.gaierror as e:
        raise UnsafeURL(f"DNS lookup failed: {e}") from None
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        if not ip.is_global:
            raise UnsafeURL(f"{u.hostname} resolves to a non-public address")


def safe_get(url: str, max_bytes: int = 65536, timeout: int = 25, max_redirects: int = 5) -> dict:
    """GET at most max_bytes from a public URL. Returns status, content_type, final_url, head (bytes)."""
    if url.startswith("ftp://"):
        check_public(url)
        with urllib.request.urlopen(url, timeout=timeout) as r:  # noqa: S310 (scheme checked)
            return {"status": 200, "content_type": "ftp", "final_url": url, "head": r.read(max_bytes)}
    for _ in range(max_redirects + 1):
        check_public(url)
        r = requests.get(url, headers=UA, timeout=timeout, stream=True, allow_redirects=False)
        if r.is_redirect or r.status_code in (301, 302, 303, 307, 308):
            loc = r.headers.get("location")
            r.close()
            if not loc:
                break
            url = urljoin(url, loc)
            continue
        head = b""
        for chunk in r.iter_content(8192):
            head += chunk
            if len(head) >= max_bytes:
                break
        r.close()
        return {"status": r.status_code, "content_type": r.headers.get("content-type", ""),
                "final_url": url, "head": head[:max_bytes]}
    raise UnsafeURL("too many redirects")
