#!/usr/bin/env python3
"""One-time TikTok OAuth helper.

Starts a tiny local server on 127.0.0.1:8787, prints the TikTok authorization
URL, waits for the redirect, exchanges the code for tokens, and writes them
to ~/.tiktok-mcp/tokens.json (chmod 600).

Usage:
    python3 auth.py                 # uses TIKTOK_CLIENT_KEY / TIKTOK_CLIENT_SECRET
    python3 auth.py --no-wait       # just print the URL (paste callback yourself)

The redirect URI registered in the TikTok developer portal must be:
    http://127.0.0.1:8787/callback
"""
import argparse
import http.server
import json
import os
import secrets
import sys
import threading
import urllib.parse
import urllib.request
import webbrowser

TOKEN_URL = "https://open.tiktokapis.com/v2/oauth/token/"
AUTHORIZE_URL = "https://www.tiktok.com/v2/auth/authorize/"
REDIRECT_URI = "http://127.0.0.1:8787/callback"
STORE = os.path.expanduser("~/.tiktok-mcp/tokens.json")

SCOPES = "user.info.basic,user.info.profile,user.info.stats,video.list"


def _creds():
    ck = os.environ.get("TIKTOK_CLIENT_KEY", "").strip()
    cs = os.environ.get("TIKTOK_CLIENT_SECRET", "").strip()
    if not ck or not cs:
        sys.exit("Set TIKTOK_CLIENT_KEY and TIKTOK_CLIENT_SECRET (or pass --client-key/--client-secret).")
    return ck, cs


def build_url(client_key: str) -> str:
    params = {
        "client_key": client_key,
        "scope": SCOPES,
        "response_type": "code",
        "redirect_uri": REDIRECT_URI,
        "state": secrets.token_urlsafe(16),
    }
    return AUTHORIZE_URL + "?" + urllib.parse.urlencode(params)


def exchange(client_key: str, client_secret: str, code: str) -> dict:
    data = urllib.parse.urlencode({
        "client_key": client_key,
        "client_secret": client_secret,
        "code": code,
        "grant_type": "authorization_code",
        "redirect_uri": REDIRECT_URI,
    }).encode()
    req = urllib.request.Request(
        TOKEN_URL, data=data,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as r:
        body = json.loads(r.read().decode())
    if "access_token" not in body:
        sys.exit("Token exchange failed: " + json.dumps(body))
    body["obtained_at"] = int(__import__("time").time())
    return body


def save(tokens: dict):
    os.makedirs(os.path.dirname(STORE), exist_ok=True)
    fd = os.open(STORE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        json.dump(tokens, fh, indent=2)
    print("Saved tokens to", STORE)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--client-key", default=os.environ.get("TIKTOK_CLIENT_KEY", ""))
    ap.add_argument("--client-secret", default=os.environ.get("TIKTOK_CLIENT_SECRET", ""))
    ap.add_argument("--no-wait", action="store_true")
    ap.add_argument("--port", type=int, default=8787)
    args = ap.parse_args()
    if not args.client_key or not args.client_secret:
        sys.exit("Set TIKTOK_CLIENT_KEY and TIKTOK_CLIENT_SECRET (or pass --client-key/--client-secret).")

    url = build_url(args.client_key)
    print("\nOpen this URL in a browser and approve the app:\n")
    print(url)
    print("\nWaiting for the redirect on", REDIRECT_URI, "…")
    if args.no_wait:
        return

    holder = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.urlparse(self.path)
            if q.path != "/callback":
                self.send_response(404); self.end_headers(); return
            got = urllib.parse.parse_qs(q.query)
            holder["code"] = (got.get("code") or [""])[0]
            holder["error"] = (got.get("error") or [""])[0]
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(b"<h3>You can close this tab and return to the terminal.</h3>")
            threading.Thread(target=self.server.shutdown, daemon=True).start()

        def log_message(self, *a):
            pass

    server = http.server.HTTPServer(("127.0.0.1", args.port), Handler)
    try:
        webbrowser.open(url)
    except Exception:
        pass
    server.serve_forever()
    if holder.get("error"):
        sys.exit("TikTok returned an error: " + holder["error"])
    if not holder.get("code"):
        sys.exit("No authorization code received.")
    tokens = exchange(args.client_key, args.client_secret, holder["code"])
    save(tokens)
    print("Scopes granted:", tokens.get("scope"))


if __name__ == "__main__":
    main()
