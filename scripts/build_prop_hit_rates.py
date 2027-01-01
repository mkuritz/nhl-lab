#!/usr/bin/env python3
"""Display-only: compute per-prop hit rates from NHL Lab game logs, and a compact
book-price snapshot for Edge % sorting. Does not change models, picks, or graders."""
from __future__ import annotations

import json
import os
import sys
import tempfile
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


def parse_cache(row):
    # Engine career game-log cache, skaters only (11 fields):
    # [gid, date, team, opp, H/R, g, a, s, ppg, toi, pm]. Goalie rows have 10 fields.
    if not isinstance(row, (list, tuple)) or len(row) != 11:
        return None
    return {"gid": row[0], "date": row[1], "opp": row[3], "gas": (int(row[5] or 0), int(row[6] or 0), int(row[7] or 0))}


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


def recent_games(log, log_prev, h2h, opp, career=None):
    """The 6 most recent meetings vs opp (fewer if the player has fewer).

    The public union (this season + last season logs + the 6-game trail) always
    contains the 6 most recent meetings, so this works without the career cache.
    """
    games = h2h_games(log, log_prev, h2h, opp)
    if career:
        want = set(aliases(opp))
        seen = {g["date"] for g in games}
        for g in career:
            if g["opp"] in want and g["date"] not in seen:
                games.append(g)
                seen.add(g["date"])
        games.sort(key=lambda g: g["date"], reverse=True)
    return games[:6]


def total_games(career, opp):
    """Every cached regular-season meeting vs opp (alias-aware), newest first."""
    want = set(aliases(opp))
    by_key = {}
    for g in career or []:
        if g["opp"] in want:
            by_key.setdefault(g.get("gid") or g["date"], g)
    return sorted(by_key.values(), key=lambda g: g["date"], reverse=True)


def multi_goal(games, n=None):
    """[games with 2+ goals, games] over the newest n games (all if n is None), or None if empty."""
    rows = games if n is None else games[:n]
    if not rows:
        return None
    return pair(sum(1 for r in rows if r["gas"][0] >= 2), len(rows))


def multi_goal_block(p, log, prev, career):
    """2+ goal games for the Goals view (skaters). Additive field "mg2" on pG:
      l10:    2+ goal games in the last 10 games this season (fewer if the player has fewer)
      season: 2+ goal games this season
      opp:    {opponent: [2+ goal games, meetings]} over every regular-season meeting,
              only when the career game-log cache is available for this player
    """
    out = {}
    l10 = multi_goal(log, 10)
    season = multi_goal(log)
    if l10:
        out["l10"] = l10
    if season:
        out["season"] = season
    if career:
        by_gid = {}
        for g in career:
            by_gid.setdefault(g.get("gid") or g["date"], g)
        # Public logs can be newer than the cache; add any game the cache lacks (keyed by date).
        dates = {g["date"] for g in by_gid.values()}
        for r in (p.get("log") or []) + (p.get("logPrev") or []):
            if r[1] not in dates:
                by_gid.setdefault(r[0], parse_log(r))
                dates.add(r[1])
        games = list(by_gid.values())
        h2h = p.get("h2h") or {}
        opps = {g["opp"] for g in games if g.get("opp")}
        opps |= {r["opp"] for r in log + prev if r.get("opp")}
        opps |= set(h2h.keys())
        opp_out = {}
        for opp in sorted(opps):
            if opp in ("ARI", "PHX") and "UTA" in opps:
                continue
            want = set(aliases(opp))
            ms = [g for g in games if g.get("opp") in want]
            v = multi_goal(ms)
            if v:
                opp_out[opp] = v
        if opp_out:
            out["opp"] = opp_out
    return out


