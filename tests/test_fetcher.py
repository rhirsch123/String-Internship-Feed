import pytest
import requests

from src.fetcher import STRING_URL, FetchError, Fetcher, RequestCapExceeded


class FakeResponse:
    def __init__(self, status=200, body=None, headers=None):
        self.status_code = status
        self._body = body if body is not None else {}
        self.headers = headers or {}
        self.text = str(self._body)

    def json(self):
        return self._body


def ok(data, status=200):
    return FakeResponse(200, {"statusCode": status, "headers": {}, "data": data, "finalUrl": "x"})


class FakeSession:
    """Returns queued responses in order; an Exception in the queue is raised."""

    def __init__(self, *responses):
        self.queue = list(responses)
        self.calls = []

    def post(self, url, json=None, headers=None, timeout=None):
        self.calls.append({"url": url, "json": json, "headers": headers})
        item = self.queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def make(tmp_path, *responses, **kwargs):
    session = FakeSession(*responses)
    sleeps = []
    fetcher = Fetcher(api_key="test-key", cache_dir=tmp_path / "cache", session=session,
                      sleep=sleeps.append, **kwargs)
    return fetcher, session, sleeps


def test_success_sends_auth_and_returns_data(tmp_path):
    fetcher, session, _ = make(tmp_path, ok({"jobs": [1, 2]}))
    assert fetcher.fetch("https://example.com/a") == {"jobs": [1, 2]}
    assert fetcher.requests_made == 1
    call = session.calls[0]
    assert call["url"] == STRING_URL
    assert call["headers"] == {"Authorization": "Bearer test-key"}
    assert call["json"] == {"url": "https://example.com/a"}


def test_post_payload_includes_method_and_body(tmp_path):
    fetcher, session, _ = make(tmp_path, ok("x"))
    fetcher.fetch("https://example.com/a", method="post", body={"offset": 0})
    assert session.calls[0]["json"] == {"url": "https://example.com/a", "method": "POST", "body": {"offset": 0}}


def test_cache_hit_does_not_count_or_call(tmp_path):
    fetcher, session, _ = make(tmp_path, ok({"a": 1}))
    fetcher.fetch("https://example.com/a")
    assert fetcher.fetch("https://example.com/a") == {"a": 1}
    assert fetcher.requests_made == 1
    assert fetcher.cache_hits == 1
    assert len(session.calls) == 1


def test_cache_persists_across_instances(tmp_path):
    make(tmp_path, ok({"a": 1}))[0].fetch("https://example.com/a")
    fetcher, session, _ = make(tmp_path)
    assert fetcher.fetch("https://example.com/a") == {"a": 1}
    assert fetcher.requests_made == 0 and session.calls == []


def test_different_bodies_have_different_cache_keys(tmp_path):
    fetcher, _, _ = make(tmp_path, ok("p0"), ok("p1"))
    assert fetcher.fetch("https://e.com/l", method="POST", body={"offset": 0}) == "p0"
    assert fetcher.fetch("https://e.com/l", method="POST", body={"offset": 20}) == "p1"
    assert fetcher.requests_made == 2


def test_cap_enforced_before_sending(tmp_path):
    fetcher, session, _ = make(tmp_path, ok(1), ok(2), ok(3), max_requests=2)
    fetcher.fetch("https://e.com/1")
    fetcher.fetch("https://e.com/2")
    with pytest.raises(RequestCapExceeded):
        fetcher.fetch("https://e.com/3")
    assert len(session.calls) == 2


def test_cap_counts_retries(tmp_path):
    fetcher, session, _ = make(tmp_path, FakeResponse(503), FakeResponse(503), ok(1), max_requests=2)
    with pytest.raises(RequestCapExceeded):
        fetcher.fetch("https://e.com/1")
    assert len(session.calls) == 2


def test_429_honors_retry_after_ms_then_succeeds(tmp_path):
    fetcher, _, sleeps = make(tmp_path, FakeResponse(429, headers={"Retry-After-Ms": "250"}), ok("done"))
    assert fetcher.fetch("https://e.com/1") == "done"
    assert sleeps == [0.25]
    assert fetcher.requests_made == 2


def test_5xx_retries_with_backoff_then_succeeds(tmp_path):
    fetcher, _, sleeps = make(tmp_path, FakeResponse(502), FakeResponse(503), ok("done"))
    assert fetcher.fetch("https://e.com/1") == "done"
    assert len(sleeps) == 2 and sleeps[1] > sleeps[0] >= 1.0


def test_retries_exhausted_raises_and_does_not_cache(tmp_path):
    fetcher, session, sleeps = make(tmp_path, *[FakeResponse(500)] * 4, max_retries=3)
    with pytest.raises(FetchError, match="failed after 4 attempts"):
        fetcher.fetch("https://e.com/1")
    assert len(session.calls) == 4 and len(sleeps) == 3
    assert not list((tmp_path / "cache").glob("*.json"))


@pytest.mark.parametrize("status", [401, 402, 403])
def test_auth_and_billing_errors_not_retried(tmp_path, status):
    fetcher, session, sleeps = make(tmp_path, FakeResponse(status))
    with pytest.raises(FetchError):
        fetcher.fetch("https://e.com/1")
    assert len(session.calls) == 1 and sleeps == []


def test_destination_404_raises_without_retry_or_cache(tmp_path):
    fetcher, session, _ = make(tmp_path, ok("not found", status=404))
    with pytest.raises(FetchError, match="404"):
        fetcher.fetch("https://e.com/1")
    assert len(session.calls) == 1
    assert not list((tmp_path / "cache").glob("*.json"))


def test_destination_503_in_envelope_is_retried(tmp_path):
    fetcher, _, _ = make(tmp_path, ok("busy", status=503), ok("fine"))
    assert fetcher.fetch("https://e.com/1") == "fine"
    assert fetcher.requests_made == 2


def test_network_error_is_retried(tmp_path):
    fetcher, _, _ = make(tmp_path, requests.ConnectionError("boom"), ok("fine"))
    assert fetcher.fetch("https://e.com/1") == "fine"


def test_corrupt_cache_entry_is_refetched(tmp_path):
    fetcher, session, _ = make(tmp_path, ok("fresh"), ok("fresh2"))
    fetcher.fetch("https://e.com/1")
    (path,) = (tmp_path / "cache").glob("*.json")
    path.write_text("{not json")
    assert fetcher.fetch("https://e.com/1") == "fresh2"
    assert len(session.calls) == 2


def test_missing_api_key_raises(tmp_path, monkeypatch):
    monkeypatch.delenv("STRING_API_KEY", raising=False)
    with pytest.raises(FetchError, match="STRING_API_KEY"):
        Fetcher(cache_dir=tmp_path)


def test_api_key_read_from_env(tmp_path, monkeypatch):
    monkeypatch.setenv("STRING_API_KEY", "env-key")
    assert Fetcher(cache_dir=tmp_path).api_key == "env-key"

