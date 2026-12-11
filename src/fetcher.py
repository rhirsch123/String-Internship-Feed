"""String Web Access client: request cap, on-disk cache, retry/backoff.

Every HTTP call to a careers source goes through `Fetcher.fetch`.
"""
import hashlib
import json
import os
import random
import time
from pathlib import Path

import requests

STRING_URL = "https://request.usestring.ai/v1/fetch"
RETRY_STATUSES = {429, 500, 502, 503, 504}


class FetchError(Exception):
    """A request failed and will not be retried further."""


class RequestCapExceeded(FetchError):
    """The hard cap on requests to String was reached."""


class Fetcher:
    def __init__(self, api_key=None, max_requests=150, cache_dir="cache", max_retries=3,
                 backoff=1.0, timeout=60, session=None, sleep=time.sleep):
        self.api_key = api_key or os.environ.get("STRING_API_KEY")
        if not self.api_key:
            raise FetchError("STRING_API_KEY is not set")
        self.max_requests = max_requests
        self.cache_dir = Path(cache_dir)
        self.max_retries = max_retries
        self.backoff = backoff
        self.timeout = timeout
        self.session = session or requests.Session()
        self.sleep = sleep
        self.requests_made = 0  # HTTP calls to String, retries included
        self.cache_hits = 0

    def fetch(self, url, method="GET", body=None, headers=None):
        """Return the destination's parsed `data` for the URL, from cache if possible."""
        payload = {"url": url}
        if method.upper() != "GET":
            payload["method"] = method.upper()
        if body is not None:
            payload["body"] = body
        if headers:
            payload["headers"] = headers

        key = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
        path = self.cache_dir / f"{key}.json"
        if path.exists():
            try:
                data = json.loads(path.read_text())
                self.cache_hits += 1
                return data
            except ValueError:
                pass  # corrupt cache entry: refetch

        data = self._request(payload)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data))
        return data

    def _request(self, payload):
        auth = {"Authorization": f"Bearer {self.api_key}"}
        last_error = ""
        for attempt in range(self.max_retries + 1):
            if self.requests_made >= self.max_requests:
                raise RequestCapExceeded(f"request cap of {self.max_requests} reached")
            self.requests_made += 1

            status, retry_after_ms = None, None
            try:
                resp = self.session.post(STRING_URL, json=payload, headers=auth, timeout=self.timeout)
                status = resp.status_code
                retry_after_ms = resp.headers.get("Retry-After-Ms")
                if status == 200:
                    result = resp.json()
                    status = result.get("statusCode", 200)  # the destination's own status
                    if status < 400:
                        return result.get("data")
                last_error = f"HTTP {status}: {resp.text[:200]}"
            except (requests.RequestException, ValueError) as e:
                status, last_error = None, f"network/parse error: {e}"

            if status is not None and status not in RETRY_STATUSES:
                raise FetchError(f"{payload['url']}: {last_error}")
            if attempt < self.max_retries:
                self.sleep(self._delay(attempt, retry_after_ms))
        raise FetchError(f"{payload['url']}: failed after {self.max_retries + 1} attempts ({last_error})")

    def _delay(self, attempt, retry_after_ms):
        if retry_after_ms:
            try:
                return float(retry_after_ms) / 1000
            except ValueError:
                pass
        return self.backoff * 2 ** attempt * (1 + random.random() / 2)
