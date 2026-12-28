# TikTok MCP server

A small [Model Context Protocol](https://modelcontextprotocol.io) server for TikTok's
official Login Kit + Display API. It exposes three read-only tools:

| Tool | What it does |
|------|--------------|
| `get_profile()` | The authorized account's display name, handle, bio, follower/like/video counts |
| `list_videos(limit, cursor)` | The account's public videos, newest first (20 max per call, paginated) |
| `get_tokens_status()` | Whether an account is connected, granted scopes, token expiry |

## Setup (one time)

1. Create an app at https://developers.tiktok.com → **Manage apps**.
   - Add the **Login Kit** and **Display API** products.
   - Scopes: `user.info.basic`, `user.info.profile`, `user.info.stats`, `video.list`
   - Redirect URI: `http://127.0.0.1:8787/callback`
2. Export your credentials:
   ```bash
   export TIKTOK_CLIENT_KEY=your_client_key
   export TIKTOK_CLIENT_SECRET=your_client_secret
   ```
3. Authorize once (opens a browser, writes `~/.tiktok-mcp/tokens.json`):
   ```bash
   python3 auth.py
   ```
4. Run the server (the MCP client normally does this for you):
   ```bash
   python3 server.py           # stdio transport
   ```

Tokens are refreshed automatically before they expire (TikTok rotates refresh
tokens; the server writes the new one back). The access token lives ~2 hours,
the refresh token ~180 days.

## Requirements

- Python 3.10+
- `pip install mcp` (the official MCP Python SDK)
- A TikTok developer app with the products/scopes above approved

## Notes

- Read-only. Posting, comments, and DMs are not covered by this server.
- Only the account that completed the OAuth flow is accessible.
- `TIKTOK_CLIENT_KEY` / `TIKTOK_CLIENT_SECRET` must be present in the server's
  environment (the `.mcp.json` entry in `~/.codebuddy/.mcp.json` has placeholders).