def rates_for_player(p, career=None, multi=None):  # multi: (career_rows_or_None,) for skaters, None for goalies
    """career: parsed full-career regular-season rows from the engine cache, or None.

    Existing fields (including "h2h") are unchanged. Adds, per market:
      h2h_recent: last 6 meetings vs each opponent (same hit rule as h2h)
      h2h_total:  every meeting vs each opponent, only when the career cache is given
    """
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
            "h2h_recent": {},
        }
        if career is not None:
            rec["h2h_total"] = {}
        # Build H2H vs every opponent that appears in logs or the h2h dict.
        opps = {r["opp"] for r in log + prev if r.get("opp")}
        opps |= set(h2h.keys())
        for opp in opps:
            if opp in ("ARI", "PHX") and "UTA" in opps:
                continue  # fold into UTA below
            games = h2h_games(log, prev, h2h, opp)
            rec["h2h"][opp] = window_rate(games, pred)
            rec["h2h_recent"][opp] = window_rate(recent_games(log, prev, h2h, opp, career), pred)
            if career is not None:
                rec["h2h_total"][opp] = window_rate(total_games(career, opp), pred)
        # Drop empty h2h keys
        rec["h2h"] = {k: v for k, v in rec["h2h"].items() if v}
        rec["h2h_recent"] = {k: v for k, v in rec["h2h_recent"].items() if v}
        if not rec["h2h_recent"]:
            rec.pop("h2h_recent")
        if career is not None:
            rec["h2h_total"] = {k: v for k, v in rec["h2h_total"].items() if v}
            if not rec["h2h_total"]:
                rec.pop("h2h_total")
        if not rec["h2h"]:
            rec.pop("h2h")
        out[mk] = rec
    if multi and "pG" in out:
        mg = multi_goal_block(p, log, prev, multi[0])
        if mg:
            out["pG"]["mg2"] = mg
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
        print("props_nhl fetch failed:", e)
        return None


def build_book_prices(props):
    """Compact prices for Lab lines only: ATG 0.5, Points 1+, SOG 3+."""
    if not props:
        return {"updated": None, "rows": {}, "note": "No live board prices available for this rebuild."}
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
            same = [r for r in rows if r.get("market") == market and r.get("line") == line]
            pool = same or [r for r in rows if r.get("market") == market]
            for r in pool:
                chosen = pick_price(r, market, line, thresh)
                if chosen:
                    break
            if not chosen:
                continue
            if not chosen.get("book"):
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


def coverage(players, data_dir):
    n = len(players)
    c = {k: {"l5": 0, "l10": 0, "season": 0, "last": 0, "h2h_any": 0} for k in MARKETS}
    l5_full = l10_full = 0
    last_n = 0
    slate = load(os.path.join(data_dir, "slate.json"))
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
        h2h = ((rec.get("pG") or {}).get("h2h") or {})
        if h2h.get(opp) or ((rec.get("pP") or {}).get("h2h") or {}).get(opp):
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


def load_existing(path):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return None


def write_json_atomic(path, obj):
    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=os.path.basename(path) + ".", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(obj, f, separators=(",", ":"))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except Exception:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def is_good_hit(obj):
    return isinstance(obj, dict) and isinstance(obj.get("players"), dict) and len(obj["players"]) > 0


def is_good_book(obj):
    return isinstance(obj, dict) and isinstance(obj.get("rows"), dict) and len(obj["rows"]) > 0


def keep_or_write(path, new_obj, is_good, label):
    """Write new_obj only if it looks usable; otherwise keep the last good file."""
    old = load_existing(path)
    if is_good(new_obj):
        write_json_atomic(path, new_obj)
        return True
    if is_good(old):
        print(f"{label}: rebuild produced no usable data; kept last good file")
        return False
    print(f"{label}: rebuild produced no usable data and no last good file to keep")
    return False


def load_career_cache(cache_dir):
    """{pid: [parsed skater rows]} from the engine's private game-log cache, or None."""
    if not cache_dir or not os.path.isdir(cache_dir):
        return None
    out = {}
    for fn in os.listdir(cache_dir):
        if not fn.endswith(".json"):
            continue
        try:
            c = load(os.path.join(cache_dir, fn))
        except Exception:
            continue
        rows = []
        for k, v in (c or {}).items():
            if str(k).isdigit() and isinstance(v, list):
                for r in v:
                    pr = parse_cache(r)
                    if pr:
                        rows.append(pr)
        if rows:
            out[fn[:-5]] = rows
    return out or None


