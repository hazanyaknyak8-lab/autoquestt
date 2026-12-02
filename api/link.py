"""
POST /api/link
Body: {"state": "<from link.html querystring>", "token": "<session token>"}

Changes vs original:
  - Validates token format before writing (prevents garbage from being stored)
  - Fetches Discord /users/@me with the token to verify it's real and get username/avatar
  - Mints a dash:session key (same as callback.py) so the dashboard works immediately
  - Returns {"ok": true, "session": "<s>", "username": "...", "avatar_url": "..."}
  - On bad token: 400 {"ok": false, "error": "invalid_token", "message": "..."}

GET /api/link?peek=<state>  — unchanged, polled by link.html for status
GET /api/link?state=<s>&token=<t>  — no-cors fallback, unchanged
"""

from http.server import BaseHTTPRequestHandler
import json
import os
import re
import secrets
import urllib.error
import urllib.request

UPSTASH_URL   = os.environ.get("UPSTASH_REDIS_REST_URL", "").rstrip("/")
UPSTASH_TOKEN = os.environ.get("UPSTASH_REDIS_REST_TOKEN", "")

DONE_TTL      = 300
STATUS_TTL    = 60
DASH_SESSION_TTL = 7 * 86400
USER_TTL      = 7 * 86400   # cache username/avatar alongside quests

DISCORD_API   = "https://discord.com/api/v10"
USER_AGENT    = "DiscordBot (https://erzaautoquest.vercel.app, 1.0)"

DISCORD_ORIGINS = {
    "https://discord.com",
    "https://canary.discord.com",
    "https://ptb.discord.com",
}

# Discord session tokens are base64url segments separated by dots.
# Real tokens: <user_id_b64>.<timestamp_b64>.<hmac_b64>
# Minimum ~59 chars. We also accept MFA tokens (mfa.<base64>).
_TOKEN_RE = re.compile(
    r"^(?:[A-Za-z0-9_\-]{20,}\.){2}[A-Za-z0-9_\-]{20,}$"
    r"|^mfa\.[A-Za-z0-9_\-]{80,}$"
)


def _valid_token_format(token: str) -> bool:
    return bool(token) and len(token) >= 59 and bool(_TOKEN_RE.match(token))


