"""Flask server for the Steam sale knapsack demo.

Run from the project root:
    python -m steam.app [--port 5000] [--snapshot PATH]
"""

import argparse
import math
import os
import threading
import time

from flask import Flask, jsonify, request

from steam.lib.convert import game_score, latest_snapshot_path, load_snapshot, select_games, to_knapsack
from steam.lib.runner import solve_json

APP_DIR = os.path.dirname(os.path.abspath(__file__))
STEAM_DIR = os.path.dirname(APP_DIR)
STATIC_DIR = os.path.join(APP_DIR, "static")
SNAPSHOT_DIR = os.path.join(STEAM_DIR, "snapshots")

MAX_BUDGET_DOLLARS = 100
MAX_PINS = 50
DEFAULT_SOLVER_LIMIT = 1000
# The page uses only 1a (traditional DP).  The other methods are run for the
# course outputs (python -m steam.lib.runner), not per request.
METHODS = ("dp",)

CARD_FIELDS = (
    "appid", "name", "price_cents", "original_cents", "discount_pct",
    "review_pct", "review_count", "review_label", "header_image", "players_now",
)


def _card(game):
    card = {field: game.get(field) for field in CARD_FIELDS}
    card["score"] = game_score(game)
    return card


def _sort_key(card):
    return (-(card.get("score") or 0), -(card.get("review_count") or 0), card.get("name") or "")


def _parse_budget(raw):
    """Return (budget_cents, None) or (None, error message)."""
    if raw is None or not raw.strip():
        return None, "Enter a budget in dollars, like 60."
    text = raw.strip().lstrip("$").replace(",", "")
    try:
        dollars = float(text)
    except ValueError:
        return None, f"'{raw}' isn't a number. Enter a budget in dollars, like 60."
    if not math.isfinite(dollars) or dollars <= 0:
        return None, "The budget must be more than $0."
    if dollars > MAX_BUDGET_DOLLARS:
        return None, f"The budget can be at most ${MAX_BUDGET_DOLLARS}."
    cents = round(dollars * 100)
    if cents <= 0:
        return None, "The budget must be at least $0.01."
    return cents, None


def _parse_pins(raw, cards_by_appid):
    """Return (list of pinned appids, None) or (None, error message)."""
    if raw is None or not raw.strip():
        return [], None
    pins = []
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            appid = int(part)
        except ValueError:
            return None, f"'{part}' isn't a game id."
        if appid not in cards_by_appid:
            return None, f"Game {appid} isn't in this sale."
        if appid not in pins:
            pins.append(appid)
    if len(pins) > MAX_PINS:
        return None, f"You can pin at most {MAX_PINS} games."
    return pins, None


def _money(cents):
    return f"${cents / 100:,.2f}"


def create_app(snapshot_path=None, solver_limit=None, methods=METHODS):
    app = Flask(__name__, static_folder=STATIC_DIR, static_url_path="/static")

    path = snapshot_path or latest_snapshot_path(SNAPSHOT_DIR)
    if not path:
        raise FileNotFoundError(f"No snapshot_*.json in {SNAPSHOT_DIR}; pass --snapshot PATH.")
    snapshot = load_snapshot(path)
    # (card, raw game) pairs sorted by score; to_knapsack needs the raw game.
    pairs = sorted(((_card(g), g) for g in select_games(snapshot)), key=lambda p: _sort_key(p[0]))
    cards = [c for c, _ in pairs]
    limit = DEFAULT_SOLVER_LIMIT if solver_limit is None else solver_limit
    pool_pairs = pairs[:limit] if limit and limit > 0 else list(pairs)
    pool = [c for c, _ in pool_pairs]
    pool_games = [g for _, g in pool_pairs]
    cheapest = min((c["price_cents"] for c in cards), default=None)
    cards_by_appid = {c["appid"]: c for c in cards}

    cache = {}
    lock = threading.Lock()

    app.config.update(
        SNAPSHOT_PATH=path,
        SNAPSHOT_DATE=snapshot.get("date"),
        SOLVER_LIMIT=limit,
    )

    @app.get("/")
    def index():
        return app.send_static_file("index.html")

    @app.get("/api/games")
    def games():
        return jsonify({
            "date": snapshot.get("date"),
            "count": len(cards),
            "cheapest_cents": cheapest,
            "games": cards,
        })

    @app.get("/api/solve")
    def solve():
        budget_cents, error = _parse_budget(request.args.get("budget"))
        if error:
            return jsonify({"error": error}), 400
        pins, error = _parse_pins(request.args.get("pin"), cards_by_appid)
        if error:
            return jsonify({"error": error}), 400

        # Pinned games are bought first; the solvers fill what's left of the budget
        # from the other games (a smaller knapsack with capacity W - pinned cost).
        pinned_cards = [dict(cards_by_appid[a], pinned=True) for a in pins]
        pinned_cents = sum(c["price_cents"] for c in pinned_cards)
        if pinned_cents > budget_cents:
            return jsonify({
                "error": f"Your pinned games cost {_money(pinned_cents)}, "
                         f"more than your {_money(budget_cents)} budget.",
                "pinned_cents": pinned_cents,
            }), 400

        key = (budget_cents, tuple(sorted(pins)))
        with lock:
            cached = cache.get(key)
        if cached is not None:
            return jsonify(dict(cached, cached=True))

        pinned_set = set(pins)
        rest = [(c, g) for c, g in zip(pool, pool_games) if c["appid"] not in pinned_set]
        names = [dict(card, index=i + 1) for i, (card, _) in enumerate(rest)]
        use_methods = tuple(methods)
        try:
            knapsack = to_knapsack([g for _, g in rest], budget_cents - pinned_cents)
            start = time.perf_counter()
            result = solve_json(knapsack, names, methods=use_methods)
            elapsed_ms = (time.perf_counter() - start) * 1000
        except Exception as exc:  # surface solver failures to the page
            app.logger.exception("solve failed")
            return jsonify({"error": f"The solver failed: {exc}"}), 500

        result = dict(result)
        pinned_score = sum(c["score"] or 0 for c in pinned_cards)
        result["chosen"] = (sorted(pinned_cards, key=_sort_key)
                            + sorted(result.get("chosen", []), key=_sort_key))
        result["budget_cents"] = budget_cents
        result["spent_cents"] = result.get("spent_cents", 0) + pinned_cents
        result["total_score"] = result.get("total_score", 0) + pinned_score
        result.update({
            "pinned": pins,
            "pinned_cents": pinned_cents,
            "elapsed_ms": round(elapsed_ms, 2),
            "solver_pool": len(pool),
            "total_games": len(cards),
            "methods": list(use_methods),
            "cheapest_cents": cheapest,
            "date": snapshot.get("date"),
        })
        with lock:
            cache[key] = result
        return jsonify(dict(result, cached=False))

    return app


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m steam.app", description="Steam sale knapsack web demo")
    parser.add_argument("--port", type=int, default=5000)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--snapshot", default=None, help="snapshot JSON (default: latest in steam/snapshots)")
    parser.add_argument("--solver-limit", type=int, default=None,
                        help=f"games passed to the solver (default {DEFAULT_SOLVER_LIMIT})")
    args = parser.parse_args(argv)
    app = create_app(args.snapshot, args.solver_limit)
    app.run(host=args.host, port=args.port, debug=False)


if __name__ == "__main__":
    main()
