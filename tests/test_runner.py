import os

import pytest

from steam.lib.convert import load_snapshot, names_for, select_games, to_knapsack
from steam.lib.runner import ALL_METHODS, format_main_output, load_case, run_all, solve_json

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
BASELINE = os.path.join(HERE, "baseline")
FIXTURE = os.path.join(HERE, "fixtures", "snapshot_small.json")


def _check_baseline(n):
    k = load_case(n, data_dir=DATA)
    with open(os.path.join(BASELINE, f"p{n:02d}.txt"), newline="") as f:
        expected = f.read()
    assert format_main_output(k, run_all(k)) == expected


@pytest.mark.parametrize("n", range(8))
def test_matches_main_baseline(n):
    _check_baseline(n)


@pytest.mark.slow
def test_matches_main_baseline_p08():
    _check_baseline(8)


@pytest.fixture
def small():
    games = select_games(load_snapshot(FIXTURE))
    return to_knapsack(games, 6000), names_for(games)


def test_solve_json_small(small):
    k, names = small
    out = solve_json(k, names)
    ref = run_all(k)
    assert out["budget_cents"] == 6000 and out["n_items"] == len(k.items)
    idx = [c["index"] for c in out["chosen"]]
    assert idx == ref["dp"][1]
    assert out["spent_cents"] == sum(k.weights[i - 1] for i in idx) <= 6000
    assert out["total_score"] == ref["dp"][0] == sum(c["score"] for c in out["chosen"])
    assert out["agree"] is True
    assert ref["dp"][0] == ref["memory"][0] == ref["hash"][0]
    assert out["greedy_total_score"] == ref["sort_greedy"][0] <= out["total_score"]
    assert out["greedy_chosen_indexes"] == ref["sort_greedy"][1]
    assert out["ops"] == {m: ref[m][2] for m in ALL_METHODS}
    assert out["hash_space"] == ref["hash"][3]
    cells = (k.capacity + 1) * (len(k.items) + 1)
    assert out["hash_table_size"] == out["dp_table_cells"] == cells
    for c in out["chosen"]:
        assert c["name"] == names[c["index"] - 1]["name"]
        assert c["price_cents"] == k.weights[c["index"] - 1]


def test_solve_json_subset_of_methods(small):
    k, names = small
    out = solve_json(k, names, methods=("memory", "heap_greedy"))
    assert set(out["ops"]) == {"memory", "heap_greedy"}
    assert "hash_space" not in out and "greedy_total_score" not in out
    assert out["total_score"] == run_all(k, ("dp",))["dp"][0]


def test_run_all_deep_recursion():
    # n well beyond the default recursion limit of 1000
    from models.knapsack import Knapsack
    k = Knapsack()
    k.capacity = 60
    k.values = [(i * 37) % 101 + 1 for i in range(2500)]
    k.weights = [(i * 13) % 7 + 1 for i in range(2500)]
    k.items = list(zip(k.values, k.weights))
    r = run_all(k, ("memory", "hash"))
    assert r["memory"][0] == r["hash"][0]


def test_unknown_method(small):
    with pytest.raises(ValueError):
        run_all(small[0], ("nope",))
