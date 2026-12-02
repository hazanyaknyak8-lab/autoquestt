"""
GET /api/quests?s=<session>

Changes vs original:
  - Also reads user:info:<uid> (written by api/link.py) and returns
    username + avatar_url in the response so the dashboard can display
    who is logged in.
  - If user:info is missing, falls back to uid only (dashboard shows uid).
"""

from http.server import BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
import json
import os
import urllib.error
import urllib.request

UPSTASH_URL   = os.environ.get("UPSTASH_REDIS_REST_URL", "").rstrip("/")
UPSTASH_TOKEN = os.environ.get("UPSTASH_REDIS_REST_TOKEN", "")


def _pipeline(commands):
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


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if not (UPSTASH_URL and UPSTASH_TOKEN):
            return self._send(500, {"error": "UPSTASH_REDIS_REST_URL/TOKEN not set on Vercel"})

        q = parse_qs(urlparse(self.path).query)
        session = (q.get("s") or [""])[0]
        if not session:
            return self._send(400, {"error": "missing_session"})

        # Resolve session -> uid
        try:
            results = _pipeline([["GET", f"dash:session:{session}"]])
        except urllib.error.HTTPError as e:
            return self._send(502, {"error": f"upstash http {e.code}"})
        except Exception as e:
            return self._send(502, {"error": str(e)})

        uid = results[0].get("result")
        if not uid:
            return self._send(401, {"error": "not_linked"})

        # Fetch quests + user info in one pipeline
        try:
            results = _pipeline([
                ["GET", f"quests:{uid}"],
                ["GET", f"user:info:{uid}"],
            ])
        except Exception as e:
            return self._send(502, {"error": str(e)})

        quests_raw = results[0].get("result")
        user_raw   = results[1].get("result")

        quests = []
        if quests_raw:
            try:
                quests = json.loads(quests_raw)
            except Exception:
                quests = []

        user_info = {}
        if user_raw:
            try:
                user_info = json.loads(user_raw)
            except Exception:
                pass

        self._send(200, {
            "linked": True,
            "uid": uid,
            "username": user_info.get("username", ""),
            "avatar_url": user_info.get("avatar_url", ""),
            "quests": quests,
        })

    def _send(self, status, payload):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)
