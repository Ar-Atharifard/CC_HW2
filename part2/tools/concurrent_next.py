"""Fill an empty test queue and check that concurrent removals return each name once."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import json


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://localhost:8000")
    args = parser.parse_args()
    base = args.url.rstrip("/")

    def post(route, name=None):
        data = b"" if name is None else json.dumps({"name": name}).encode()
        request = Request(base + route, data=data, method="POST",
                          headers={"Content-Type": "application/json"})
        try:
            with urlopen(request, timeout=60) as response:
                return response.status, response.read().decode()
        except HTTPError as error:
            return error.code, error.read().decode()
        except (URLError, OSError) as error:
            return 0, str(error)

    names = [f"next-{index:03d}" for index in range(200)]
    for ticket, name in enumerate(names, 1):
        result = post("/join", name)
        if result != (200, str(ticket)):
            print(f"Setup failed at ticket {ticket}: {result}")
            return 1

    start = Event()

    def take():
        start.wait()
        return post("/next")

    with ThreadPoolExecutor(max_workers=200) as pool:
        futures = [pool.submit(take) for _ in names]
        start.set()
        results = [future.result() for future in futures]

    wanted = Counter(names)
    taken = Counter(body for status, body in results if status == 200)
    final = post("/next")
    errors = [result for result in results if result[0] != 200]
    print(json.dumps({
        "sent": len(names), "taken": taken.total(),
        "missing_names": list((wanted - taken).elements()),
        "extra_names": list((taken - wanted).elements()),
        "errors": errors, "final_next": final,
    }, indent=2))
    return int(bool(errors or taken != wanted or final != (404, "empty")))


if __name__ == "__main__":
    raise SystemExit(main())
