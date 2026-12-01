#!/usr/bin/env python3
"""Display-only: compute per-prop hit rates from NHL Lab game logs, and a compact
book-price snapshot for Edge % sorting. Does not change models, picks, or graders."""
from __future__ import annotations

import json
import os
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DATA = os.path.join(ROOT, "data")
PLAYERS_DIR = os.path.join(DATA, "players")
ET = ZoneInfo("America/New_York")

# Historical abbreviations that map to a current opponent.
OPP_ALIASES = {
    "UTA": ("UTA", "ARI", "PHX"),
    "ARI": ("ARI", "PHX", "UTA"),
    "PHX": ("PHX", "ARI", "UTA"),
}

MARKETS = {
    "pG": ("1+ goals", 0.5, lambda g, a, s: g >= 1),
    "pP": ("1+ points", 0.5, lambda g, a, s: (g + a) >= 1),
    "p3S": ("3+ shots", 2.5, lambda g, a, s: s >= 3),
}


def load(path):
    with open(path) as f:
        return json.load(f)


def pair(hits, n):
    if not n:
        return None
    return [int(hits), int(n)]


def window_rate(games, pred, n=None):
    rows = games if n is None else games[:n]
    if not rows:
        return None
    return pair(sum(1 for r in rows if pred(*r["gas"])), len(rows))


def parse_log(row):
    # [gid, date, team, opp, H/R, g, a, s, ppg, toi, pm]
    return {"date": row[1], "opp": row[3], "gas": (int(row[5] or 0), int(row[6] or 0), int(row[7] or 0))}


def parse_trail(row):
    # [date, H/R, g, a, s, team]
    return {"date": row[0], "opp": None, "gas": (int(row[2] or 0), int(row[3] or 0), int(row[4] or 0)), "trail": True}


def aliases(opp):
    return OPP_ALIASES.get(opp, (opp,))


def h2h_games(log, log_prev, h2h, opp):
    """Union of this season, last season, and trail meetings vs opp, keyed by date."""
    want = set(aliases(opp))
    by_date = {}
    for src, rows in (("season", log), ("last", log_prev)):
        for r in rows:
            if r["opp"] in want:
                by_date.setdefault(r["date"], r)
    block = (h2h or {}).get(opp) or {}
    # Also check alias keys in the h2h dict (e.g. ARI when opp is UTA).
    for key in want:
        block = block or (h2h or {}).get(key) or {}
        trail = ((h2h or {}).get(key) or {}).get("trail") or []
        for t in trail:
            rec = parse_trail(t)
            by_date.setdefault(rec["date"], rec)
    # Newest first, same as logs.
    return [by_date[d] for d in sorted(by_date, reverse=True)]


def rates_for_player(p):
    log = [parse_log(r) for r in (p.get("log") or [])]
    prev = [parse_log(r) for r in (p.get("logPrev") or [])]
    h2h = p.get("h2h") or {}
    out = {}
    for mk, (_lab, _line, pred) in MARKETS.items():
        rec = {
            "l5": window_rate(log, pred, 5),
            "l10": window_rate(log, pred, 10),
            "season": window_rate(log, pred),
            "last": window_rate(prev, pred),
            "h2h": {},
        }
        # Build H2H vs every opponent that appears in logs or the h2h dict.
        opps = {r["opp"] for r in log + prev if r.get("opp")}
        opps |= set(h2h.keys())
        for opp in opps:
            if opp in ("ARI", "PHX") and "UTA" in opps:
                continue  # fold into UTA below
            games = h2h_games(log, prev, h2h, opp)
            rec["h2h"][opp] = window_rate(games, pred)
        # Drop empty h2h keys
        rec["h2h"] = {k: v for k, v in rec["h2h"].items() if v}
        if not rec["h2h"]:
            rec.pop("h2h")
        out[mk] = rec
    return out


def et_date(iso):
    if not iso:
        return None
    try:
        s = iso.replace("Z", "+00:00")
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(ET).date().isoformat()
    except Exception:
        return str(iso)[:10]


def implied_amer(odds):
    if odds is None:
        return None
    try:
        o = int(odds)
    except (TypeError, ValueError):
        return None
    if o == 0:
        return None
    if o < 0:
        return round((-o) / (-o + 100), 4)
    return round(100 / (o + 100), 4)


def nmk(name):
    import unicodedata
    s = unicodedata.normalize("NFKD", str(name or ""))
    s = "".join(ch for ch in s if not unicodedata.combining(ch)).lower()
    s = s.replace(" jr", "").replace(" sr", "")
    return "".join(ch for ch in s if ch.isalpha())


def pick_price(row, market, want_line, want_thresh):
    """Return {price, book, implied} for the Lab's standard line, or None."""
    if not row:
        return None
    if row.get("market") == market and row.get("line") == want_line and row.get("ov") is not None:
        return {
            "price": int(row["ov"]),
            "book": row.get("book") or None,
            "implied": implied_amer(row["ov"]),
            "t": row.get("upd") or None,
        }
    ladder = row.get("ladder") or []
    for item in ladder:
        if not isinstance(item, (list, tuple)) or len(item) < 3:
            continue
        thresh, price, book = item[0], item[1], item[2]
        if thresh == want_thresh and price is not None:
            return {
                "price": int(price),
                "book": book or None,
                "implied": implied_amer(price),
                "t": row.get("upd") or None,
            }
    return None


def fetch_props_nhl():
    url = "https://betlab.sportslabshq.com/data/props_nhl.json"
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            return json.load(r)
    except Exception as e:
        print("props_nhl fetch skipped:", e)
        return None


