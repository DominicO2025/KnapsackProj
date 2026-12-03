"""Offline tests for steam.fetch.snapshot (no network)."""

import json
from pathlib import Path

import pytest

from steam.fetch import snapshot as fs

FIX = Path(__file__).parent / "fixtures"


def load(name):
    return json.loads((FIX / name).read_text())


@pytest.fixture(scope="module")
def search_page():
    return load("search_page.json")


@pytest.fixture(scope="module")
def rows(search_page):
    return fs.parse_search_html(search_page["results_html"])


# ---------------------------------------------------------------- row parser

def test_parses_every_row(rows):
    assert len(rows) == 100


def test_first_row_fields(rows):
    r = rows[0]
    assert r["kind"] == "app"
    assert r["appid"] == 2272360
    assert r["name"] == "Warhammer 40,000: Dawn of War IV"
    assert r["descids"] == [2, 5]
    assert r["review_label"] == "Very Positive"
    assert r["review_pct"] == 86
    assert r["review_count"] == 2560
    assert r["search_final_cents"] == 5399
    assert r["search_original_cents"] == 5999
    assert r["search_discount_pct"] == 10


def test_bundle_rows_skipped(rows):
    bundles = [r for r in rows if r["kind"] == "bundle"]
    assert len(bundles) == 3
    assert all("appid" not in r for r in bundles)


def test_missing_tooltip(rows):
    r = next(r for r in rows if r["kind"] == "app" and r["appid"] == 4452700)
    assert r["review_pct"] is None and r["review_count"] is None and r["review_label"] is None
    assert fs.evaluate_row(r, 50) == "no_reviews"


def test_rows_without_descids_are_empty(rows):
    apps = [r for r in rows if r["kind"] == "app"]
    assert any(r["descids"] == [] for r in apps)
    assert any(r["descids"] == [1, 5] for r in apps)


def test_html_entities_unescaped():
    row = (
        '<a href="x" data-ds-appid="42" class="search_result_row ">'
        '<span class="title">Tom &amp; Jerry&#39;s &quot;Game&quot;</span>'
        '<span class="search_review_summary mixed" data-tooltip-html="Mixed&lt;br&gt;'
        '55% of the 1,234,567 user reviews for this game are positive."></span>'
        '<div class="search_price_discount_combined responsive_secondrow" data-price-final="499">'
        '<div class="discount_block" data-discount="50"><div class="discount_original_price">$9.99</div>'
        '<div class="discount_final_price">$4.99</div></div></div></a>'
    )
    r = fs.parse_row(row)
    assert r["name"] == "Tom & Jerry's \"Game\""
    assert r["review_label"] == "Mixed"
    assert (r["review_pct"], r["review_count"]) == (55, 1234567)
    assert (r["search_final_cents"], r["search_original_cents"], r["search_discount_pct"]) == (499, 999, 50)


def test_bundleid_row_is_bundle():
    row = '<a data-ds-bundleid="123" data-ds-appid="5" class="search_result_row"></a>'
    assert fs.parse_row(row)["kind"] == "bundle"
    row = '<a data-ds-appid="5,6" class="search_result_row"></a>'
    assert fs.parse_row(row)["kind"] == "bundle"


def test_money_to_cents():
    assert fs._money_to_cents("$1,299.99") == 129999
    assert fs._money_to_cents("$5") == 500
    assert fs._money_to_cents("Free") is None


# ---------------------------------------------------------------- NSFW / age

@pytest.mark.parametrize(
    "value,expected",
    [(0, 0), (17, 17), ("18", 18), ("18+", 18), (" 16 ", 16), ("", 0), (None, 0),
     ("eighteen", None), ("18-21", None), ([18], None), (True, None)],
)
def test_parse_required_age(value, expected):
    assert fs.parse_required_age(value) == expected


@pytest.mark.parametrize(
    "value,gated",
    [(0, False), (17, False), ("17", False), (18, True), ("18", True), ("18+", True),
     (21, True), ("adults", True)],
)
def test_age_gate(value, gated):
    assert fs.is_age_gated(value) is gated


@pytest.mark.parametrize(
    "ids,nsfw",
    [([], False), ([2, 5], False), ([1], True), ([1, 2, 5], True), ([3], True), ([4, 5], True)],
)
def test_nsfw_descriptor(ids, nsfw):
    assert fs.has_nsfw_descriptor(ids) is nsfw


