"""Fetch a snapshot of discounted Steam games for the knapsack demo.

Usage:
    python -m steam.fetch [--target 1000] [--min-reviews 1000] [--order topsellers|relevance]
                                   [--max-pages N] [--out PATH] [--skip-players]

Pages through the Steam "specials" search (100 rows per page), best sellers
first by default so the demo shows games people know, parses each row
for price and review data, then calls the appdetails API (one appid per call)
for the authoritative price, type, age gate and content descriptors.  Games
that fail any filter are dropped, and a count is kept per drop reason.

NSFW rule: any game whose content descriptors include 1, 3 or 4 (nudity /
sexual content), or whose required_age is 18+ (or unparseable), is dropped.

Reviews come from the search tooltip because the appreviews endpoint
redirects to the store home page.

appdetails responses are cached (trimmed) under steam/cache/appdetails/ so a
rerun resumes without refetching.  The snapshot is rewritten every
SAVE_EVERY kept games so partial progress is usable.

At the end, current player counts are added with steam.fetch.players
(skip with --skip-players).
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
import time
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Callable, Iterable

STEAM_DIR = Path(__file__).resolve().parent.parent
CACHE_DIR = STEAM_DIR / "cache" / "appdetails"
SNAPSHOT_DIR = STEAM_DIR / "snapshots"

SEARCH_URL = "https://store.steampowered.com/search/results/"
APPDETAILS_URL = "https://store.steampowered.com/api/appdetails"
USER_AGENT = "Mozilla/5.0 (compatible; knapsack-class-project/1.0)"

PAGE_SIZE = 100
DEFAULT_TARGET = 1000
DEFAULT_MIN_REVIEWS = 1000
ORDERS = ("topsellers", "relevance")  # topsellers adds filter=topsellers to the search
MIN_INTERVAL = 1.6  # seconds between Steam requests (~200 req / 5 min limit)
SAVE_EVERY = 50

# Steam content descriptor ids
NSFW_DESCRIPTORS = frozenset({1, 3, 4})
ADULT_AGE = 18

REVIEW_SOURCE = "search tooltip (appreviews endpoint redirects)"

DROP_REASONS = (
    "bundle",
    "duplicate",
    "nsfw_descriptor",
    "no_reviews",
    "low_reviews",
    "no_price",
    "appdetails_failure",
    "not_game",
    "age_gate",
)


def log(msg: str) -> None:
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", file=sys.stderr, flush=True)


# --------------------------------------------------------------------------
# Search row parsing
# --------------------------------------------------------------------------

_ROW_SPLIT = re.compile(r"(?=<a\s)")
_ATTR = r'{}="([^"]*)"'
_TITLE = re.compile(r'<span class="title">(.*?)</span>', re.S)
_REVIEW_SPAN = re.compile(r'class="search_review_summary[^"]*"\s+data-tooltip-html="([^"]*)"')
_REVIEW_NUMS = re.compile(r"(\d+)% of the ([\d,]+) user reviews?")
_ORIG_PRICE = re.compile(r'<div class="discount_original_price">([^<]*)</div>')
_FINAL_PRICE = re.compile(r'<div class="discount_final_price[^"]*">([^<]*)</div>')


def _attr(row: str, name: str) -> str | None:
    m = re.search(_ATTR.format(re.escape(name)), row)
    return m.group(1) if m else None


def _money_to_cents(text: str | None) -> int | None:
    if not text:
        return None
    m = re.search(r"(\d[\d,]*)(?:\.(\d{1,2}))?", text)
    if not m:
        return None
    dollars = int(m.group(1).replace(",", ""))
    cents = int((m.group(2) or "0").ljust(2, "0"))
    return dollars * 100 + cents


def _parse_id_list(text: str | None) -> list[int]:
    if not text:
        return []
    try:
        return [int(x) for x in json.loads(text)]
    except (ValueError, TypeError):
        return [int(x) for x in re.findall(r"\d+", text)]


def parse_row(row: str) -> dict | None:
    """Parse one search result <a> row.  Returns None if it isn't a result row.

    The returned dict always has "kind" ("app" or "bundle").  App rows carry
    appid, name, descids, review_pct / review_count / review_label (None if
    there is no tooltip), and search-side prices in cents (may be None).
    """
    if "search_result_row" not in row:
        return None
    appid_raw = _attr(row, "data-ds-appid")
    if (
        appid_raw is None
        or "," in appid_raw
        or not appid_raw.strip().isdigit()
        or _attr(row, "data-ds-bundleid") is not None
        or _attr(row, "data-ds-packageid") is not None
    ):
        return {"kind": "bundle", "raw_appid": appid_raw}

    title = _TITLE.search(row)
    name = html.unescape(title.group(1)).strip() if title else ""

    review_pct = review_count = review_label = None
    rm = _REVIEW_SPAN.search(row)
    if rm:
        tooltip = html.unescape(rm.group(1))
        review_label = tooltip.split("<br>")[0].strip() or None
        nm = _REVIEW_NUMS.search(tooltip)
        if nm:
            review_pct = int(nm.group(1))
            review_count = int(nm.group(2).replace(",", ""))

    price_final = _attr(row, "data-price-final")
    discount = _attr(row, "data-discount")
    om = _ORIG_PRICE.search(row)
    fm = _FINAL_PRICE.search(row)
    search_final = int(price_final) if price_final and price_final.isdigit() else None
    if search_final is None and fm:
        search_final = _money_to_cents(html.unescape(fm.group(1)))

    return {
        "kind": "app",
        "appid": int(appid_raw),
        "name": name,
        "descids": _parse_id_list(_attr(row, "data-ds-descids")),
        "review_pct": review_pct,
        "review_count": review_count,
        "review_label": review_label,
        "search_final_cents": search_final,
        "search_original_cents": _money_to_cents(html.unescape(om.group(1))) if om else None,
        "search_discount_pct": int(discount) if discount and discount.isdigit() else None,
    }


def parse_search_html(results_html: str) -> list[dict]:
    rows = []
    for chunk in _ROW_SPLIT.split(results_html):
        if not chunk.startswith("<a"):
            continue
        parsed = parse_row(chunk)
        if parsed is not None:
            rows.append(parsed)
    return rows


# --------------------------------------------------------------------------
# NSFW / age logic
# --------------------------------------------------------------------------

def parse_required_age(value) -> int | None:
    """Parse appdetails required_age (int or string like "18", "18+", "").

    Returns None if it can't be parsed (callers treat that as unsafe)."""
    if value is None:
        return 0
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    if isinstance(value, str):
        s = value.strip()
        if s == "":
            return 0
        m = re.fullmatch(r"(\d{1,3})\s*\+?", s)
        if m:
            return int(m.group(1))
    return None


