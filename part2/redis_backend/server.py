"""Redis-backed queue API with per-replica Prometheus metrics."""

import os
from functools import partial
from time import perf_counter

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from redis import Redis
from redis.backoff import NoBackoff
from redis.exceptions import RedisError
from redis.retry import Retry

from app.queue import validate
from app.server import QueueHandler, run

BUCKETS = (.001, .0025, .005, .01, .025, .05, .1, .25, .5, 1, 2.5, 5)
ROUTES = {"/health", "/join", "/next", "/metrics"}
METHODS = {"GET", "POST", "HEAD", "OPTIONS", "PUT", "PATCH", "DELETE"}
KEY = "lab-queue"

REQUESTS = Counter("http_requests_total", "HTTP responses", ["method", "route", "status"])
ERRORS = Counter("http_errors_total", "HTTP error responses", ["method", "route", "status"])
LATENCY = Histogram("http_request_duration_seconds", "HTTP response time", ["method", "route"], buckets=BUCKETS)
DB_LATENCY = Histogram("queue_db_operation_duration_seconds", "Redis operation time", ["operation"], buckets=BUCKETS)
QUEUE_LENGTH = Gauge("queue_length", "Current length of the shared Redis queue")


def add(db: Redis, name: str) -> int:
    name = validate(name)
    with DB_LATENCY.labels("join").time():
        return db.rpush(KEY, name)


def remove(db: Redis) -> str:
    with DB_LATENCY.labels("next").time():
        name = db.lpop(KEY)
    if name is None:
        raise LookupError("empty")
    return name


class MonitoredHandler(QueueHandler):
    def __init__(self, *args, db, **kwargs):
        self.db = db
        super().__init__(*args, **kwargs)

    def send_response(self, code, message=None):
        self.status = code
        super().send_response(code, message)

    def handle_one_request(self):
        started = perf_counter()
        self.status = None
        try:
            super().handle_one_request()
        finally:
            if self.status is not None:
                method = getattr(self, "command", "")
                route = getattr(self, "path", "")
                method = method if method in METHODS else "OTHER"
                route = route if route in ROUTES else "unknown"
                labels = (method, route, str(self.status))
                REQUESTS.labels(*labels).inc()
                LATENCY.labels(method, route).observe(perf_counter() - started)
                if self.status >= 400:
                    ERRORS.labels(*labels).inc()

    def do_GET(self):
        if self.path != "/metrics":
            super().do_GET()
            return
        try:
            with DB_LATENCY.labels("length").time():
                size = self.db.llen(KEY)
        except RedisError:
            size = float("nan")
        QUEUE_LENGTH.set(size)
        body = generate_latest()
        self.send_response(200)
        self.send_header("Content-Type", CONTENT_TYPE_LATEST)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        try:
            super().do_POST()
        except RedisError:
            self.reply(503, "database unavailable")


def main():
    db = Redis(
        host=os.environ.get("REDIS_HOST", "db"),
        port=int(os.environ.get("REDIS_PORT", "6379")),
        db=int(os.environ.get("REDIS_DB", "0")),
        decode_responses=True,
        socket_connect_timeout=1,
        socket_timeout=1,
        retry=Retry(NoBackoff(), 0),
    )
    handler = partial(MonitoredHandler, db=db, add=partial(add, db), remove=partial(remove, db))
    run("0.0.0.0", int(os.environ.get("PORT", "8000")), handler)


if __name__ == "__main__":
    main()
