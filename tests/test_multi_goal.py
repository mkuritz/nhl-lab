"""2+ goal games line: counts come from real logs, and existing fields are untouched."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from build_prop_hit_rates import multi_goal, multi_goal_block, parse_log, rates_for_player  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")


def eq(name, a, b):
    if a != b:
        raise SystemExit(f"FAIL {name}: {a!r} != {b!r}")
    print("ok", name)


def row(gid, date, opp, g):
    return [gid, date, "MIN", opp, "H", g, 0, 3, 0, 1000, 0]


def test_counts():
    log = [parse_log(r) for r in [row(i, f"2026-12-{20-i:02d}", "PIT", g) for i, g in enumerate([0, 2, 1, 3, 0, 2])]]
    eq("2+ in window", multi_goal(log), [3, 6])
    eq("2+ in last 4", multi_goal(log, 4), [2, 4])
    eq("empty is None", multi_goal([]), None)


def test_block_and_additive():
    p = {
        "log": [row(100 + i, f"2026-12-{20-i:02d}", "PIT" if i % 2 else "DAL", g) for i, g in enumerate([2, 0, 1, 2, 0, 0, 3, 1, 0, 2, 0, 1])],
        "logPrev": [row(50, "2026-03-01", "PIT", 2)],
        "h2h": {},
    }
    base = rates_for_player(p)
    eq("no mg2 unless asked (goalies / old callers)", "mg2" in base["pG"], False)
    career = [
        {"gid": 1, "date": "2024-01-01", "opp": "PIT", "gas": (2, 0, 3)},
        {"gid": 2, "date": "2023-01-01", "opp": "ARI", "gas": (1, 0, 3)},
    ]
    rec = rates_for_player(p, None, (career,))
    mg = rec["pG"]["mg2"]
    exp_l10 = sum(1 for r in p["log"][:10] if r[5] >= 2)
    eq("l10", mg["l10"], [exp_l10, 10])
    eq("season", mg["season"], [sum(1 for r in p["log"] if r[5] >= 2), 12])
    pit_season = sum(1 for r in p["log"] if r[3] == "PIT" and r[5] >= 2)
    pit_n = sum(1 for r in p["log"] if r[3] == "PIT")
    eq("opp PIT = career cache + public logs", mg["opp"]["PIT"], [pit_season + 1 + 1, pit_n + 1 + 1])
    eq("mg2 only on pG", [mk for mk in rec if "mg2" in rec[mk]], ["pG"])
    for mk in base:
        for k, v in base[mk].items():
            eq(f"existing {mk}.{k} unchanged", rec[mk][k], v)
    no_cache = rates_for_player(p, None, (None,))["pG"]["mg2"]
    eq("no career cache: season and L10 only", sorted(no_cache), ["l10", "season"])


def test_built_file():
    path = os.path.join(ROOT, "data", "prop_hit_rates.json")
    with open(path) as f:
        d = json.load(f)
    bad = 0
    for pid, rec in d["players"].items():
        mg = rec.get("pG", {}).get("mg2")
        if mg is None:
            continue
        for k in ("l10", "season"):
            v = mg.get(k)
            if v and not (0 <= v[0] <= v[1]):
                bad += 1
        for opp, v in (mg.get("opp") or {}).items():
            if not (0 <= v[0] <= v[1]):
                bad += 1
        if any("mg2" in rec.get(mk, {}) for mk in ("pP", "p3S")):
            bad += 1
    eq("built mg2 values sane", bad, 0)


if __name__ == "__main__":
    test_counts()
    test_block_and_additive()
    test_built_file()
    print("all passed")
