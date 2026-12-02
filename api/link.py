"""
POST /api/link
Replaces api/callback.py's job. The OAuth2 authorize-code flow can only
ever produce a token scoped for the public Discord API (/users/@me) — it
can't touch /quests/*, no matter what scopes are requested. Those routes
only accept the real account session token, which link.html's bookmarklet
pulls out of the page's own webpack modules and POSTs here.

Body: {"state": "<from link.html querystring>", "token": "<grabbed token>"}

Flow:
  1. state -> uid is read (and deleted) from Upstash  (oauth:state:<state>),
     written by web_server.generate_link_url when the user ran /link
  2. token is written to oauth:done:<uid> for the bot's poll loop to pick up
     (same handoff key api/callback.py used to write)

Vercel env vars:
  UPSTASH_REDIS_REST_URL, UPSTASH_REDIS_REST_TOKEN

CORS: must allow https://discord.com as Origin — the bookmarklet's fetch()
runs in the discord.com tab, posting cross-origin to this Vercel domain.
"""

from http.server import BaseHTTPRequestHandler
import json
import os
import urllib.error
import urllib.request

UPSTASH_URL   = os.environ.get("UPSTASH_REDIS_REST_URL", "").rstrip("/")
UPSTASH_TOKEN = os.environ.get("UPSTASH_REDIS_REST_TOKEN", "")

DONE_TTL = 300  # must match web_server.WATCH_TTL headroom
STATUS_TTL = 60  # short — link.html only needs this window to pick up the result

DISCORD_ORIGINS = {
    "https://discord.com",
    "https://canary.discord.com",
    "https://ptb.discord.com",
}


def _set_status(state: str, value: str):
    """Best-effort — polling is a UX nicety, never block the real link on it."""
    if not state:
        return
    try:
        _upstash("SET", f"oauth:status:{state}", value, "EX", str(STATUS_TTL))
    except Exception as e:
        print(f"[link] status write failed state={state}: {e}")


def _upstash(*cmd):
    req = urllib.request.Request(
        f"{UPSTASH_URL}/pipeline",
        data=json.dumps([[str(c) for c in cmd]]).encode(),
        headers={
            "Authorization": f"Bearer {UPSTASH_TOKEN}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=8) as r:
        item = json.loads(r.read())[0]
    if item.get("error"):
        raise RuntimeError(f"upstash: {item['error']}")
    return item.get("result")


class handler(BaseHTTPRequestHandler):
    def _cors(self):
        origin = self.headers.get("Origin", "")
        allowed = origin if origin in DISCORD_ORIGINS else list(DISCORD_ORIGINS)[0]
        self.send_header("Access-Control-Allow-Origin", allowed)
        self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Vary", "Origin")

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self):
        """
        Two modes:
          GET /api/link?peek=<state>          — polled by link.html for status
          GET /api/link?state=<s>&token=<t>   — no-cors GET from Discord console
                                                (sendBeacon fallback; response
                                                 body is unreadable by caller but
                                                 the write still happens)
        """
        from urllib.parse import urlparse, parse_qs
        qs = parse_qs(urlparse(self.path).query)

        # --- no-cors token delivery from Discord console ---
        state_param = (qs.get("state", [""])[0] or "").strip()
        token_param = (qs.get("token", [""])[0] or "").strip()
        if state_param and token_param:
            if not (UPSTASH_URL and UPSTASH_TOKEN):
                return self._send(500, {"error": "storage_not_configured"})
            try:
                uid = _upstash("GETDEL", f"oauth:state:{state_param}")
            except Exception as e:
                print(f"[link] no-cors state lookup failed: {e}")
                return self._send(502, {"error": "storage_error"})
            if not uid:
                _set_status(state_param, "error:session_expired")
                return self._send(400, {"error": "session_expired"})
            try:
                _upstash("SET", f"oauth:done:{uid}",
                         json.dumps({"token": token_param}),
                         "EX", str(DONE_TTL))
            except Exception as e:
                print(f"[link] no-cors write failed uid={uid}: {e}")
                _set_status(state_param, "error:storage_error")
                return self._send(502, {"error": "storage_error"})
            _set_status(state_param, "ok")
            return self._send(200, {"ok": True})

        # --- peek poll from link.html ---
        state = (qs.get("peek", [""])[0] or "").strip()
        if not state:
            return self._send(400, {"error": "missing_state"})
        if not (UPSTASH_URL and UPSTASH_TOKEN):
            return self._send(500, {"error": "UPSTASH_REDIS_REST_URL/TOKEN not set on Vercel"})
        try:
            raw = _upstash("GET", f"oauth:status:{state}")
        except Exception as e:
            print(f"[link] status read failed: {e}")
            return self._send(200, {"status": "pending"})  # fail open, keep polling

        if not raw or raw == "pending":
            return self._send(200, {"status": "pending"})
        if raw == "ok":
            return self._send(200, {"status": "ok"})
        if raw.startswith("error:"):
            return self._send(200, {"status": "error", "error": raw[len("error:"):]})
        return self._send(200, {"status": "pending"})

    def do_POST(self):
        if not (UPSTASH_URL and UPSTASH_TOKEN):
            return self._send(500, {"error": "UPSTASH_REDIS_REST_URL/TOKEN not set on Vercel"})

        try:
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length) or b"{}")
        except Exception:
            return self._send(400, {"error": "bad_json"})

        state = (body.get("state") or "").strip()
        token = (body.get("token") or "").strip()

        if not state or not token:
            return self._send(400, {"error": "missing_state_or_token"})

        try:
            uid = _upstash("GETDEL", f"oauth:state:{state}")
        except Exception as e:
            print(f"[link] state lookup failed: {e}")
            _set_status(state, "error:storage_error")
            return self._send(502, {"error": "storage_error"})

        if not uid:
            _set_status(state, "error:session_expired")
            return self._send(400, {"error": "session_expired"})

        try:
            _upstash("SET", f"oauth:done:{uid}", json.dumps({"token": token}), "EX", str(DONE_TTL))
        except Exception as e:
            print(f"[link] write failed uid={uid}: {e}")
            _set_status(state, "error:storage_error")
            return self._send(502, {"error": "storage_error"})

        _set_status(state, "ok")
        self._send(200, {"ok": True})

    def _send(self, status, payload):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self._cors()
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)
