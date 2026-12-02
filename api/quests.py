"""
GET /api/quests?s=<session>
Resolves the dashboard session (minted by api/callback.py) to a Discord
user id, then returns the quest snapshot the bot writes to Upstash at
quests:<uid> every heartbeat-loop tick (see quest_manager.py).

Vercel env vars needed (same values the bot's .env uses):
  UPSTASH_REDIS_REST_URL
  UPSTASH_REDIS_REST_TOKEN
"""

from http.server import BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
import json
import os
import urllib.error
import urllib.request

UPSTASH_URL = os.environ.get("UPSTASH_REDIS_REST_URL", "").rstrip("/")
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

        try:
            results = _pipeline([["GET", f"dash:session:{session}"]])
        except urllib.error.HTTPError as e:
            return self._send(502, {"error": f"upstash http {e.code}"})
        except Exception as e:
            return self._send(502, {"error": str(e)})

        uid = results[0].get("result")
        if not uid:
            return self._send(401, {"error": "not_linked"})

        try:
            results = _pipeline([["GET", f"quests:{uid}"]])
        except Exception as e:
            return self._send(502, {"error": str(e)})

        raw = results[0].get("result")
        quests = []
        if raw:
            try:
                quests = json.loads(raw)
            except Exception:
                quests = []

        self._send(200, {"linked": True, "quests": quests})

    def _send(self, status, payload):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)
