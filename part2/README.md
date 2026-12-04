# Lab queue

Run the supplied tests from the repository root.

```sh
cd part2
python -m pip install -r requirements-dev.txt
pytest
```

From `part2/`, start the file-backed queue behind nginx.

```sh
cp -n .env.example .env
docker compose up -d --build --scale app=3
docker compose ps
curl http://localhost:8000/health
```

The proxy retries no requests. It tracks the Compose service's DNS records and logs the upstream address. If you change `APP_PORT`, update the Postman collection's `baseUrl` as well. Removing app containers preserves `queue-data`.

Use an isolated Compose project and an empty volume for the concurrency experiments. Stop the preceding project if you reuse its host port.

```sh
docker compose -p hw2-race up -d --build --scale app=3
python tools/concurrent_join.py --drain
python tools/concurrent_next.py
docker compose -p hw2-race logs proxy
```

Both experiments consume their queue. Each uses distinct names and reports failed requests without retrying mutations.

## Redis and Prometheus

Run this stack with its own project and host ports. Redis and its exporter
are reachable only on the Compose network.

```sh
APP_PORT=8001 docker compose -p hw2-redis -f compose.redis.yaml up -d --build --scale app=3
python tools/concurrent_join.py --url http://localhost:8001 --drain
python tools/concurrent_next.py --url http://localhost:8001
```

Redis uses atomic RPUSH for both inserting a name and computing its ticket,
and LPOP for FIFO removal. AOF with fsync every second survives normal
recreation with its volume. A crash can lose approximately one second
of recent updates. Clients reconnect on a later request. No mutation is
automatically retried after an ambiguous failure. During an outage, valid
mutations return HTTP 503 and the process liveness route still returns 200.

Open Prometheus at http://localhost:9090 and inspect Targets for three app
addresses plus the Redis exporter. Example queries for the load test:

```promql
sum(rate(http_requests_total{job="app",route!="/metrics"}[1m]))
sum by (status) (rate(http_errors_total{job="app",route!="/metrics"}[1m]))
sum(rate(http_request_duration_seconds_sum{job="app",route!="/metrics"}[1m])) / sum(rate(http_request_duration_seconds_count{job="app",route!="/metrics"}[1m]))
histogram_quantile(0.95, sum by (le) (rate(http_request_duration_seconds_bucket{job="app",route!="/metrics"}[1m])))
up{job="db"}
redis_up{job="db"}
redis_memory_used_bytes{job="db"}
rate(redis_commands_processed_total{job="db"}[1m])
max(queue_length{job="app"})
```

The app response histogram covers HTTP handling including Redis calls. The
database operation histogram measures those calls from the app. Redis
exporter metrics show server-side state. The app returns a NaN length
sample if Redis is unavailable, and each healthy replica reports the same
shared length. An exporter can be scrapeable while Redis is offline.
