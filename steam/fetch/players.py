"""Add current player counts to a Steam sale snapshot.

Usage:
    python -m steam.fetch.players [--snapshot PATH]

Calls Steam's public GetNumberOfCurrentPlayers API once per game and stores the
result as players_now on each game, plus players_fetched_at on the snapshot.
A failed lookup is stored as null (scored as 0 players).  Counts depend on the
time of day, so rerun this to refresh them without refetching the sale.

fetch_snapshot runs this automatically at the end of a fetch.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from steam.fetch.snapshot import SNAPSHOT_DIR, _atomic_write, log, requests_getter

PLAYERS_URL = "https://api.steampowered.com/ISteamUserStats/GetNumberOfCurrentPlayers/v1/"
MIN_INTERVAL = 0.25  # seconds between calls
RETRY_DELAYS = (5, 15, 45)  # seconds, for network errors, 429 and 5xx


def parse_player_count(status: int | None, body: object) -> tuple[int | None, bool]:
    """Return (player_count or None, retry?) for one API response."""
    if status == 200 and isinstance(body, dict):
        resp = body.get("response") or {}
        count = resp.get("player_count")
        if resp.get("result") == 1 and isinstance(count, int) and count >= 0:
            return count, False
        return None, False
    if status is None or status == 429 or status >= 500:
        return None, True
    return None, False  # e.g. 404: Steam has no count for this app


def make_fetcher(
    getter=requests_getter,
    min_interval: float = MIN_INTERVAL,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> Callable[[int], int | None]:
    """Return fetch(appid) -> player count or None, throttled and retried."""
    last = [None]

    def fetch(appid: int) -> int | None:
        for attempt in range(len(RETRY_DELAYS) + 1):
            if last[0] is not None:
                wait = min_interval - (clock() - last[0])
                if wait > 0:
                    sleep(wait)
            last[0] = clock()
            try:
                status, body = getter(PLAYERS_URL, {"appid": appid})
            except Exception as exc:  # network error
                log(f"  appid {appid}: {type(exc).__name__}: {exc}")
                status, body = None, None
            count, retry = parse_player_count(status, body)
            if not retry:
                return count
            if attempt < len(RETRY_DELAYS):
                sleep(RETRY_DELAYS[attempt])
        return None

    return fetch


def add_players(doc: dict, fetch: Callable[[int], int | None], log_every: int = 200) -> dict:
    """Set players_now on every game in doc (in place) and players_fetched_at."""
    games = doc.get("games", [])
    missing = 0
    for i, game in enumerate(games, 1):
        game["players_now"] = fetch(game["appid"])
        if game["players_now"] is None:
            missing += 1
        if i % log_every == 0:
            log(f"  players: {i}/{len(games)}")
    doc["players_fetched_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    doc["players_missing"] = missing
    return doc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--snapshot", type=Path, default=None,
                    help="snapshot JSON (default: latest in steam/snapshots)")
    args = ap.parse_args(argv)

    path = args.snapshot
    if path is None:
        paths = sorted(SNAPSHOT_DIR.glob("snapshot_*.json"))
        if not paths:
            ap.error(f"no snapshot found in {SNAPSHOT_DIR}")
        path = paths[-1]
    doc = json.loads(path.read_text())
    log(f"fetching player counts for {len(doc.get('games', []))} games in {path}")
    add_players(doc, make_fetcher())
    _atomic_write(path, json.dumps(doc, indent=1, ensure_ascii=False))
    log(f"done: {doc['players_missing']} lookups failed; written to {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
