import json
import os

import pytest

from steam.app.server import create_app
from steam.lib.scoring import review_score

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "app_snapshot.json")


@pytest.fixture
def client():
    return create_app(snapshot_path=FIXTURE).test_client()


@pytest.fixture
def fixture_games():
    with open(FIXTURE, encoding="utf-8") as f:
        return json.load(f)["games"]


def test_index_serves_page_with_budget_input(client):
    res = client.get("/")
    assert res.status_code == 200
    html = res.get_data(as_text=True)
    assert 'id="budget"' in html
    assert 'for="budget"' in html and 'id="pin-input"' in html
    assert 'inputmode="decimal"' in html


def test_games_returns_all_sorted_by_score(client, fixture_games):
    data = client.get("/api/games").get_json()
    assert data["date"] == "2026-11-28"
    assert data["count"] == len(fixture_games) == len(data["games"])
    assert {g["appid"] for g in data["games"]} == {g["appid"] for g in fixture_games}
    scores = [g["score"] for g in data["games"]]
    assert scores == sorted(scores, reverse=True)
    raw = {g["appid"]: g for g in fixture_games}
    for g in data["games"]:
        r = raw[g["appid"]]
        assert g["score"] == review_score(r["review_positive"], r["review_count"])
        assert g["header_image"] == r["header_image"]


def test_solve_respects_budget(client):
    res = client.get("/api/solve?budget=30")
    assert res.status_code == 200
    data = res.get_json()
    assert data["budget_cents"] == 3000
    chosen = data["chosen"]
    assert chosen
    spent = sum(g["price_cents"] for g in chosen)
    assert spent <= 3000
    assert data["spent_cents"] == spent
    assert data["total_score"] == sum(g["score"] for g in chosen)
    assert data["solver_pool"] == 8
    assert data["elapsed_ms"] >= 0
    scores = [g["score"] for g in chosen]
    assert scores == sorted(scores, reverse=True)


def test_solve_is_optimal_on_fixture(client, fixture_games):
    from itertools import combinations
    vals = [(review_score(g["review_positive"], g["review_count"]), g["price_cents"]) for g in fixture_games]
    best = max(
        sum(v for v, _ in combo)
        for r in range(len(vals) + 1)
        for combo in combinations(vals, r)
        if sum(w for _, w in combo) <= 3000
    )
    assert client.get("/api/solve?budget=30").get_json()["total_score"] == best


def test_solve_cached_per_budget(client):
    first = client.get("/api/solve?budget=60").get_json()
    second = client.get("/api/solve?budget=60.00").get_json()
    assert first["cached"] is False and second["cached"] is True
    assert first["chosen"] == second["chosen"]


def test_solve_uses_only_dp(client):
    data = client.get("/api/solve?budget=100").get_json()
    assert data["methods"] == ["dp"]
    assert set(data["ops"]) == {"dp"}
    assert "greedy_total_score" not in data
    assert sum(g["price_cents"] for g in data["chosen"]) == data["spent_cents"] <= 10000


def test_tiny_budget_chooses_nothing(client):
    data = client.get("/api/solve?budget=1").get_json()
    assert data["chosen"] == []
    assert data["spent_cents"] == 0
    assert data["cheapest_cents"] == 199


def test_solver_limit_caps_pool(fixture_games):
    client = create_app(snapshot_path=FIXTURE, solver_limit=3).test_client()
    data = client.get("/api/solve?budget=100").get_json()
    assert data["solver_pool"] == 3
    assert len(data["chosen"]) <= 3


@pytest.mark.parametrize("budget", ["abc", "-5", "0", "1000", "100.01", "", "nan", "inf"])
def test_invalid_budgets_rejected(client, budget):
    res = client.get(f"/api/solve?budget={budget}")
    assert res.status_code == 400
    assert res.get_json()["error"]


def test_missing_budget_rejected(client):
    assert client.get("/api/solve").status_code == 400


@pytest.mark.parametrize("path, mimetype, marker", [
    ("/static/styles.css", "text/css", ".card"),
    ("/static/app.js", "javascript", "/api/solve"),
])
def test_static_assets_served(client, path, mimetype, marker):
    res = client.get(path)
    assert res.status_code == 200
    assert mimetype in res.mimetype
    assert marker in res.get_data(as_text=True)


