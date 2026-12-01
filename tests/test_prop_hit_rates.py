"""Hit-rate windows must come from real logs and never invent values."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from build_prop_hit_rates import (  # noqa: E402
    aliases,
    h2h_games,
    implied_amer,
    parse_log,
    parse_trail,
    rates_for_player,
    window_rate,
)

ROOT = os.path.join(os.path.dirname(__file__), "..")


def eq(name, a, b):
    if a != b:
        raise SystemExit(f"FAIL {name}: {a!r} != {b!r}")
    print("ok", name)


def test_windows_and_dashes():
    pred = lambda g, a, s: g >= 1
    games = [
        {"gas": (1, 0, 2)},
        {"gas": (0, 1, 4)},
        {"gas": (2, 0, 1)},
    ]
    eq("l5 uses available games only", window_rate(games, pred, 5), [2, 3])
    eq("empty window is None (dash)", window_rate([], pred, 5), None)
    eq("season", window_rate(games, pred), [2, 3])


def test_implied():
    eq("-110", round(implied_amer(-110), 4), round(110 / 210, 4))
    eq("+150", implied_amer(150), 0.4)
    eq("none", implied_amer(None), None)


def test_draisaitl_from_logs():
    path = os.path.join(ROOT, "data", "players", "8477934.json")
    with open(path) as f:
        p = json.load(f)
    rec = rates_for_player(p)
    eq("pG L5", rec["pG"]["l5"], [4, 5])
    eq("pG L10", rec["pG"]["l10"], [6, 10])
    eq("pG season", rec["pG"]["season"], [18, 29])
    eq("pG last", rec["pG"]["last"], [28, 65])
    eq("pP H2H BUF (logs + trail, unique dates)", rec["pP"]["h2h"]["BUF"], [5, 6])
    eq("pG H2H BUF", rec["pG"]["h2h"]["BUF"], [1, 6])
    eq("p3S H2H BUF", rec["p3S"]["h2h"]["BUF"], [4, 6])
    # No invented last-season when missing
    empty = {"log": p["log"], "logPrev": [], "h2h": {}}
    rec2 = rates_for_player(empty)
    eq("missing last season is None", rec2["pG"]["last"], None)
    eq("missing h2h key omitted or empty", rec2["pG"].get("h2h", {}).get("BUF"), None)


def test_h2h_aliases_and_dedup():
    log = [parse_log([1, "2026-10-20", "COL", "UTA", "H", 1, 0, 3, 0, 1000, 0])]
    prev = [parse_log([2, "2025-11-01", "COL", "UTA", "R", 0, 1, 2, 0, 1000, 0])]
    # trail repeats the 2026 game plus an older ARI meeting
    h2h = {
        "UTA": {"trail": [["2026-10-20", "H", 1, 0, 3, "COL"]]},
        "ARI": {"trail": [["2024-02-02", "R", 1, 1, 4, "COL"]]},
    }
    games = h2h_games(log, prev, h2h, "UTA")
    eq("alias UTA includes ARI trail", aliases("UTA"), ("UTA", "ARI", "PHX"))
    eq("dedup trail vs log, keep older ARI", len(games), 3)
    eq("dates unique", sorted(g["date"] for g in games), ["2024-02-02", "2025-11-01", "2026-10-20"])


def test_built_file_matches():
    built = os.path.join(ROOT, "data", "prop_hit_rates.json")
    with open(built) as f:
        d = json.load(f)
    rec = d["players"]["8477934"]["pG"]
    eq("built L5", rec["l5"], [4, 5])
    eq("built H2H BUF", rec["h2h"]["BUF"], [1, 6])
    eq("coverage last season present", d["coverage"]["with_last_season"] >= 800, True)


if __name__ == "__main__":
    test_windows_and_dashes()
    test_implied()
    test_draisaitl_from_logs()
    test_h2h_aliases_and_dedup()
    test_built_file_matches()
    print("all passed")
