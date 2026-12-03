"""Convert a Steam sale snapshot into knapsack data files (data/pNN_*.txt)."""

import argparse
import glob
import json
import os

from models.knapsack import Knapsack
from steam.lib.scoring import review_score, value_score


def load_snapshot(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def latest_snapshot_path(dir="steam/snapshots"):
    """Path of the newest snapshot_YYYY-MM-DD.json in dir, or None."""
    paths = sorted(glob.glob(os.path.join(dir, "snapshot_*.json")))
    return paths[-1] if paths else None


def select_games(snapshot, min_reviews=50, limit=None):
    """Filter snapshot games for use as knapsack items, preserving order.

    Adult content and age gates are already dropped by steam.fetch.snapshot.
    """
    games = snapshot["games"] if isinstance(snapshot, dict) else snapshot
    selected = [
        g for g in games
        if int(g.get("price_cents") or 0) > 0
        and int(g.get("review_count") or 0) >= min_reviews
    ]
    if limit is not None:
        selected = selected[:limit]
    return selected


def game_score(game):
    """Knapsack value of a game.

    Snapshots with player counts (players_now, from steam.fetch.players) use
    Wilson x popularity; a failed lookup (null) counts as 0 players.  Older
    snapshots without the field fall back to the Wilson score alone.
    """
    positive, total = int(game["review_positive"]), int(game["review_count"])
    if "players_now" in game:
        return value_score(positive, total, game["players_now"])
    return review_score(positive, total)


def to_knapsack(games, budget_cents):
    """Knapsack with weights = prices (cents), values = review scores."""
    k = Knapsack()
    k.capacity = int(budget_cents)
    for g in games:
        k.values.append(game_score(g))
        k.weights.append(int(g["price_cents"]))
    for i in range(len(k.weights)):
        k.items.append((k.values[i], k.weights[i]))
    return k


def names_for(games):
    """Per-item metadata list; entry i has index i+1 (solver subset numbering)."""
    return [
        {
            "index": i + 1,
            "appid": g.get("appid"),
            "name": g.get("name"),
            "price_cents": int(g["price_cents"]),
            "original_cents": g.get("original_cents"),
            "discount_pct": g.get("discount_pct"),
            "review_pct": g.get("review_pct"),
            "review_count": g.get("review_count"),
            "review_label": g.get("review_label"),
            "header_image": g.get("header_image"),
            "score": game_score(g),
        }
        for i, g in enumerate(games)
    ]


def write_case(games, budget_cents, number, data_dir="data"):
    """Write pNN_c/v/w.txt and pNN_names.json. Returns dict of written paths."""
    k = to_knapsack(games, budget_cents)
    os.makedirs(data_dir, exist_ok=True)
    stem = os.path.join(data_dir, f"p{number:02d}")
    paths = {
        "c": f"{stem}_c.txt",
        "v": f"{stem}_v.txt",
        "w": f"{stem}_w.txt",
        "names": f"{stem}_names.json",
    }
    with open(paths["c"], "w") as f:
        f.write(f"{k.capacity}\n")
    with open(paths["v"], "w") as f:
        f.writelines(f"{v}\n" for v in k.values)
    with open(paths["w"], "w") as f:
        f.writelines(f"{w}\n" for w in k.weights)
    with open(paths["names"], "w", encoding="utf-8") as f:
        json.dump(names_for(games), f, indent=1, ensure_ascii=False)
        f.write("\n")
    return paths


def dollars_to_cents(text):
    return int(round(float(text) * 100))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", help="snapshot JSON (default: latest in steam/snapshots)")
    parser.add_argument("--budget", required=True, help="budget in dollars, e.g. 60.00")
    parser.add_argument("--number", type=int, required=True, help="case number NN for data/pNN_*")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--min-reviews", type=int, default=50)
    parser.add_argument("--data-dir", default="data")
    args = parser.parse_args(argv)

    path = args.snapshot or latest_snapshot_path()
    if not path:
        parser.error("no snapshot given and none found in steam/snapshots")
    snapshot = load_snapshot(path)
    games = select_games(snapshot, args.min_reviews, args.limit)
    budget = dollars_to_cents(args.budget)
    paths = write_case(games, budget, args.number, args.data_dir)
    print(f"{path}: {len(games)} games, budget {budget} cents -> "
          + ", ".join(paths.values()))


if __name__ == "__main__":
    main()