def test_search_prefilter_drops_nsfw_descids(rows):
    r = next(r for r in rows if r["kind"] == "app" and 1 in r["descids"])
    assert fs.evaluate_row(r, 0) == "nsfw_descriptor"


def test_low_reviews():
    r = {"kind": "app", "appid": 1, "descids": [], "review_pct": 90, "review_count": 49,
         "search_final_cents": 100}
    assert fs.evaluate_row(r, 50) == "low_reviews"
    assert fs.evaluate_row(r, 49) is None


# ---------------------------------------------------------------- appdetails

def test_trim_clean_game():
    d = fs.trim_appdetails(620, load("appdetails_620.json"))
    assert d["success"] and d["type"] == "game" and d["name"] == "Portal 2"
    assert d["content_descriptors"] == []
    assert d["price_overview"]["final"] == 999
    assert d["header_image"].startswith("https://")


def test_trim_nsfw_game_dropped():
    d = fs.trim_appdetails(1091500, load("appdetails_1091500.json"))
    assert d["content_descriptors"] == [1, 2, 5]
    row = {"kind": "app", "appid": 1091500, "name": "Cyberpunk 2077", "descids": [],
           "review_pct": 80, "review_count": 1000, "review_label": "Very Positive"}
    game, reason = fs.build_game(row, d)
    assert game is None and reason == "nsfw_descriptor"


def test_trim_bad_payloads():
    assert fs.trim_appdetails(5, None) is None
    assert fs.trim_appdetails(5, {"6": {"success": True}}) is None
    assert fs.trim_appdetails(5, {"5": {"success": False}}) == {"success": False}


def _details(**kw):
    base = {"success": True, "type": "game", "name": "X", "required_age": 0, "is_free": False,
            "header_image": "https://img/x.jpg", "content_descriptors": [],
            "price_overview": {"currency": "USD", "initial": 2000, "final": 500, "discount_percent": 75}}
    base.update(kw)
    return base


ROW = {"kind": "app", "appid": 7, "name": "Seven", "descids": [], "review_pct": 90,
       "review_count": 1001, "review_label": "Very Positive"}


@pytest.mark.parametrize(
    "details,reason",
    [(None, "appdetails_failure"), ({"success": False}, "appdetails_failure"),
     (_details(type="dlc"), "not_game"), (_details(required_age="18"), "age_gate"),
     (_details(required_age="?"), "age_gate"), (_details(content_descriptors=[3]), "nsfw_descriptor"),
     (_details(price_overview=None), "no_price"), (_details(is_free=True), "no_price"),
     (_details(price_overview={"initial": 0, "final": 0, "discount_percent": 0}), "no_price")],
)
def test_build_game_drops(details, reason):
    assert fs.build_game(ROW, details) == (None, reason)


def test_build_game_ok():
    game, reason = fs.build_game(ROW, _details(content_descriptors=[2, 5]))
    assert reason is None
    assert game == {
        "appid": 7, "name": "Seven", "price_cents": 500, "original_cents": 2000, "discount_pct": 75,
        "review_pct": 90, "review_count": 1001, "review_positive": 901,
        "review_label": "Very Positive", "header_image": "https://img/x.jpg",
        "required_age": 0, "content_descriptors": [2, 5],
    }


# ---------------------------------------------------------------- builder

def fake_fetchers(search_page, real_details):
    calls = {"search": [], "details": []}

    def fetch_search(start):
        calls["search"].append(start)
        if start == 0:
            return search_page
        if start == 100:  # second page repeats the first: everything is a duplicate
            return search_page
        return {"success": 1, "results_html": "", "total_count": search_page["total_count"]}

    def fetch_details(appid):
        calls["details"].append(appid)
        if appid in real_details:
            return real_details[appid]
        return _details(name=f"app{appid}")

    return fetch_search, fetch_details, calls


