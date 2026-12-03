"""Offline tests for steam.fetch.players (no network)."""

from steam.fetch import players as fp


def ok(count):
    return 200, {"response": {"player_count": count, "result": 1}}


def test_parse_player_count():
    assert fp.parse_player_count(*ok(16676)) == (16676, False)
    assert fp.parse_player_count(*ok(0)) == (0, False)
    assert fp.parse_player_count(404, {"response": {"result": 42}}) == (None, False)
    assert fp.parse_player_count(200, {"response": {"result": 42}}) == (None, False)
    assert fp.parse_player_count(429, None) == (None, True)
    assert fp.parse_player_count(503, None) == (None, True)
    assert fp.parse_player_count(None, None) == (None, True)


def make(responses):
    calls, sleeps = [], []

    def getter(url, params):
        calls.append(params["appid"])
        r = responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    fetch = fp.make_fetcher(getter, min_interval=0, sleep=sleeps.append, clock=lambda: 0.0)
    return fetch, calls, sleeps


def test_fetch_retries_then_succeeds():
    fetch, calls, sleeps = make([(503, None), OSError("down"), ok(42)])
    assert fetch(10) == 42
    assert calls == [10, 10, 10]
    assert sleeps == list(fp.RETRY_DELAYS[:2])


def test_fetch_gives_up_after_retries():
    fetch, calls, _ = make([(429, None)] * (len(fp.RETRY_DELAYS) + 1))
    assert fetch(10) is None
    assert len(calls) == len(fp.RETRY_DELAYS) + 1


def test_fetch_404_not_retried():
    fetch, calls, _ = make([(404, {"response": {"result": 42}})])
    assert fetch(10) is None
    assert calls == [10]


def test_add_players():
    doc = {"games": [{"appid": 1}, {"appid": 2}, {"appid": 3}]}
    counts = {1: 500, 2: None, 3: 0}
    fp.add_players(doc, counts.get)
    assert [g["players_now"] for g in doc["games"]] == [500, None, 0]
    assert doc["players_missing"] == 1
    assert doc["players_fetched_at"]
