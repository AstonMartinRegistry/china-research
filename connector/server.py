"""Local MCP server that gives the agents read-only access to this repository. It listens on 127.0.0.1 only.

The secret in the URL path is the only access control, so treat the URL as a password.
"""
from __future__ import annotations

import secrets
import tomllib

import uvicorn
from mcp.server.fastmcp import FastMCP

from paths import ROOT, hidden, safe

TOKEN = ROOT / "connector" / ".token"
MAX = 100_000


def token() -> str:
    if not TOKEN.exists():
        TOKEN.touch(mode=0o600)
        TOKEN.write_text(secrets.token_urlsafe(24))
    return TOKEN.read_text().strip()


def list_dir(path: str = ".") -> list[str]:
    """List a folder in the repository (relative path). Folders end with '/'."""
    return sorted(c.name + ("/" if c.is_dir() else "") for c in safe(path).iterdir() if not hidden(c.name))


def read_file(path: str, offset: int = 0, limit: int = MAX) -> str:
    """Read a text file in the repository (relative path), from character `offset`."""
    text = safe(path).read_text(errors="replace")
    end = offset + max(1, min(limit, MAX))
    return text[offset:end] + (f"\n\n[truncated; continue with offset={end}]" if end < len(text) else "")


def build(port: int) -> FastMCP:
    m = FastMCP(name="harness", host="127.0.0.1", port=port, streamable_http_path=f"/{token()}/mcp",
                stateless_http=True, json_response=True)
    m.tool()(list_dir)
    m.tool()(read_file)
    return m


if __name__ == "__main__":
    port = tomllib.loads((ROOT / "harness" / "config.toml").read_text())["connector"]["port"]
    uvicorn.run(build(port).streamable_http_app(), host="127.0.0.1", port=port, log_level="warning")
