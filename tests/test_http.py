import http.client
import io
import json
import urllib.error

import pytest

from nature.sources.http import (
    LiveTransport,
    MissingFixture,
    NetworkError,
    RecordedTransport,
    RecordingTransport,
    fixture_key,
)

BACKOFF = (2, 4, 8, 16, 32)


def HTTPError(code, headers=None):
    return urllib.error.HTTPError("https://x", code, "err", headers or {}, io.BytesIO(b""))


class _Response:
    def __init__(self, body=b"", status=200):
        self._body, self.status = body, status

    def read(self, *args):
        return self._body

    def getcode(self):
        return self.status

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def ok(payload):
    return _Response(json.dumps(payload).encode())


def fake_opener(outcomes):
    queue = list(outcomes)
    seen = []

    def opener(request, timeout=None):
        seen.append((request, timeout))
        outcome = queue.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome

    opener.seen = seen
    return opener


def always_ok(request, timeout=None):
    return ok({})


class FakeClock:
    def __init__(self):
        self.t = 1000.0
        self.start = self.t

    def now(self):
        return self.t

    def sleep(self, seconds):
        self.t += seconds

    @property
    def elapsed(self):
        return self.t - self.start


class StubTransport:
    def __init__(self, payload, status=200):
        self.payload, self.status = payload, status

    def get_json(self, url, params=None, headers=None, retries=None):
        return self.payload

    def head(self, url):
        return self.status

    def get_status(self, url):
        return self.status + 1


def backoffs(waits):
    return [w for w in waits if w in BACKOFF]


def test_live_transport_retries_on_429_then_succeeds():
    clock = FakeClock()
    calls = fake_opener([HTTPError(429), HTTPError(503), ok({"results": []})])
    waits = []

    def sleep(s):
        waits.append(s)
        clock.sleep(s)

    t = LiveTransport(sleep=sleep, opener=calls, now=clock.now)
    assert t.get_json("https://api.inaturalist.org/v1/taxa/1") == {"results": []}
    assert backoffs(waits) == [2, 4]


def test_live_transport_gives_up_after_retries():
    waits = []
    clock = FakeClock()

    def sleep(s):
        waits.append(s)
        clock.sleep(s)

    opener = fake_opener([HTTPError(429)] * 6)
    t = LiveTransport(retries=5, sleep=sleep, opener=opener, now=clock.now)
    with pytest.raises(NetworkError):
        t.get_json("https://api.inaturalist.org/v1/taxa/1")
    assert len(opener.seen) == 6
    assert backoffs(waits) == [2, 4, 8, 16, 32]


@pytest.mark.parametrize(
    ("retry_after", "expected"), [("30", 30), ("600", 120), ("1", 2), ("soon", 2)]
)
def test_live_transport_honours_retry_after_capped(retry_after, expected):
    waits = []
    opener = fake_opener([HTTPError(429, {"Retry-After": retry_after}), ok({})])
    t = LiveTransport(sleep=waits.append, opener=opener, now=lambda: 0.0, per_minute=10**9)
    assert t.get_json("https://x/1") == {}
    assert max(waits) == expected  # jamais moins que la reprise normale, jamais plus de 120 s


def test_live_transport_retries_on_timeout_and_url_error():
    clock = FakeClock()
    opener = fake_opener([TimeoutError(), urllib.error.URLError("down"), ok([1])])
    t = LiveTransport(sleep=clock.sleep, opener=opener, now=clock.now)
    assert t.get_json("https://x/1") == [1]


def test_live_transport_does_not_retry_a_404():
    opener = fake_opener([HTTPError(404), ok({})])
    t = LiveTransport(sleep=lambda s: None, opener=opener)
    with pytest.raises(NetworkError):
        t.get_json("https://x/1")
    assert len(opener.seen) == 1


def test_live_transport_spaces_requests_to_45_per_minute():
    clock = FakeClock()
    t = LiveTransport(per_minute=45, sleep=clock.sleep, opener=always_ok, now=clock.now)
    for _ in range(3):
        t.get_json("https://x/1")
    assert clock.elapsed >= 2 * 60 / 45


def test_live_transport_sends_params_user_agent_and_timeout():
    opener = fake_opener([ok({})])
    LiveTransport(sleep=lambda s: None, opener=opener).get_json("https://x/y", {"b": 2, "a": 1})
    request, timeout = opener.seen[0]
    assert request.full_url == "https://x/y?a=1&b=2"
    assert request.get_header("User-agent").startswith("nature-deck/0.1")
    assert timeout == 60