def test_index_has_no_inline_styles_or_scripts(client):
    import re
    html = client.get("/").get_data(as_text=True)
    assert '<link rel="stylesheet" href="/static/styles.css">' in html
    assert '<script src="/static/app.js" defer></script>' in html
    assert "<style" not in html
    assert not re.search(r"\sstyle=", html)
    assert not re.search(r"<script(?![^>]*\ssrc=)[^>]*>", html)
    assert not re.search(r"\son[a-z]+\s*=", html)


def test_scores_use_players_when_snapshot_has_them(tmp_path, fixture_games):
    from steam.lib.scoring import value_score
    doc = json.load(open(FIXTURE))
    for i, g in enumerate(doc["games"]):
        g["players_now"] = 10 ** (i % 5)
    path = tmp_path / "snapshot_2026-01-01.json"
    path.write_text(json.dumps(doc))
    data = create_app(str(path)).test_client().get("/api/games").get_json()
    raw = {g["appid"]: g for g in doc["games"]}
    for card in data["games"]:
        r = raw[card["appid"]]
        assert card["score"] == value_score(r["review_positive"], r["review_count"], r["players_now"])


def test_cards_include_players_now(tmp_path):
    doc = json.load(open(FIXTURE))
    for g in doc["games"]:
        g["players_now"] = 1234
    path = tmp_path / "snapshot_2026-01-01.json"
    path.write_text(json.dumps(doc))
    c = create_app(str(path)).test_client()
    assert all(g["players_now"] == 1234 for g in c.get("/api/games").get_json()["games"])
    chosen = c.get("/api/solve?budget=30").get_json()["chosen"]
    assert chosen and all(g["players_now"] == 1234 for g in chosen)


# ---------------------------------------------------------------- pinning

def test_pinned_games_always_included_and_optimal(client, fixture_games):
    from itertools import combinations
    games = sorted(fixture_games, key=lambda g: -g["price_cents"])
    pin = games[0]  # the priciest game, which the plain solve might skip
    budget = 3000
    assert pin["price_cents"] <= budget
    data = client.get(f"/api/solve?budget=30&pin={pin['appid']}").get_json()
    chosen = data["chosen"]
    assert chosen[0]["appid"] == pin["appid"] and chosen[0]["pinned"] is True
    assert data["pinned"] == [pin["appid"]]
    assert data["spent_cents"] == sum(g["price_cents"] for g in chosen) <= budget
    assert data["total_score"] == sum(g["score"] for g in chosen)
    # best set that contains the pinned game, by brute force
    score = {g["appid"]: review_score(g["review_positive"], g["review_count"]) for g in fixture_games}
    others = [g for g in fixture_games if g["appid"] != pin["appid"]]
    left = budget - pin["price_cents"]
    best = max(sum(score[g["appid"]] for g in combo)
               for r in range(len(others) + 1) for combo in combinations(others, r)
               if sum(g["price_cents"] for g in combo) <= left)
    assert data["total_score"] == score[pin["appid"]] + best


def test_pins_that_use_whole_budget(client, fixture_games):
    g = fixture_games[0]
    dollars = g["price_cents"] / 100
    data = client.get(f"/api/solve?budget={dollars}&pin={g['appid']}").get_json()
    assert [c["appid"] for c in data["chosen"]] == [g["appid"]]
    assert data["spent_cents"] == g["price_cents"]


def test_pins_over_budget_rejected(client, fixture_games):
    ids = ",".join(str(g["appid"]) for g in fixture_games)
    res = client.get(f"/api/solve?budget=1&pin={ids}")
    assert res.status_code == 400
    assert "more than your $1.00 budget" in res.get_json()["error"]


@pytest.mark.parametrize("pin", ["abc", "999999999"])
def test_bad_pins_rejected(client, pin):
    assert client.get(f"/api/solve?budget=30&pin={pin}").status_code == 400


def test_pins_cached_separately(client, fixture_games):
    a = client.get("/api/solve?budget=30").get_json()
    b = client.get(f"/api/solve?budget=30&pin={fixture_games[0]['appid']}").get_json()
    assert b["cached"] is False and b["pinned"] and not a["pinned"]
