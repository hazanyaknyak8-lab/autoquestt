"""
POST /api/link
Body: {"state": "<from link.html querystring>", "token": "<session token>"}

Verifies the token with Discord /users/@me, mints a dash:session, stores
user info, writes the bot handoff key.

GET /api/link?peek=<state>  — polled by link.html for status
GET /api/link?state=<s>&token=<t>  — no-cors fallback from Discord console
"""

from http.server import BaseHTTPRequestHandler
import json
import os
import re
import secrets
import urllib.error
import urllib.request

UPSTASH_URL      = os.environ.get("UPSTASH_REDIS_REST_URL", "").rstrip("/")
UPSTASH_TOKEN    = os.environ.get("UPSTASH_REDIS_REST_TOKEN", "")

DONE_TTL         = 300
STATUS_TTL       = 60
DASH_SESSION_TTL = 7 * 86400
USER_TTL         = 7 * 86400

DISCORD_API  = "https://discord.com/api/v10"
USER_AGENT   = "DiscordBot (https://erzaautoquest.vercel.app, 1.0)"

DISCORD_ORIGINS = {
    "https://discord.com",
    "https://canary.discord.com",
    "https://ptb.discord.com",
}

# ---------------------------------------------------------------------------
# Token format check
# ---------------------------------------------------------------------------
# Real token: <uid_b64>.<timestamp_b64>.<hmac_b64>
#   seg 0 — base64url of user ID string  — typically 20–26 chars
#   seg 1 — base64url of 4-byte epoch    — typically 6–8 chars
#   seg 2 — HMAC                         — typically 27–38 chars
# MFA token: mfa.<long_b64>
#
# We just need: 3 dot-separated base64url segments, seg0 >= 10, seg2 >= 20,
# total length >= 50. Loose enough to not reject legit tokens.
_B64 = r"[A-Za-z0-9_\-]+"
_TOKEN_RE = re.compile(
    r"^(?P<a>" + _B64 + r")\.(?P<b>" + _B64 + r")\.(?P<c>" + _B64 + r")$"
    r"|^mfa\." + _B64 + r"$"
)

def _valid_token_format(token: str) -> bool:
    if not token or len(token) < 50:
        return False
    m = _TOKEN_RE.match(token)
    if not m:
        return False
    if token.startswith("mfa."):
        return True
    # seg0 = uid b64 (>=10), seg1 = timestamp b64 (>=4, usually 6-8), seg2 = hmac (>=20)
    return (
        len(m.group("a")) >= 10 and
        len(m.group("b")) >= 4 and
        len(m.group("c")) >= 20
    )


# ---------------------------------------------------------------------------
# Upstash helpers
# ---------------------------------------------------------------------------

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