def test_live_head_returns_the_status_and_zero_when_unreachable():
    ok_opener = fake_opener([_Response(status=200)])
    t = LiveTransport(sleep=lambda s: None, opener=ok_opener)
    assert t.head("https://x/p.jpg") == 200
    assert ok_opener.seen[0][0].get_method() == "HEAD"
    missing = fake_opener([HTTPError(404)])
    assert LiveTransport(sleep=lambda s: None, opener=missing).head("https://x/gone.jpg") == 404
    down = fake_opener([urllib.error.URLError("down")] * 6)
    assert LiveTransport(sleep=lambda s: None, opener=down).head("https://x/p.jpg") == 0


def test_recorded_transport_round_trip(tmp_path):
    rec = RecordingTransport(StubTransport({"a": 1}), tmp_path)
    assert rec.get_json("https://x/y", {"b": 2, "a": 1}) == {"a": 1}
    assert RecordedTransport(tmp_path).get_json("https://x/y", {"a": 1, "b": 2}) == {"a": 1}


def test_recorded_head_round_trip(tmp_path):
    rec = RecordingTransport(StubTransport({}, status=404), tmp_path)
    assert rec.head("https://x/p.jpg") == 404
    assert RecordedTransport(tmp_path).head("https://x/p.jpg") == 404


def test_get_status_uses_get_and_is_recorded_apart_from_head(tmp_path):
    opener = fake_opener([_Response(status=200)])
    assert LiveTransport(sleep=lambda s: None, opener=opener).get_status("https://x/p") == 200
    assert opener.seen[0][0].get_method() == "GET"
    gone = fake_opener([HTTPError(404)])
    assert LiveTransport(sleep=lambda s: None, opener=gone).get_status("https://x/p") == 404
    down = fake_opener([urllib.error.URLError("down")] * 6)
    assert LiveTransport(sleep=lambda s: None, opener=down).get_status("https://x/p") == 0
    rec = RecordingTransport(StubTransport({}, status=404), tmp_path)
    assert rec.head("https://x/p") == 404 and rec.get_status("https://x/p") == 405
    replay = RecordedTransport(tmp_path)
    assert replay.head("https://x/p") == 404 and replay.get_status("https://x/p") == 405


def test_recorded_transport_missing_names_the_url(tmp_path):
    with pytest.raises(MissingFixture, match="https://x/z"):
        RecordedTransport(tmp_path).get_json("https://x/z")


def test_fixture_key_is_stable_and_order_independent():
    forward = fixture_key("https://x/y", {"b": 2, "a": 1})
    assert forward == fixture_key("https://x/y", {"a": 1, "b": 2})
    assert fixture_key("https://x/y", None) != fixture_key("https://x/y", {"a": 1})
    assert len(fixture_key("https://x/y", None)) == 16


def test_live_transport_retries_a_truncated_body():
    clock = FakeClock()
    opener = fake_opener(
        [http.client.IncompleteRead(b"{"), http.client.HTTPException("bad"), ok([1])]
    )
    t = LiveTransport(sleep=clock.sleep, opener=opener, now=clock.now)
    assert t.get_json("https://x/1") == [1]
    assert len(opener.seen) == 3


def test_live_transport_gives_up_on_a_truncated_body():
    opener = fake_opener([http.client.IncompleteRead(b"{")] * 6)
    t = LiveTransport(retries=5, sleep=lambda s: None, opener=opener)
    with pytest.raises(NetworkError):
        t.get_json("https://x/1")
    assert len(opener.seen) == 6


def test_live_transport_raises_network_error_on_invalid_json():
    opener = fake_opener([_Response(b"<html>oops</html>"), ok({})])
    t = LiveTransport(sleep=lambda s: None, opener=opener)
    with pytest.raises(NetworkError, match="https://x/1"):
        t.get_json("https://x/1")
    assert len(opener.seen) == 1


def test_live_transport_sends_custom_headers():
    opener = fake_opener([ok({})])
    LiveTransport(sleep=lambda s: None, opener=opener).get_json(
        "https://x/y", headers={"Accept": "application/sparql-results+json"}
    )
    request, _ = opener.seen[0]
    assert request.get_header("Accept") == "application/sparql-results+json"
    assert request.get_header("User-agent").startswith("nature-deck/0.1")


def test_user_agent_has_no_personal_handle_and_cannot_be_overridden():
    opener = fake_opener([ok({})])
    LiveTransport(sleep=lambda s: None, opener=opener).get_json(
        "https://x/y", headers={"User-Agent": "someone-else"}
    )
    request, _ = opener.seen[0]
    assert request.get_header("User-agent") == "nature-deck/0.1"
    assert "github" not in request.get_header("User-agent").lower()


def test_live_transport_retries_argument_overrides_the_default():
    opener = fake_opener([HTTPError(429)] * 6)
    t = LiveTransport(retries=5, sleep=lambda s: None, opener=opener)
    with pytest.raises(NetworkError):
        t.get_json("https://x/y", retries=1)
    assert len(opener.seen) == 2
