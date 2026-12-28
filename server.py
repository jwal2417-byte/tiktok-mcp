#!/usr/bin/env python3
"""TikTok MCP server (official Login Kit + Display API).

A small Model Context Protocol server that exposes read-only access to the
TikTok account that authorized it. Tokens are obtained once with `auth.py`
and stored in ~/.tiktok-mcp/tokens.json; they are refreshed automatically
(refresh tokens rotate, so the new one is always written back).

Tools
-----
- get_profile()                     -> basic user info + stats
- list_videos(limit=10, cursor=0)   -> the account's public videos
- get_tokens_status()               -> whether tokens exist and when they expire
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

from mcp.server.mcpserver import MCPServer

TOKEN_URL = "https://open.tiktokapis.com/v2/oauth/token/"
USER_INFO_URL = "https://open.tiktokapis.com/v2/user/info/"
VIDEO_LIST_URL = "https://open.tiktokapis.com/v2/video/list/"
STORE = os.path.expanduser("~/.tiktok-mcp/tokens.json")

USER_FIELDS = "open_id,display_name,avatar_url,username,follower_count,following_count,likes_count,video_count"
VIDEO_FIELDS = "id,title,video_description,duration,share_url,like_count,comment_count,share_count,view_count,create_time"

mcp = MCPServer("tiktok")


# --------------------------------------------------------------------------
# token storage / refresh
# --------------------------------------------------------------------------
def _client_creds() -> tuple[str, str]:
    ck = os.environ.get("TIKTOK_CLIENT_KEY", "").strip()
    cs = os.environ.get("TIKTOK_CLIENT_SECRET", "").strip()
    if not ck or not cs:
        raise RuntimeError(
            "TIKTOK_CLIENT_KEY / TIKTOK_CLIENT_SECRET are not set. "
            "Run auth.py first and export these variables."
        )
    return ck, cs


def _load() -> dict:
    if not os.path.exists(STORE):
        raise RuntimeError(
            "Not authorized yet. Run `python3 auth.py` once to connect a TikTok account."
        )
    with open(STORE) as fh:
        return json.load(fh)


def _save(tokens: dict) -> None:
    os.makedirs(os.path.dirname(STORE), exist_ok=True)
    fd = os.open(STORE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        json.dump(tokens, fh, indent=2)


def _needs_refresh(tokens: dict) -> bool:
    exp = int(tokens.get("expires_in", 0))
    got = int(tokens.get("obtained_at", 0))
    return time.time() > got + exp - 120  # refresh 2 min early


def _refresh(tokens: dict) -> dict:
    ck, cs = _client_creds()
    data = urllib.parse.urlencode({
        "client_key": ck,
        "client_secret": cs,
        "grant_type": "refresh_token",
        "refresh_token": tokens["refresh_token"],
    }).encode()
    req = urllib.request.Request(
        TOKEN_URL, data=data,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            body = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"TikTok token refresh failed: HTTP {e.code} {e.read().decode()[:300]}")
    if "access_token" not in body:
        raise RuntimeError("TikTok token refresh failed: " + json.dumps(body))
    body["obtained_at"] = int(time.time())
    _save(body)  # refresh tokens rotate — persist the new one immediately
    return body


def _access_token() -> str:
    tokens = _load()
    if _needs_refresh(tokens):
        tokens = _refresh(tokens)
    return tokens["access_token"]


def _get(url: str) -> dict:
    token = _access_token()
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"TikTok API error: HTTP {e.code} {e.read().decode()[:300]}")


def _post_json(url: str, payload: dict) -> dict:
    token = _access_token()
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"TikTok API error: HTTP {e.code} {e.read().decode()[:300]}")


def _ok(body: dict) -> dict:
    err = body.get("error") or {}
    if err.get("code") not in (None, "", "ok"):
        raise RuntimeError(f"TikTok API error: {err.get('code')} — {err.get('message')}")
    return body.get("data") or {}


# --------------------------------------------------------------------------
# tools
# --------------------------------------------------------------------------
@mcp.tool()
def get_profile() -> dict:
    """Return the authorized TikTok account's profile and stats.

    Fields: open_id, display_name, avatar_url, username, follower_count,
    following_count, likes_count, video_count. Requires user.info.* scopes.
    """
    data = _ok(_get(USER_INFO_URL + "?fields=" + USER_FIELDS))
    return data.get("user", data)


@mcp.tool()
def list_videos(limit: int = 10, cursor: int = 0) -> dict:
    """List the authorized account's public TikTok videos, newest first.

    limit: 1–20 per call (TikTok caps at 20).
    cursor: pass the previous response's cursor to fetch the next page
            (0 for the first page; UTC milliseconds timestamp).
    Returns {videos: [...], cursor, has_more}.
    """
    limit = max(1, min(20, int(limit)))
    payload = {"max_count": limit}
    if cursor:
        payload["cursor"] = int(cursor)
    data = _ok(_post_json(VIDEO_LIST_URL + "?fields=" + VIDEO_FIELDS, payload))
    videos = data.get("videos", [])
    for v in videos:
        if isinstance(v, dict) and "id" in v:
            v["id"] = str(v["id"])  # TikTok returns a number; keep it as a string
    return {"videos": videos, "cursor": data.get("cursor", 0), "has_more": data.get("has_more", False)}


@mcp.tool()
def get_tokens_status() -> dict:
    """Check whether a TikTok account is connected, the granted scopes, and when the token expires."""
    try:
        tokens = _load()
    except RuntimeError as e:
        return {"connected": False, "reason": str(e)}
    exp = int(tokens.get("obtained_at", 0)) + int(tokens.get("expires_in", 0))
    return {
        "connected": True,
        "scope": tokens.get("scope", ""),
        "expires_in_seconds": max(0, exp - int(time.time())),
        "refresh_expires_in_seconds": int(tokens.get("refresh_expires_in", 0)),
    }


if __name__ == "__main__":
    mcp.run(transport="stdio")
