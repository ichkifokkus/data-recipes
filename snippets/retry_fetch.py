"""Retry an HTTP GET the boring, correct way (httpx), and keep the real error if a fallback also fails.

    python retry_fetch.py https://example.org/feed.xml
    python retry_fetch.py https://example.org/feed.xml --attempts 4 --base 2

What it retries: transport errors (connection reset, proxy tunnel closed, timeouts) and HTTP 429/502/503/504.
What it does NOT retry: other 4xx (401, 403, 404 ...) - waiting won't fix a bad key or a missing page.
Honors Retry-After (seconds) on 429/503. Exponential backoff with full jitter.
"""
import argparse
import random
import sys
import time

import httpx

RETRY_STATUS = {429, 502, 503, 504}


class FetchFailed(Exception):
    def __init__(self, url: str, attempts: list):
        self.url, self.attempts = url, attempts
        super().__init__(f"{url}: " + "; ".join(attempts))


def fetch(url: str, client: httpx.Client, attempts: int = 3, base: float = 1.0, cap: float = 30.0) -> httpx.Response:
    log = []
    for i in range(1, attempts + 1):
        wait = None
        try:
            r = client.get(url)
            if r.status_code < 400:
                return r
            log.append(f"try {i}: HTTP {r.status_code}")
            if r.status_code not in RETRY_STATUS:
                break                                   # permanent: stop now, keep the status
            ra = r.headers.get("retry-after", "")
            wait = float(ra) if ra.isdigit() else None
        except httpx.TransportError as e:               # ConnectError, ReadError, ProxyError, timeouts ...
            log.append(f"try {i}: {type(e).__name__}")
        if i < attempts:
            time.sleep(min(cap, wait if wait is not None else random.uniform(0, base * 2 ** i)))
    raise FetchFailed(url, log)


def fetch_with_fallback(url: str, client: httpx.Client, fallback) -> tuple:
    """Try direct first; if that fails, try `fallback(url)`. If both fail, raise with BOTH reasons."""
    try:
        return "direct", fetch(url, client)
    except FetchFailed as primary:
        try:
            return "fallback", fallback(url)
        except Exception as e:                          # noqa: BLE001
            raise FetchFailed(url, primary.attempts + [f"fallback: {type(e).__name__}: {e}"]) from e


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("--attempts", type=int, default=3)
    ap.add_argument("--base", type=float, default=1.0)
    a = ap.parse_args()
    with httpx.Client(timeout=30, headers={"User-Agent": "retry-fetch-example/1.0"}, follow_redirects=True) as c:
        try:
            r = fetch(a.url, c, a.attempts, a.base)
        except FetchFailed as e:
            print("FAILED:", e, file=sys.stderr)
            return 1
    print(r.status_code, len(r.content), "bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
