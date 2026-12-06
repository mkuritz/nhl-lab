"""Lines pop-up builder: lines come from shared ice time, changes are game to game, nobody is ever dropped,
and public text carries no data-source names or raw book names."""
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import build_hub_lines as B  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")


def eq(name, a, b):
    if a != b:
        raise SystemExit(f"FAIL {name}: {a!r} != {b!r}")
    print("ok", name)


def fake_team(trios, pairs, sec=600):
    """Synthetic per-game team record where each trio / pair shared `sec` seconds and nobody else overlapped."""
    ev, pev = {}, {}
    for k, grp in enumerate(trios + pairs):
        s = sec - 60 * k
        for p in grp: ev[p] = ev.get(p, 0) + s
        for i in range(len(grp)):
            for j in range(i + 1, len(grp)):
                a, b = sorted((grp[i], grp[j])); pev[(a, b)] = s
    return dict(ev=ev, pev=pev, pp={}, pk={}, ppp={}, ppk={}, toi=dict(ev))


def test_lines_from_overlap():
    pos = {1: "L", 2: "C", 3: "R", 4: "L", 5: "C", 6: "R", 7: "L", 8: "C", 9: "R", 10: "L", 11: "C", 12: "R", 21: "D", 22: "D", 23: "D", 24: "D", 25: "D", 26: "D"}
    trios = [[2, 1, 3], [5, 4, 6], [8, 7, 9], [11, 10, 12]]
    pairs = [[21, 22], [23, 24], [25, 26]]
    t = fake_team(trios, pairs)
    F, D = B.build_ev(t, pos, list(pos))
    eq("four forward lines", len(F), 4)
    eq("three D pairs", len(D), 3)
    eq("L1 is the most-used trio, LW-C-RW order", F[0]["p"], [1, 2, 3])
    eq("every trio intact", sorted(sorted(u["p"]) for u in F), sorted(sorted(x) for x in trios))
    eq("pairs intact", sorted(sorted(u["p"]) for u in D), sorted(sorted(x) for x in pairs))


def rec(F, D, dressed, scratches=()):
    return dict(F=[dict(p=u, sec=500) for u in F], D=[dict(p=u, sec=500) for u in D], dressed=list(dressed), scratches=list(scratches))


def test_changes_game_to_game():
    prev = rec([[1, 2, 3], [4, 5, 6], [7, 8, 9], [10, 11, 12]], [[21, 22]], range(1, 13))
    cur = rec([[1, 2, 3], [7, 5, 6], [4, 8, 9], [10, 11, 13]], [[21, 22]], list(range(1, 12)) + [13], scratches=[12])
    ch = B.diff(cur, prev, [dict(p=[1, 2, 3, 7, 21])], [dict(p=[1, 2, 3, 4, 21])], [], [], {}, set())
    k = {(c["pid"], c["kind"]) for c in ch}
    eq("promoted 7 to line 2", (7, "promoted") in k, True)
    eq("demoted 4 to line 3", (4, "demoted") in k, True)
    eq("scratched 12 tagged", (12, "scratched") in k, True)
    eq("13 back in lineup", (13, "returned") in k, True)
    eq("7 added to PP1", (7, "pp1_up") in k, True)
    eq("4 off PP1", (4, "pp1_down") in k, True)
    eq("unchanged L1 not reported", any(c["pid"] in (1, 2, 3) and c["kind"] in ("promoted", "demoted", "new_mates") for c in ch), False)
    for c in ch:
        if not c.get("note"): raise SystemExit(f"FAIL change without prop note: {c}")
    print("ok every change carries a prop note")


def test_same_trio_relabel_is_quiet():
    prev = rec([[1, 2, 3], [4, 5, 6]], [], range(1, 7))
    cur = rec([[4, 5, 6], [1, 2, 3]], [], range(1, 7))
    eq("same trios swapped L1/L2 not reported", B.diff(cur, prev, [], [], [], [], {}, set()), [])


def test_built_file_rules():
    p = os.path.join(ROOT, "data", "hub_lines.json")
    if not os.path.exists(p):
        print("skip built-file checks (data/hub_lines.json not built here)")
        return
    d = json.load(open(p))
    txt = json.dumps({k: v for k, v in d.items() if k != "players"})
    for bad in ("ESPN", "nhle.com", "Daily Faceoff", "DailyFaceoff", "Natural Stat", "Rotowire", "shiftcharts", "api-web"):
        if bad.lower() in txt.lower(): raise SystemExit(f"FAIL source name in public text: {bad}")
    print("ok no data-source names in hub_lines.json")
    for gk, g in d["games"].items():
        for w, sd in g["sides"].items():
            if sd.get("kind") == "none": continue
            in_slots = {p for grp in ("F", "D") for u in sd[grp] for p in u["p"]}
            for u in sd["F"] + sd["D"]:
                for p in u.get("out", []):
                    if p not in u["p"]: raise SystemExit(f"FAIL out-tagged player not kept in his slot {gk} {w} {p}")
            for pid in in_slots:
                if str(pid) not in d["players"]: raise SystemExit(f"FAIL player detail missing {pid}")
    print("ok out-tagged players stay in their slot; every shown player has detail")


def test_sheet_never_shows_raw_book_names():
    js = open(os.path.join(ROOT, "lines-sheet.js")).read()
    eq("anonymized-book filter present", "/^(Book|Exchange) [A-Z]{1,2}$/" in js, True)
    eq("no buzzwords", bool(re.search(r"\bAI\b|A\.I\.|machine learning", js)), False)
    for bad in ("ESPN", "nhle", "Daily Faceoff", "DraftKings", "FanDuel"):
        if bad in js: raise SystemExit(f"FAIL {bad} in lines-sheet.js")
    print("ok no source or book names in lines-sheet.js")


if __name__ == "__main__":
    test_lines_from_overlap()
    test_changes_game_to_game()
    test_same_trio_relabel_is_quiet()
    test_built_file_rules()
    test_sheet_never_shows_raw_book_names()
    print("all hub lines tests passed")