def has_nsfw_descriptor(ids: Iterable[int]) -> bool:
    return bool(NSFW_DESCRIPTORS.intersection(int(i) for i in ids))


def is_age_gated(required_age) -> bool:
    age = parse_required_age(required_age)
    return age is None or age >= ADULT_AGE


# --------------------------------------------------------------------------
# appdetails trimming
# --------------------------------------------------------------------------

def trim_appdetails(appid: int, payload) -> dict | None:
    """Reduce a raw appdetails JSON response to the fields we need.

    Returns {"success": False} for a definitive Steam "success": false,
    or None if the payload is unusable (rate limited / garbage) -> retry.
    """
    if not isinstance(payload, dict):
        return None
    entry = payload.get(str(appid))
    if not isinstance(entry, dict):
        return None
    if not entry.get("success"):
        return {"success": False}
    data = entry.get("data")
    if not isinstance(data, dict):
        return None
    cd = data.get("content_descriptors") or {}
    ids = cd.get("ids") if isinstance(cd, dict) else None
    po = data.get("price_overview")
    price = None
    if isinstance(po, dict) and "final" in po:
        price = {
            "currency": po.get("currency"),
            "initial": po.get("initial"),
            "final": po.get("final"),
            "discount_percent": po.get("discount_percent"),
        }
    return {
        "success": True,
        "type": data.get("type"),
        "name": data.get("name"),
        "required_age": data.get("required_age"),
        "is_free": bool(data.get("is_free")),
        "header_image": data.get("header_image"),
        "content_descriptors": [int(i) for i in (ids or [])],
        "price_overview": price,
    }


# --------------------------------------------------------------------------
# HTTP client (throttled, retrying, cached)
# --------------------------------------------------------------------------

HttpGetter = Callable[[str, dict], "tuple[int, object]"]


def requests_getter(url: str, params: dict) -> tuple[int, object]:
    """Default HTTP getter: returns (status_code, parsed JSON or None)."""
    import requests

    resp = requests.get(
        url,
        params=params,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        timeout=30,
        allow_redirects=False,
    )
    try:
        body = resp.json()
    except ValueError:
        body = None
    return resp.status_code, body


