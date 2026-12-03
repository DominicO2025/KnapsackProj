import json
import os

import pytest

from steam.lib.convert import (latest_snapshot_path, load_snapshot, main as convert_main,
                           select_games, to_knapsack, write_case)
from steam.lib.runner import load_case
from steam.lib.scoring import review_score

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "snapshot_small.json")


@pytest.fixture
def snapshot():
    return load_snapshot(FIXTURE)


def test_select_filters_and_preserves_order(snapshot):
    games = select_games(snapshot)
    ids = [g["appid"] for g in games]
    # dropped: 900004 free, 900005 20 reviews
    assert ids == [900001, 900002, 900003, 900008, 900009, 900010, 900011, 900012]
    assert all(g["price_cents"] > 0 and g["review_count"] >= 50 for g in games)


def test_select_min_reviews_and_limit(snapshot):
    assert 900005 in [g["appid"] for g in select_games(snapshot, min_reviews=10)]
    assert 900012 not in [g["appid"] for g in select_games(snapshot, min_reviews=100)]
    assert [g["appid"] for g in select_games(snapshot, limit=3)] == [900001, 900002, 900003]


def test_to_knapsack(snapshot):
    games = select_games(snapshot)
    k = to_knapsack(games, 6000)
    assert k.capacity == 6000
    assert k.weights == [g["price_cents"] for g in games]
    assert k.values == [review_score(g["review_positive"], g["review_count"]) for g in games]
    assert k.items == list(zip(k.values, k.weights))
    assert all(isinstance(x, int) for x in k.values + k.weights)


def test_write_case_round_trip(snapshot, tmp_path):
    games = select_games(snapshot)
    write_case(games, 6000, 42, data_dir=str(tmp_path))
    assert (tmp_path / "p42_c.txt").read_text() == "6000\n"
    expected = to_knapsack(games, 6000)
    loaded = load_case(42, data_dir=str(tmp_path))
    assert loaded.capacity == expected.capacity
    assert loaded.values == expected.values
    assert loaded.weights == expected.weights
    assert loaded.items == expected.items


def test_names_index_alignment(snapshot, tmp_path):
    games = select_games(snapshot)
    write_case(games, 6000, 3, data_dir=str(tmp_path))
    names = json.loads((tmp_path / "p03_names.json").read_text())
    k = load_case(3, data_dir=str(tmp_path))
    assert len(names) == len(k.items)
    for i, entry in enumerate(names):
        assert entry["index"] == i + 1
        assert entry["appid"] == games[i]["appid"]
        assert entry["price_cents"] == k.weights[i]
        assert entry["score"] == k.values[i]
        for key in ("name", "original_cents", "discount_pct", "review_pct",
                    "review_count", "review_label", "header_image"):
            assert entry[key] == games[i][key]


def test_latest_snapshot_path(tmp_path):
    assert latest_snapshot_path(str(tmp_path)) is None
    for d in ("2026-11-30", "2026-12-02", "2026-12-01"):
        (tmp_path / f"snapshot_{d}.json").write_text("{}")
    assert latest_snapshot_path(str(tmp_path)).endswith("snapshot_2026-12-02.json")


def test_cli(tmp_path, capsys):
    convert_main(["--snapshot", FIXTURE, "--budget", "60.00", "--number", "20",
                  "--limit", "5", "--data-dir", str(tmp_path)])
    k = load_case(20, data_dir=str(tmp_path))
    assert k.capacity == 6000 and len(k.items) == 5


def test_game_score_uses_players_when_present():
    from steam.lib.convert import game_score
    from steam.lib.scoring import value_score
    g = {"review_positive": 950, "review_count": 1000}
    assert game_score(g) == review_score(950, 1000)  # old snapshot: Wilson only
    assert game_score(dict(g, players_now=300)) == value_score(950, 1000, 300)
    assert game_score(dict(g, players_now=None)) == 0  # failed lookup counts as 0 players
    assert game_score(dict(g, players_now=300)) < game_score(g)