def build_book_prices(props):
    """Compact prices for Lab lines only: ATG 0.5, Points 1+, SOG 3+."""
    if not props:
        return {"updated": None, "rows": {}, "note": "No live board prices available when this preview file was built."}
    # Prefer one row per player+market (main line first, then others for ladder).
    by_key = defaultdict(list)
    for row in props:
        day = et_date(row.get("time"))
        if not day:
            continue
        key = (nmk(row.get("player")), day)
        by_key[key].append(row)

    out = {}
    wanted = [
        ("pG", "Anytime Goal", 0.5, 1),
        ("pP", "Points", 0.5, 1),
        ("p3S", "Shots on Goal", 2.5, 3),
    ]
    for (nm, day), rows in by_key.items():
        for mk, market, line, thresh in wanted:
            chosen = None
            # Prefer a row whose main line already matches, else any row in that market (ladder).
            same = [r for r in rows if r.get("market") == market and r.get("line") == line]
            pool = same or [r for r in rows if r.get("market") == market]
            for r in pool:
                chosen = pick_price(r, market, line, thresh)
                if chosen:
                    break
            if not chosen:
                continue
            if not chosen.get("book"):
                # keep book anonymous if present on the main row
                for r in pool:
                    if r.get("book"):
                        chosen["book"] = r["book"]
                        break
            out[f"{nm}|{mk}|{day}"] = chosen
    return {
        "updated": datetime.now(ET).strftime("%Y-%m-%dT%H:%M%z"),
        "note": "Published board prices for the Lab's standard lines only (1+ goals, 1+ points, 3+ shots). Used for Edge % display and sort. Not a model change.",
        "rows": out,
    }


def coverage(players):
    n = len(players)
    c = {k: {"l5": 0, "l10": 0, "season": 0, "last": 0, "h2h_any": 0} for k in MARKETS}
    l5_full = l10_full = 0
    last_n = 0
    h2h_slate = 0
    slate = load(os.path.join(DATA, "slate.json"))
    slate_pids = {str(r["pid"]) for r in slate["rows"]}
    slate_pairs = {(str(r["pid"]), r["opp"]) for r in slate["rows"]}
    for pid, rec in players.items():
        if rec.get("pG", {}).get("l5") and rec["pG"]["l5"][1] >= 5:
            l5_full += 1
        if rec.get("pG", {}).get("l10") and rec["pG"]["l10"][1] >= 10:
            l10_full += 1
        if rec.get("pG", {}).get("last"):
            last_n += 1
        for mk, block in rec.items():
            for w in ("l5", "l10", "season", "last"):
                if block.get(w):
                    c[mk][w] += 1
            if block.get("h2h"):
                c[mk]["h2h_any"] += 1
    have_h2h = 0
    need = 0
    for pid, opp in slate_pairs:
        need += 1
        rec = players.get(pid) or {}
        if (rec.get("pP") or rec.get("pG") or {}).get("h2h", {}).get(opp) or (
            rec.get("pG", {}).get("h2h") or {}
        ).get(opp):
            have_h2h += 1
    return {
        "players_with_rates": n,
        "windows": c,
        "l5_with_5plus_games": l5_full,
        "l10_with_10plus_games": l10_full,
        "with_last_season": last_n,
        "slate_rows": len(slate["rows"]),
        "slate_h2h_with_data": have_h2h,
        "slate_h2h_pairs": need,
        "slate_players": len(slate_pids),
    }


def main():
    players = {}
    missing = 0
    for fn in sorted(os.listdir(PLAYERS_DIR)):
        if not fn.endswith(".json"):
            continue
        pid = fn[:-5]
        p = load(os.path.join(PLAYERS_DIR, fn))
        if not (p.get("log") or p.get("logPrev") or p.get("h2h")):
            missing += 1
            continue
        players[str(p.get("id") or pid)] = rates_for_player(p)

    cov = coverage(players)
    cov["player_files_without_logs"] = missing
    hit = {
        "updated": datetime.now(ET).strftime("%Y-%m-%dT%H:%M%z"),
        "updatedET": datetime.now(ET).strftime("%b %-d, %-I:%M %p ET").replace("AM", "AM").replace("PM", "PM"),
        "lines": {k: v[0] for k, v in MARKETS.items()},
        "note": "Hits / games against the Lab prop line, from existing NHL Lab game logs. L5 and L10 are this season only. A missing window is shown as a dash.",
        "coverage": cov,
        "players": players,
    }
    hit_path = os.path.join(DATA, "prop_hit_rates.json")
    with open(hit_path, "w") as f:
        json.dump(hit, f, separators=(",", ":"))
    print("wrote", hit_path, "players", len(players), "bytes", os.path.getsize(hit_path))
    print("coverage", json.dumps(cov, indent=2))

    props = fetch_props_nhl()
    book = build_book_prices(props)
    # Count how many slate rows get a price
    slate = load(os.path.join(DATA, "slate.json"))
    matched = Counter()
    for r in slate["rows"]:
        keyn = nmk(r["name"])
        for mk in MARKETS:
            k = f"{keyn}|{mk}|{r['date']}"
            if k in book["rows"]:
                matched[mk] += 1
    book["slate_matches"] = dict(matched)
    book["slate_rows"] = len(slate["rows"])
    book_path = os.path.join(DATA, "slate_book.json")
    with open(book_path, "w") as f:
        json.dump(book, f, separators=(",", ":"))
    print("wrote", book_path, "price rows", len(book["rows"]), "slate matches", dict(matched), "bytes", os.path.getsize(book_path))


if __name__ == "__main__":
    main()