class SteamClient:
    def __init__(
        self,
        getter: HttpGetter = requests_getter,
        cache_dir: Path | None = CACHE_DIR,
        min_interval: float = MIN_INTERVAL,
        max_retries: int = 6,
        backoff_base: float = 30.0,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        order: str = "topsellers",
    ):
        if order not in ORDERS:
            raise ValueError(f"order must be one of {ORDERS}")
        self.order = order
        self.getter = getter
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self.min_interval = min_interval
        self.max_retries = max_retries
        self.backoff_base = backoff_base
        self.sleep = sleep
        self.clock = clock
        self._last = None
        self.requests_made = 0
        self.cache_hits = 0

    def _throttle(self) -> None:
        if self._last is not None:
            wait = self.min_interval - (self.clock() - self._last)
            if wait > 0:
                self.sleep(wait)
        self._last = self.clock()

    def _get(self, url: str, params: dict, validate: Callable[[object], object]):
        """GET with throttle + retry.  validate(body) returns a value or None (retry)."""
        for attempt in range(self.max_retries + 1):
            self._throttle()
            self.requests_made += 1
            try:
                status, body = self.getter(url, params)
            except Exception as exc:  # network error
                status, body = None, None
                log(f"  request error {type(exc).__name__}: {exc}")
            if status == 200:
                value = validate(body)
                if value is not None:
                    return value
            if attempt < self.max_retries:
                delay = self.backoff_base * (2 ** min(attempt, 3))
                log(f"  status={status} (attempt {attempt + 1}); backing off {delay:.0f}s")
                self.sleep(delay)
        return None

    def search_page(self, start: int) -> dict | None:
        params = {
            "query": "",
            "start": start,
            "count": PAGE_SIZE,
            "specials": 1,
            "infinite": 1,
            "cc": "us",
            "l": "english",
        }
        if self.order == "topsellers":
            params["filter"] = "topsellers"

        def ok(body):
            if isinstance(body, dict) and body.get("success") and "results_html" in body:
                return body
            return None

        return self._get(SEARCH_URL, params, ok)

    def _cache_path(self, appid: int) -> Path | None:
        return self.cache_dir / f"{appid}.json" if self.cache_dir else None

    def appdetails(self, appid: int) -> dict | None:
        path = self._cache_path(appid)
        if path and path.exists():
            try:
                self.cache_hits += 1
                return json.loads(path.read_text())
            except (ValueError, OSError):
                pass
        params = {
            "appids": appid,
            "cc": "us",
            "filters": "basic,price_overview,content_descriptors",
        }
        trimmed = self._get(APPDETAILS_URL, params, lambda body: trim_appdetails(appid, body))
        if trimmed is not None and path:
            path.parent.mkdir(parents=True, exist_ok=True)
            _atomic_write(path, json.dumps(trimmed))
        return trimmed


# --------------------------------------------------------------------------
# Snapshot building
# --------------------------------------------------------------------------

def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text)
    os.replace(tmp, path)


def evaluate_row(row: dict, min_reviews: int) -> str | None:
    """Search-side pre-filter.  Returns a drop reason or None if it passes."""
    if row["kind"] != "app":
        return "bundle"
    if has_nsfw_descriptor(row["descids"]):
        return "nsfw_descriptor"
    if row["review_count"] is None or row["review_pct"] is None:
        return "no_reviews"
    if row["review_count"] < min_reviews:
        return "low_reviews"
    if row["search_final_cents"] is not None and row["search_final_cents"] <= 0:
        return "no_price"
    return None


def build_game(row: dict, details: dict | None) -> tuple[dict | None, str | None]:
    """Combine a search row and trimmed appdetails.  Returns (game, drop_reason)."""
    if not details or not details.get("success"):
        return None, "appdetails_failure"
    if details.get("type") != "game":
        return None, "not_game"
    descriptors = sorted(set(details.get("content_descriptors") or []) | set(row["descids"]))
    if has_nsfw_descriptor(descriptors):
        return None, "nsfw_descriptor"
    if is_age_gated(details.get("required_age")):
        return None, "age_gate"
    po = details.get("price_overview")
    if details.get("is_free") or not po:
        return None, "no_price"
    final, initial = po.get("final"), po.get("initial")
    if not isinstance(final, int) or final <= 0:
        return None, "no_price"
    if not isinstance(initial, int) or initial < final:
        initial = final
    discount = po.get("discount_percent")
    if not isinstance(discount, int):
        discount = round(100 * (initial - final) / initial) if initial else 0
    pct, count = row["review_pct"], row["review_count"]
    game = {
        "appid": row["appid"],
        "name": row["name"] or details.get("name") or "",
        "price_cents": final,
        "original_cents": initial,
        "discount_pct": discount,
        "review_pct": pct,
        "review_count": count,
        "review_positive": round(pct * count / 100),
        "review_label": row["review_label"],
        "header_image": details.get("header_image"),
        "required_age": parse_required_age(details.get("required_age")),
        "content_descriptors": descriptors,
    }
    return game, None


def snapshot_doc(games: list[dict], drops: dict, min_reviews: int, snap_date: str,
                 order: str = "topsellers") -> dict:
    return {
        "date": snap_date,
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "currency": "USD",
        "country": "us",
        "min_reviews": min_reviews,
        "order": order,
        "review_source": REVIEW_SOURCE,
        "drops": dict(drops),
        "games": games,
    }


