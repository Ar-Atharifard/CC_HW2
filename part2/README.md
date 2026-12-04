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