def main(data_dir=None, gl_cache=None):
    data_dir = os.path.abspath(data_dir or os.path.join(ROOT, "data"))
    gl_cache = gl_cache or os.environ.get("NHL_GL_CACHE") or None
    career_by_pid = load_career_cache(gl_cache)
    if gl_cache and career_by_pid is None:
        print("h2h total: career game-log cache not readable at", gl_cache, "- totals omitted, Recent still built")
    elif career_by_pid is None:
        print("h2h total: no career game-log cache given - totals omitted, Recent still built")
    players_dir = os.path.join(data_dir, "players")
    status = 0

    try:
        if not os.path.isdir(players_dir):
            raise FileNotFoundError(f"missing player logs at {players_dir}")
        players = {}
        missing = 0
        for fn in sorted(os.listdir(players_dir)):
            if not fn.endswith(".json"):
                continue
            pid = fn[:-5]
            p = load(os.path.join(players_dir, fn))
            if not (p.get("log") or p.get("logPrev") or p.get("h2h")):
                missing += 1
                continue
            key = str(p.get("id") or pid)
            career = None
            if career_by_pid is not None and p.get("pos") != "G":
                career = career_by_pid.get(key) or career_by_pid.get(pid)
            # 2+ goal games: skaters only. Opponent totals need this player's career cache rows.
            multi = None if p.get("pos") == "G" else (career or None,)
            players[key] = rates_for_player(p, career, multi)

        cov = coverage(players, data_dir)
        cov["player_files_without_logs"] = missing
        hit = {
            "updated": datetime.now(ET).strftime("%Y-%m-%dT%H:%M%z"),
            "updatedET": datetime.now(ET).strftime("%b %-d, %-I:%M %p ET"),
            "lines": {k: v[0] for k, v in MARKETS.items()},
            "note": "Hits / games against the Lab prop line, from existing NHL Lab game logs. L5 and L10 are this season only. A missing window is shown as a dash.",
            "coverage": cov,
            "players": players,
        }
        hit_path = os.path.join(data_dir, "prop_hit_rates.json")
        if keep_or_write(hit_path, hit, is_good_hit, "hit rates"):
            print("wrote", hit_path, "players", len(players), "bytes", os.path.getsize(hit_path))
            print("coverage", json.dumps(cov, indent=2))
        else:
            status = 1
    except Exception as e:
        print("hit rates rebuild failed; kept last good file:", e)
        status = 1

    try:
        props = fetch_props_nhl()
        book_path = os.path.join(data_dir, "slate_book.json")
        if props is None:
            print("book prices: fetch failed; kept last good file")
            status = 1
        else:
            book = build_book_prices(props)
            slate = load(os.path.join(data_dir, "slate.json"))
            matched = Counter()
            for r in slate["rows"]:
                keyn = nmk(r["name"])
                for mk in MARKETS:
                    k = f"{keyn}|{mk}|{r['date']}"
                    if k in book["rows"]:
                        matched[mk] += 1
            book["slate_matches"] = dict(matched)
            book["slate_rows"] = len(slate["rows"])
            if keep_or_write(book_path, book, is_good_book, "book prices"):
                print("wrote", book_path, "price rows", len(book["rows"]), "slate matches", dict(matched), "bytes", os.path.getsize(book_path))
            else:
                status = 1
    except Exception as e:
        print("book prices rebuild failed; kept last good file:", e)
        status = 1

    return status


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="NHL Lab prop hit rates (display only)")
    ap.add_argument("--data-dir", default=None)
    ap.add_argument("--gl-cache", default=None, help="engine data/cache/gl dir; enables Total H2H (env NHL_GL_CACHE)")
    a = ap.parse_args()
    sys.exit(main(a.data_dir, a.gl_cache))