def test_build_snapshot(search_page, rows):
    real = {a: fs.trim_appdetails(a, load(f"appdetails_{a}.json")) for a in (620, 1091500)}
    fetch_search, fetch_details, calls = fake_fetchers(search_page, real)
    saves = []
    doc = fs.build_snapshot(fetch_search, fetch_details, target=10_000, min_reviews=50,
                            on_save=saves.append, snap_date="2026-12-02", save_every=10)

    assert set(doc) == {"date", "fetched_at", "currency", "country", "min_reviews",
                        "order", "review_source", "drops", "games"}
    assert doc["order"] == "topsellers"
    assert doc["date"] == "2026-12-02" and doc["currency"] == "USD" and doc["country"] == "us"
    games = doc["games"]
    appids = [g["appid"] for g in games]
    assert len(appids) == len(set(appids))
    # search order preserved
    order = [r["appid"] for r in rows if r["kind"] == "app"]
    assert appids == [a for a in order if a in set(appids)]
    # no NSFW
    assert all(not fs.has_nsfw_descriptor(g["content_descriptors"]) for g in games)
    assert all(g["review_count"] >= 50 and g["price_cents"] > 0 for g in games)
    # prefilter: appdetails only called for rows that passed the search-side checks
    passed = [r["appid"] for r in rows if fs.evaluate_row(r, 50) is None]
    assert calls["details"] == passed
    drops = doc["drops"]
    assert drops["bundle"] == 6  # 3 per page, two pages
    assert drops["duplicate"] == 97
    assert drops["nsfw_descriptor"] >= 1
    total_rows = 200
    assert sum(drops.values()) + len(games) == total_rows
    # incremental saves happened, last save is the final doc
    assert len(saves) >= 2 and saves[-1]["games"] == games
    json.dumps(doc)  # serialisable


def test_build_snapshot_stops_at_target(search_page):
    fetch_search, fetch_details, calls = fake_fetchers(search_page, {})
    doc = fs.build_snapshot(fetch_search, fetch_details, target=5, min_reviews=50)
    assert len(doc["games"]) == 5
    assert len(calls["details"]) == 5
    assert calls["search"] == [0]


def test_build_snapshot_max_pages(search_page):
    fetch_search, fetch_details, calls = fake_fetchers(search_page, {})
    fs.build_snapshot(fetch_search, fetch_details, target=10_000, max_pages=1)
    assert calls["search"] == [0]


# ---------------------------------------------------------------- client

def test_client_retries_caches_and_throttles(tmp_path):
    payload = load("appdetails_620.json")
    responses = [(429, None), (200, {"620": None}), (200, payload)]
    seen = []

    def getter(url, params):
        seen.append(params["appids"])
        return responses.pop(0)

    sleeps = []
    now = [0.0]
    client = fs.SteamClient(getter=getter, cache_dir=tmp_path, min_interval=1.6,
                            backoff_base=1.0, sleep=lambda s: sleeps.append(s) or now.__setitem__(0, now[0] + s),
                            clock=lambda: now[0])
    d = client.appdetails(620)
    assert d["name"] == "Portal 2" and seen == [620, 620, 620]
    assert json.loads((tmp_path / "620.json").read_text()) == d
    # second call served from cache, no new request
    assert client.appdetails(620) == d and len(seen) == 3
    assert client.cache_hits == 1


def test_client_gives_up(tmp_path):
    client = fs.SteamClient(getter=lambda u, p: (503, None), cache_dir=tmp_path, max_retries=2,
                            min_interval=0, sleep=lambda s: None)
    assert client.appdetails(5) is None
    assert not (tmp_path / "5.json").exists()
    assert client.requests_made == 3


def test_client_throttle_interval():
    now = [0.0]
    sleeps = []

    def sleep(s):
        sleeps.append(s)
        now[0] += s

    client = fs.SteamClient(getter=lambda u, p: (200, {"success": 1, "results_html": ""}),
                            cache_dir=None, min_interval=1.6, sleep=sleep, clock=lambda: now[0])
    client.search_page(0)
    client.search_page(100)
    assert sleeps == [pytest.approx(1.6)]


@pytest.mark.parametrize("order, expected", [("topsellers", "topsellers"), ("relevance", None)])
def test_search_order(order, expected):
    seen = []

    def getter(url, params):
        seen.append(params)
        return 200, {"success": 1, "results_html": ""}

    fs.SteamClient(getter=getter, cache_dir=None, min_interval=0, order=order).search_page(0)
    assert seen[0].get("filter") == expected
    assert seen[0]["specials"] == 1


def test_bad_order_rejected():
    with pytest.raises(ValueError):
        fs.SteamClient(order="cheapest")


def test_cli_defaults(monkeypatch):
    captured = {}
    monkeypatch.setattr(fs, "build_snapshot", lambda *a, **k: captured.update(k) or
                        {"games": [], "drops": {}})
    monkeypatch.setattr(fs, "ensure_gitignore", lambda root: None)
    fs.main(["--skip-players", "--out", "/dev/null"])
    assert captured["target"] == 1000
    assert captured["min_reviews"] == 1000
    assert captured["order"] == "topsellers"