# ---------------------------------------------------------------------------
# Upstash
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
    Calls GET /users/@me with the raw session token (Authorization: <token>).
    Returns {"id", "username", "global_name", "avatar"} or None on failure.
    Does NOT raise — caller decides what to do.
    """
    req = urllib.request.Request(
        f"{DISCORD_API}/users/@me",
        headers={
            "Authorization": token,          # raw session token, no "Bearer"
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="ignore")[:200]
        print(f"[link] discord /users/@me {e.code}: {body}")
        return None
    except Exception as e:
        print(f"[link] discord /users/@me error: {e}")
        return None


def _avatar_url(uid: str, avatar_hash: str | None) -> str:
    if avatar_hash:
        fmt = "gif" if avatar_hash.startswith("a_") else "png"
        return f"https://cdn.discordapp.com/avatars/{uid}/{avatar_hash}.{fmt}?size=128"
    # default avatar
    idx = (int(uid) >> 22) % 6
    return f"https://cdn.discordapp.com/embed/avatars/{idx}.png"


# ---------------------------------------------------------------------------
# Handler
# ---------------------------------------------------------------------------

class handler(BaseHTTPRequestHandler):

    # -- CORS --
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
                                        "message": "That doesn't look like a valid Discord token. Check the tutorial and try again."})
            try:
                uid = _upstash("GETDEL", f"oauth:state:{state_param}")
            except Exception as e:
                print(f"[link] no-cors state lookup failed: {e}")
                return self._send(502, {"error": "storage_error"})
            if not uid:
                _set_status(state_param, "error:session_expired")
                return self._send(400, {"error": "session_expired"})
            self._do_link(state_param, uid, token_param, no_cors=True)
            return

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
            return self._send(200, {"status": "pending"})

        if not raw or raw == "pending":
            return self._send(200, {"status": "pending"})
        if raw == "ok":
            # Also return session + username if we stored them
            session_raw = None
            try:
                session_raw = _upstash("GET", f"oauth:peek_session:{state}")
            except Exception:
                pass
            if session_raw:
                try:
                    extra = json.loads(session_raw)
                    return self._send(200, {"status": "ok", **extra})
                except Exception:
                    pass
            return self._send(200, {"status": "ok"})
        if raw.startswith("error:"):
            return self._send(200, {"status": "error", "error": raw[len("error:"):],
                                    "message": _error_message(raw[len("error:"):])})
        return self._send(200, {"status": "pending"})

    def do_POST(self):
        if not (UPSTASH_URL and UPSTASH_TOKEN):
            return self._send(500, {"error": "UPSTASH_REDIS_REST_URL/TOKEN not set on Vercel"})

        try:
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length) or b"{}")
        except Exception:
            return self._send(400, {"ok": False, "error": "bad_json"})

        state = (body.get("state") or "").strip()
        token = (body.get("token") or "").strip()

        if not state or not token:
            return self._send(400, {"ok": False, "error": "missing_state_or_token"})

        # Format check first — saves a Redis round-trip for obvious garbage
        if not _valid_token_format(token):
            _set_status(state, "error:invalid_token")
            return self._send(400, {
                "ok": False,
                "error": "invalid_token",
                "message": "That doesn't look like a valid Discord token. Make sure you copied the full output from the Console — it should look like three base64 segments separated by dots.",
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
                "message": "This link session expired. Run /link in Discord again to get a fresh one.",
            })

        self._do_link(state, uid, token)

    def _do_link(self, state: str, uid: str, token: str, *, no_cors: bool = False):
        """
        Shared logic: verify token with Discord, store it, mint session.
        """
        # Verify token with Discord — this is the main validation
        user = _fetch_discord_user(token)
        if not user:
            _set_status(state, "error:invalid_token")
            payload = {
                "ok": False,
                "error": "invalid_token",
                "message": "Discord rejected the token. It may be expired or wrong. Copy it again from the Console and try once more.",
            }
            return self._send(401, payload) if not no_cors else self._send(401, payload)

        # Discord uid in token must match the uid from state (extra safety)
        discord_uid = str(user.get("id", ""))
        if discord_uid and discord_uid != uid:
            print(f"[link] uid mismatch: state={uid} token={discord_uid}")
            _set_status(state, "error:wrong_account")
            return self._send(400, {
                "ok": False,
                "error": "wrong_account",
                "message": f"This token belongs to a different Discord account. Run /link again with the correct account.",
            })

        username = user.get("global_name") or user.get("username") or "Unknown"
        avatar_hash = user.get("avatar")
        avatar_url = _avatar_url(uid, avatar_hash)

        # Mint dashboard session
        session = secrets.token_urlsafe(24)

        try:
            _pipeline([
                # Bot handoff
                ["SET", f"oauth:done:{uid}", json.dumps({"token": token}), "EX", str(DONE_TTL)],
                # Dashboard session
                ["SET", f"dash:session:{session}", uid, "EX", str(DASH_SESSION_TTL)],
                # Cache user info (quests API reads this)
                ["SET", f"user:info:{uid}", json.dumps({
                    "uid": uid,
                    "username": username,
                    "avatar_url": avatar_url,
                }), "EX", str(USER_TTL)],
                # Store session+username for peek response so link.html can redirect immediately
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
        "invalid_token": "That token was rejected by Discord. Copy it again from the Console and try once more.",
        "session_expired": "Link session expired. Run /link in Discord again.",
        "wrong_account": "Token belongs to a different account. Run /link again.",
        "storage_error": "Server storage error. Try again in a moment.",
    }.get(code, "Something went wrong. Run /link again.")
