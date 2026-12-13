"""Local HTTP API + static lookup panel for the desktop home."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
PANEL = ROOT / "web" / "lookup_panel.html"


class LookupApiState:
    def __init__(
        self,
        lookup: Callable[[str], dict[str, Any]],
        on_review: Callable[[], None],
    ) -> None:
        self.lookup = lookup
        self.on_review = on_review


def make_handler(state: LookupApiState) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            return

        def _send(self, code: int, body: bytes, content_type: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_OPTIONS(self) -> None:  # noqa: N802
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.end_headers()

        def do_GET(self) -> None:  # noqa: N802
            path = urlparse(self.path).path
            if path in ("/", "/lookup", "/lookup_panel.html", "/index.html"):
                html = PANEL.read_text(encoding="utf-8")
                self._send(200, html.encode("utf-8"), "text/html; charset=utf-8")
                return
            self._send(404, b"not found", "text/plain")

        def do_POST(self) -> None:  # noqa: N802
            path = urlparse(self.path).path
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b"{}"
            if path == "/api/review":
                threading.Thread(target=state.on_review, daemon=True).start()
                self._send(200, b'{"ok":true}', "application/json")
                return
            if path != "/api/lookup":
                self._send(404, b'{"ok":false,"error":"not found"}', "application/json")
                return
            try:
                payload = json.loads(raw.decode("utf-8") or "{}")
                q = str(payload.get("q") or "").strip()
            except json.JSONDecodeError:
                q = ""
            try:
                result = state.lookup(q)
            except Exception as e:
                result = {"ok": False, "error": str(e)}
            body = json.dumps(result, ensure_ascii=False).encode("utf-8")
            self._send(200, body, "application/json; charset=utf-8")

    return Handler


def start_lookup_server(
    lookup: Callable[[str], dict[str, Any]],
    on_review: Callable[[], None],
) -> tuple[ThreadingHTTPServer, str]:
    state = LookupApiState(lookup, on_review)
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(state))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address[:2]
    return server, f"http://{host}:{port}/"
