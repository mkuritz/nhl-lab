"""Anytime Goal Board reasoning_v2: additive, deterministic, built only from the row's own numbers,
never touches existing fields, frozen rows stay byte-identical, wording rules hold."""
import copy, json, os, re, sys, tempfile
sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import build_anytime_goal as B
import reasoning_v2 as RV
from test_anytime_goal_board import setup, now

BANNED = re.compile(r"\b(picks?|recommend\w*|AI|GPT|Grok|ESPN|NHL\.com|FanDuel|DraftKings|BetMGM|Caesars|Pinnacle|Odds ?API)\b|\u2014", re.I)

ROW = {"pid": 1, "name": "Test Skater", "team": "NSH", "opp": "VAN", "home": False, "pos": "C", "gid": 9, "pG": 0.47, "grade": "A+",
       "line": "Yes 0.5", "price": 105, "book": "Book A", "implied": 0.488, "pp_unit": "PP1", "ev_line": "L2", "pp_toi": 3.8, "pk_rank": 32,
       "xs": 2.28, "l5": [1, 1, 0, 2, 1], "l10": [1, 1, 0, 2, 1, 1, 0, 0, 0, 0], "l5_hits": 4, "l10_hits": 5, "szn_gp": 31, "szn_games_w_goal": 15,
       "szn_goals": 18, "szn_rate": 0.484, "sog10": 2.1, "toi5": 17.9, "opp_ga": 4.42, "opp_ga_rk": 32, "opp_xga": 3.7, "opp_xga_rk": 32,
       "goalie": {"name": "G One", "status": "Projected", "sv": 0.88, "l10_sv": 0.871, "gsax": -4.1, "weak": True}, "status_tag": None}
SRC = {"pP": 0.72, "pk_pct": 0.583, "bG": {"p": 0.44}, "why": ["PP1 against the league's weakest penalty kill"]}

def ok(R):
    assert R["v"] == 1 and R["summary"] and R["risk"] and R["bullets"]
    for b in R["bullets"]:
        assert b["k"] and b["t"]
    txt = " ".join([R["summary"], R["risk"]] + [b["t"] for b in R["bullets"]])
    assert not BANNED.search(txt), BANNED.search(txt).group(0)
    assert not re.search(r"\bNone\b|\bnan\b|\{|\}|\(\(|\)\)|  ", txt)
    return txt

def test_deterministic_and_pure():
    r0 = copy.deepcopy(ROW); s0 = copy.deepcopy(SRC)
    a = RV.build(ROW, SRC); b = RV.build(ROW, SRC)
    assert a == b and ROW == r0 and SRC == s0
    ok(a)

def test_numbers_come_from_the_row():
    txt = ok(RV.build(ROW, SRC))
    for must in ("47%", "+105", "Book A", "4 of his last 5", "15 of 31", "2.28", "3.8"):
        assert must in txt, must

def test_missing_fields_do_not_break():
    for drop in ("goalie", "l5", "l10", "price", "implied", "pp_unit", "xs", "toi5", "opp_xga", "szn_gp", "line", "book"):
        r = {k: v for k, v in ROW.items() if k != drop}
        ok(RV.build(r, SRC)); ok(RV.build(r, None))
    ok(RV.build({"name": "Bare", "team": "A", "opp": "B", "pG": 0.2, "grade": "C"}, None))

def test_risk_flags():
    assert "lineup" in RV.build(dict(ROW, status_tag="Not in lineup"), SRC)["risk"].lower()
    conf = dict(ROW, goalie=dict(ROW["goalie"], status="Confirmed"))
    cold = dict(conf, l5=[0, 0, 0, 0, 0], l5_hits=0)
    assert "last 5" in RV.build(cold, SRC)["risk"].lower() and RV.build(cold, SRC)["risk"] != RV.build(conf, SRC)["risk"]

def test_board_rows_get_reasoning_and_existing_fields_unchanged():
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "a.json"); setup(d); B.run(d, out, now(10))
        new = json.load(open(out))
        rows = new["days"]["2026-11-30"]["rows"]
        assert rows and all(r.get("reasoning_v2") for r in rows)
        for r in rows: ok(r["reasoning_v2"])
        stripped = copy.deepcopy(new)
        for r in stripped["days"]["2026-11-30"]["rows"]: r.pop("reasoning_v2", None)
        # a frozen row (game started) keeps every field on a later run, reasoning included
        setup(d, pG=0.05); B.run(d, out, now(13, 5))
        later = {r["pid"]: r for r in json.load(open(out))["days"]["2026-11-30"]["rows"]}
        first = {r["pid"]: r for r in new["days"]["2026-11-30"]["rows"]}
        assert later[10] == first[10]

def test_builder_survives_reasoning_failure():
    real = RV.build
    RV.build = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("x"))
    try:
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "a.json"); setup(d); B.run(d, out, now(10))
            rows = json.load(open(out))["days"]["2026-11-30"]["rows"]
            assert rows and not any("reasoning_v2" in r for r in rows)
    finally:
        RV.build = real