def _pipeline(commands: list) -> list:
    req = urllib.request.Request(
        f"{UPSTASH_URL}/pipeline",
        data=json.dumps(commands).encode(),
        headers={
            "Authorization": f"Bearer {UPSTASH_TOKEN}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=8) as r:
        return json.loads(r.read())


def _set_status(state: str, value: str):
    if not state:
        return
    try:
        _upstash("SET", f"oauth:status:{state}", value, "EX", str(STATUS_TTL))
    except Exception as e:
        print(f"[link] status write failed state={state}: {e}")


# ---------------------------------------------------------------------------
# Discord user fetch
# ---------------------------------------------------------------------------

def _fetch_discord_user(token: str) -> dict | None:
    """
    GET /users/@me with the raw session token (no Bearer prefix).
    Returns parsed user dict or None on any failure.
    Non-fatal — caller decides whether to hard-fail or soft-pass.
    """
    req = urllib.request.Request(
        f"{DISCORD_API}/users/@me",
        headers={
            "Authorization": token,   # raw session token, no "Bearer"
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="ignore")[:300]
        print(f"[link] discord /users/@me HTTP {e.code}: {body}")
        # 401 = genuinely wrong token. anything else = transient / CF issue.
        if e.code == 401:
            return {"__discord_rejected__": True, "code": e.code}
        return None   # treat as soft failure — store token anyway
    except Exception as e:
        print(f"[link] discord /users/@me error: {e}")
        return None   # network / timeout — store token anyway


def _avatar_url(uid: str, avatar_hash: str | None) -> str:
    if avatar_hash:
        fmt = "gif" if avatar_hash.startswith("a_") else "png"
        return f"https://cdn.discordapp.com/avatars/{uid}/{avatar_hash}.{fmt}?size=128"
    idx = (int(uid) >> 22) % 6 if uid.isdigit() else 0
    return f"https://cdn.discordapp.com/embed/avatars/{idx}.png"


# ---------------------------------------------------------------------------
# Handler
# ---------------------------------------------------------------------------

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
        from urllib.parse import urlparse, parse_qs
        qs = parse_qs(urlparse(self.path).query)

        # --- no-cors token delivery from Discord console ---
        state_param = (qs.get("state", [""])[0] or "").strip()
        token_param = (qs.get("token", [""])[0] or "").strip()
        if state_param and token_param:
            if not (UPSTASH_URL and UPSTASH_TOKEN):
                return self._send(500, {"error": "storage_not_configured"})
            if not _valid_token_format(token_param):
                _set_status(state_param, "error:invalid_token")
                return self._send(400, {"ok": False, "error": "invalid_token",
                                        "message": "Token format invalid."})
            try:
                uid = _upstash("GETDEL", f"oauth:state:{state_param}")
            except Exception as e:
                print(f"[link] no-cors state lookup failed: {e}")
                return self._send(502, {"error": "storage_error"})
            if not uid:
                _set_status(state_param, "error:session_expired")
                return self._send(400, {"error": "session_expired"})
            self._do_link(state_param, uid, token_param)
            return

        # --- peek poll from link.html ---
        state = (qs.get("peek", [""])[0] or "").strip()
        if not state:
            return self._send(400, {"error": "missing_state"})
        if not (UPSTASH_URL and UPSTASH_TOKEN):
            return self._send(500, {"error": "UPSTASH_REDIS_REST_URL/TOKEN not set"})
        try:
            raw = _upstash("GET", f"oauth:status:{state}")
        except Exception:
            return self._send(200, {"status": "pending"})

        if not raw or raw == "pending":
            return self._send(200, {"status": "pending"})
        if raw == "ok":
            try:
                extra = json.loads(_upstash("GET", f"oauth:peek_session:{state}") or "null")
                if extra:
                    return self._send(200, {"status": "ok", **extra})
            except Exception:
                pass
            return self._send(200, {"status": "ok"})
        if raw.startswith("error:"):
            code = raw[len("error:"):]
            return self._send(200, {"status": "error", "error": code,
                                    "message": _error_message(code)})
        return self._send(200, {"status": "pending"})

    def do_POST(self):
        if not (UPSTASH_URL and UPSTASH_TOKEN):
            return self._send(500, {"error": "UPSTASH_REDIS_REST_URL/TOKEN not set"})

        try:
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length) or b"{}")
        except Exception:
            return self._send(400, {"ok": False, "error": "bad_json"})

        state = (body.get("state") or "").strip()
        token = (body.get("token") or "").strip()

        if not state or not token:
            return self._send(400, {"ok": False, "error": "missing_state_or_token"})

        if not _valid_token_format(token):
            _set_status(state, "error:invalid_token")
            return self._send(400, {
                "ok": False,
                "error": "invalid_token",
                "message": "That doesn't look like a valid Discord token. It should have three parts separated by dots. Make sure you copied the full output — no quotes, no extra spaces.",
            })

        try:
            uid = _upstash("GETDEL", f"oauth:state:{state}")
        except Exception as e:
            print(f"[link] state lookup failed: {e}")
            _set_status(state, "error:storage_error")
            return self._send(502, {"ok": False, "error": "storage_error"})

        if not uid:
            _set_status(state, "error:session_expired")
            return self._send(400, {
                "ok": False,
                "error": "session_expired",
                "message": "This link session expired. Run /link in Discord again.",
            })

        self._do_link(state, uid, token)

    def _do_link(self, state: str, uid: str, token: str, *, no_cors: bool = False):
        # Try to get username/avatar from Discord.
        # 401 = definitely wrong token → hard reject.
        # None (timeout/CF/network) = soft pass → store token, use uid as fallback.
        user = _fetch_discord_user(token)

        if isinstance(user, dict) and user.get("__discord_rejected__"):
            _set_status(state, "error:invalid_token")
            return self._send(401, {
                "ok": False,
                "error": "invalid_token",
                "message": "Discord rejected this token (401). It may be expired or from the wrong account. Copy it again from the Console and try once more.",
            })

        # Soft-fail: Discord call failed for a non-401 reason. Store the token
        # anyway — the bot will verify it on first use. Use uid as display name fallback.
        if user is None:
            print(f"[link] discord call soft-failed uid={uid}, storing token anyway")
            username   = ""
            avatar_url = _avatar_url(uid, None)
        else:
            username   = user.get("global_name") or user.get("username") or ""
            avatar_url = _avatar_url(str(user.get("id", uid)), user.get("avatar"))

        session = secrets.token_urlsafe(24)

        try:
            _pipeline([
                ["SET", f"oauth:done:{uid}",
                 json.dumps({"token": token}), "EX", str(DONE_TTL)],
                ["SET", f"dash:session:{session}", uid, "EX", str(DASH_SESSION_TTL)],
                ["SET", f"user:info:{uid}", json.dumps({
                    "uid": uid,
                    "username": username,
                    "avatar_url": avatar_url,
                }), "EX", str(USER_TTL)],
                ["SET", f"oauth:peek_session:{state}", json.dumps({
                    "session": session,
                    "username": username,
                    "avatar_url": avatar_url,
                }), "EX", str(STATUS_TTL)],
            ])
        except Exception as e:
            print(f"[link] write failed uid={uid}: {e}")
            _set_status(state, "error:storage_error")
            return self._send(502, {"ok": False, "error": "storage_error"})

        _set_status(state, "ok")
        self._send(200, {
            "ok": True,
            "session": session,
            "username": username,
            "avatar_url": avatar_url,
        })

    def _send(self, status, payload):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self._cors()
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


def _error_message(code: str) -> str:
    return {
        "invalid_token": "Discord rejected the token. Copy it again from the Console and try once more.",
        "session_expired": "Link session expired. Run /link in Discord again.",
        "storage_error": "Server storage error. Try again in a moment.",
    }.get(code, "Something went wrong. Run /link again.")
