import io
import urllib.error

import pytest

from ingestion import openf1


@pytest.fixture
def api(monkeypatch):
    """Replace the network with a list of canned replies, and skip the waiting."""
    replies, calls = [], []

    def urlopen(request, timeout):
        calls.append(request.full_url)
        reply = replies.pop(0)
        if isinstance(reply, int):
            raise urllib.error.HTTPError(request.full_url, reply, "error", {}, None)
        return io.BytesIO(reply)

    monkeypatch.setattr(openf1.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(openf1.time, "sleep", lambda seconds: None)
    return replies, calls


def test_saves_the_exact_reply_and_does_not_download_it_twice(api, tmp_path):
    replies, calls = api
    body = b'[ {"lap_number": 1} ]'
    replies.append(body)
    path = openf1.save("laps", "session_key", 1, tmp_path)
    openf1.save("laps", "session_key", 1, tmp_path)
    assert path.read_bytes() == body
    assert len(calls) == 1


def test_retries_when_rate_limited(api):
    replies, calls = api
    replies += [429, b'[{"a": 1}]']
    assert openf1.fetch("laps", "session_key", 1) == b'[{"a": 1}]'
    assert len(calls) == 2


@pytest.mark.parametrize("reply, error", [(500, urllib.error.HTTPError), (b"[]", ValueError)])
def test_a_bad_reply_fails_and_saves_nothing(api, tmp_path, reply, error):
    replies, _ = api
    replies.append(reply)
    with pytest.raises(error):
        openf1.save("laps", "session_key", 1, tmp_path)
    assert not list(tmp_path.rglob("*.*"))
