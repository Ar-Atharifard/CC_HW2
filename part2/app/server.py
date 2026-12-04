"""Plain-text HTTP API for the lab queue."""

import json
import os
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from app.queue import join, take


class QueueServer(ThreadingHTTPServer):
    request_queue_size = 256


class QueueHandler(BaseHTTPRequestHandler):
    def __init__(self, *args, add, remove, **kwargs):
        self.add = add
        self.remove = remove
        super().__init__(*args, **kwargs)

    def reply(self, status: int, body: str) -> None:
        payload = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(payload)

    def do_GET(self) -> None:
        if self.path == "/health":
            self.reply(200, "ok")
        else:
            self.reply(404, "not found")

    def do_POST(self) -> None:
        if self.path == "/join":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 1 <= length <= 8192:
                    raise ValueError("invalid body length")
                payload = json.loads(self.rfile.read(length))
                name = payload.get("name") if isinstance(payload, dict) else None
                ticket = self.add(name)
            except ValueError:
                self.reply(400, "invalid name")
            else:
                self.reply(200, str(ticket))
        elif self.path == "/next":
            try:
                name = self.remove()
            except LookupError:
                self.reply(404, "empty")
            else:
                self.reply(200, name)
        else:
            self.reply(404, "not found")


def run(host: str, port: int, handler) -> None:
    with QueueServer((host, port), handler) as server:
        server.serve_forever()


def serve(host: str, port: int, data_dir: str) -> None:
    directory = Path(data_dir)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "queue.txt"
    run(host, port, partial(QueueHandler, add=partial(join, path), remove=partial(take, path)))


def main() -> None:
    port = int(os.environ.get("PORT", "8000"))
    data_dir = os.environ.get("DATA_DIR", "/data")
    serve("0.0.0.0", port, data_dir)


if __name__ == "__main__":
    main()