def build_snapshot(
    fetch_search: Callable[[int], dict | None],
    fetch_appdetails: Callable[[int], dict | None],
    target: int = DEFAULT_TARGET,
    min_reviews: int = DEFAULT_MIN_REVIEWS,
    max_pages: int | None = None,
    on_save: Callable[[dict], None] | None = None,
    snap_date: str | None = None,
    save_every: int = SAVE_EVERY,
    order: str = "topsellers",
) -> dict:
    """Page through search results until `target` games survive all filters.

    fetch_search(start) -> search JSON dict (or None on failure).
    fetch_appdetails(appid) -> trimmed appdetails dict (see trim_appdetails) or None.
    on_save(doc) is called every `save_every` kept games and at the end.
    """
    snap_date = snap_date or date.today().isoformat()
    drops = {r: 0 for r in DROP_REASONS}
    games: list[dict] = []
    seen: set[int] = set()
    start = 0
    page = 0
    total = None
    last_saved = 0

    def save():
        if on_save:
            on_save(snapshot_doc(games, drops, min_reviews, snap_date, order))

    while len(games) < target:
        if max_pages is not None and page >= max_pages:
            log(f"reached max pages ({max_pages})")
            break
        if total is not None and start >= total:
            log("search results exhausted")
            break
        data = fetch_search(start)
        if data is None:
            log(f"search page start={start} failed; stopping")
            break
        total = data.get("total_count", total)
        rows = parse_search_html(data.get("results_html", ""))
        page += 1
        if not rows:
            log("empty search page; stopping")
            break
        log(f"page {page} start={start} rows={len(rows)} total={total} kept={len(games)}")
        start += PAGE_SIZE

        for row in rows:
            if len(games) >= target:
                break
            if row["kind"] == "app" and row["appid"] in seen:
                drops["duplicate"] += 1
                continue
            reason = evaluate_row(row, min_reviews)
            if reason is None:
                seen.add(row["appid"])
                game, reason = build_game(row, fetch_appdetails(row["appid"]))
                if game is not None:
                    games.append(game)
            elif row["kind"] == "app":
                seen.add(row["appid"])
            if reason is not None:
                drops[reason] += 1
            if len(games) - last_saved >= save_every:
                last_saved = len(games)
                log(f"  kept {len(games)}; drops={ {k: v for k, v in drops.items() if v} }")
                save()

    doc = snapshot_doc(games, drops, min_reviews, snap_date, order)
    if on_save:
        on_save(doc)
    return doc


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def ensure_gitignore(root: Path) -> None:
    path = root / ".gitignore"
    existing = path.read_text().splitlines() if path.exists() else []
    wanted = ["__pycache__/", ".pytest_cache/", "steam/cache/"]
    normalized = {line.strip().rstrip("/") for line in existing}
    missing = [w for w in wanted if w.rstrip("/") not in normalized]
    if missing:
        text = "\n".join(existing + missing) + "\n"
        path.write_text(text)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m steam.fetch", description=__doc__.splitlines()[0])
    ap.add_argument("--target", type=int, default=DEFAULT_TARGET,
                    help=f"games to keep (default {DEFAULT_TARGET})")
    ap.add_argument("--min-reviews", type=int, default=DEFAULT_MIN_REVIEWS,
                    help=f"minimum review count (default {DEFAULT_MIN_REVIEWS})")
    ap.add_argument("--order", choices=ORDERS, default="topsellers",
                    help="search order: best sellers first (default) or Steam's relevance order")
    ap.add_argument("--max-pages", type=int, default=None)
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--skip-players", action="store_true",
                    help="don't add current player counts at the end")
    args = ap.parse_args(argv)

    snap_date = date.today().isoformat()
    out = args.out or SNAPSHOT_DIR / f"snapshot_{snap_date}.json"
    ensure_gitignore(STEAM_DIR.parent)
    client = SteamClient(order=args.order)

    def save(doc):
        _atomic_write(out, json.dumps(doc, indent=1, ensure_ascii=False))

    log(f"fetching target={args.target} min_reviews={args.min_reviews} order={args.order} -> {out}")
    doc = build_snapshot(
        client.search_page,
        client.appdetails,
        target=args.target,
        min_reviews=args.min_reviews,
        max_pages=args.max_pages,
        on_save=save,
        snap_date=snap_date,
        order=args.order,
    )
    log(
        f"done: {len(doc['games'])} games written to {out}; "
        f"requests={client.requests_made} cache_hits={client.cache_hits}; drops={doc['drops']}"
    )
    if not args.skip_players:
        from steam.fetch.players import add_players, make_fetcher

        log(f"fetching player counts for {len(doc['games'])} games")
        add_players(doc, make_fetcher())
        save(doc)
        log(f"player counts added ({doc['players_missing']} lookups failed)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
