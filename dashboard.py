"""Pannello di controllo locale di Navy.

Avvia `python dashboard.py` per aprire il pannello nel browser.
Legge e scrive settings.json, che il bot applica in tempo reale.
"""

from __future__ import annotations

import argparse
import json
import logging
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from navy_bot import settings

BASE_DIR = Path(__file__).resolve().parent
UI_PATH = BASE_DIR / "dashboard" / "index.html"
DATA_DIR = BASE_DIR / "data"
WELCOME_IMAGE = BASE_DIR / "assets" / "welcome.png"

logging.basicConfig(
    level=logging.INFO,
    datefmt="%Y-%m-%d %H:%M:%S",
    format="%(asctime)s | %(levelname)-7s | %(name)-20s | %(message)s",
)
LOG = logging.getLogger("navy.dashboard")


def _json_file(name: str) -> dict:
    try:
        path = DATA_DIR / name
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        pass
    return {}


def status_payload() -> dict:
    levels = _json_file("levels.json")
    polls = _json_file("polls.json")
    giveaways = _json_file("giveaways.json")
    applications = _json_file("applications.json")
    tickets = _json_file("tickets.json")
    return {
        "settings_version": settings.version(),
        "settings_file": str(settings.SETTINGS_PATH),
        "welcome_image": WELCOME_IMAGE.exists(),
        "roles_cached": _roles_count(),
        "users_with_xp": len(levels.get("users", {})),
        "race_active": bool(levels.get("race", {}).get("active")),
        "active_polls": sum(1 for p in polls.values() if isinstance(p, dict) and not p.get("ended")),
        "active_giveaways": sum(1 for g in giveaways.values() if isinstance(g, dict) and not g.get("ended")),
        "applications": len(applications.get("applications", {})),
        "active_tickets": len(tickets.get("open_tickets", [])),
    }


def _roles_count() -> int:
    try:
        return len(json.loads(settings.ROLES_CACHE_PATH.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return 0


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:
        LOG.info("[HTTP] %s %s", self.command, self.path)

    def _send(self, code: int, body: bytes, content_type: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, payload: dict) -> None:
        self._send(code, json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        data = json.loads(self.rfile.read(length).decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Atteso un oggetto JSON")
        return data

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            self._send(200, UI_PATH.read_bytes(), "text/html; charset=utf-8")
        elif path == "/assets/welcome.png":
            if WELCOME_IMAGE.exists():
                self._send(200, WELCOME_IMAGE.read_bytes(), "image/png")
            else:
                self._send(404, b"Non trovato", "text/plain")
        elif path == "/api/settings":
            self._json(200, settings.load())
        elif path == "/api/status":
            self._json(200, status_payload())
        elif path == "/api/roles":
            try:
                roles = json.loads(settings.ROLES_CACHE_PATH.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                roles = []
            self._json(200, {"roles": roles})
        else:
            self._json(404, {"error": "Non trovato"})

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        try:
            if path == "/api/settings":
                saved = settings.save(self._read_json())
                LOG.info("[API] Impostazioni salvate (v%s)", settings.version())
                self._json(200, saved)
            elif path == "/api/reset":
                saved = settings.save(settings.DEFAULT_SETTINGS)
                LOG.info("[API] Impostazioni ripristinate (v%s)", settings.version())
                self._json(200, saved)
            else:
                self._json(404, {"error": "Non trovato"})
        except (ValueError, json.JSONDecodeError, OSError) as exc:
            LOG.error("[API] Richiesta fallita: %s", exc)
            self._json(400, {"error": str(exc)})


def main() -> None:
    parser = argparse.ArgumentParser(description="Pannello di controllo locale di Navy")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    url = f"http://127.0.0.1:{args.port}"
    LOG.info("=" * 74)
    LOG.info("[DASHBOARD] Pannello di controllo Navy -> %s", url)
    LOG.info("[DASHBOARD] Modifica settings.json (v%s)", settings.version())
    LOG.info("=" * 74)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        LOG.info("[DASHBOARD] Arresto in corso")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
