"""Anytime Goal Board: rows freeze at puck drop, a game's own result never feeds its row,
keep-and-tag, traded players dropped, results graded HIT/MISS/VOID."""
import datetime as dt, json, os, sys, tempfile, zoneinfo
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import build_anytime_goal as B
ET = zoneinfo.ZoneInfo("America/New_York")
W = lambda d, f, o: json.dump(o, open(os.path.join(d, f), "w"))

def setup(d, state="FUT", pG=0.40, extra_log=None, slate_extra=True, inj=None, team2="EDM"):
    os.makedirs(os.path.join(d, "players"), exist_ok=True)
    W(d, "games.json", [
        {"id": 1, "date": "2026-11-30", "time": "1:00 PM", "away": "OTT", "home": "NSH", "state": state,
         "as_": 2 if state == "OFF" else None, "hs": 3 if state == "OFF" else None},
        {"id": 2, "date": "2026-11-30", "time": "7:00 PM", "away": "EDM", "home": "NYR", "state": "FUT", "as_": None, "hs": None},
        {"id": 0, "date": "2026-11-28", "time": "7:00 PM", "away": "NSH", "home": "OTT", "state": "OFF", "as_": 1, "hs": 4}])
    rows = [{"pid": 10, "name": "Alpha One", "team": "OTT", "pos": "C", "gid": 1, "date": "2026-11-30", "opp": "NSH", "home": False, "pG": pG, "pp_unit": "PP1"},
            {"pid": 20, "name": "Beta Two", "team": "EDM", "pos": "L", "gid": 2, "date": "2026-11-30", "opp": "NYR", "home": False, "pG": 0.30}]
    if slate_extra:
        rows.append({"pid": 30, "name": "Gamma Three", "team": "OTT", "pos": "D", "gid": 1, "date": "2026-11-30", "opp": "NSH", "home": False, "pG": 0.10})
    W(d, "slate.json", {"days": ["2026-11-30"], "rows": rows, "goalies": []})
    W(d, "players.json", [{"id": 10, "team": "OTT", "pos": "C"}, {"id": 20, "team": team2, "pos": "L", "inj": inj},
                          {"id": 30, "team": "OTT", "pos": "D"}])
    log10 = [[0, "2026-11-28", "OTT", "NSH", "H", 1, 0, 3, 0, 1100, 1]] + (extra_log or [])
    W(d, "players/10.json", {"id": 10, "pos": "C", "log": log10, "logPrev": []})
    W(d, "players/20.json", {"id": 20, "pos": "L", "log": [], "logPrev": []})
    W(d, "players/30.json", {"id": 30, "pos": "D", "log": [[0, "2026-11-28", "OTT", "NSH", "H", 0, 0, 1, 0, 900, 0]], "logPrev": []})

def now(h, m=0): return dt.datetime(2026, 11, 30, h, m, tzinfo=ET)

def test_freeze_and_no_hindsight():
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "anytime_goal.json")
        setup(d); B.run(d, out, now(10))
        r0 = {r["pid"]: r for r in json.load(open(out))["days"]["2026-11-30"]["rows"]}
        assert r0[10]["grade"] == "A+" and r0[10]["l5"] == [1] and "res" not in r0[10]
        # game 1 is final, model number moved, and the result is now in his log: row must not change
        setup(d, state="OFF", pG=0.05, extra_log=[[1, "2026-11-30", "OTT", "NSH", "R", 2, 0, 5, 1, 1200, 1]])
        B.run(d, out, now(23))
        r1 = {r["pid"]: r for r in json.load(open(out))["days"]["2026-11-30"]["rows"]}
        for k in ("pG", "grade", "l5", "l10", "szn_gp", "szn_rate", "at"):
            assert r1[10][k] == r0[10][k], k
        assert r1[10]["res"] == "HIT" and r1[10]["goals"] == 2
        assert r1[30]["res"] == "VOID"  # no box-score line for his team's final game = did not play
        assert "res" not in r1[20]  # game 2 not final

def test_start_time_locks_even_if_feed_says_fut():
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "a.json"); setup(d); B.run(d, out, now(12))
        setup(d, pG=0.05); B.run(d, out, now(13, 5))  # past 1:00 PM puck drop, feed still FUT
        r = {x["pid"]: x for x in json.load(open(out))["days"]["2026-11-30"]["rows"]}
        assert r[10]["pG"] == 0.40

def test_keep_and_tag_and_void():
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "a.json"); setup(d); B.run(d, out, now(10))
        setup(d, slate_extra=False); B.run(d, out, now(11))
        r = {x["pid"]: x for x in json.load(open(out))["days"]["2026-11-30"]["rows"]}
        assert r[30]["status_tag"] == "Not in lineup"
        setup(d, state="OFF", slate_extra=False, extra_log=[[1, "2026-11-30", "OTT", "NSH", "R", 0, 0, 1, 0, 1200, 0]])
        B.run(d, out, now(23))
        r = {x["pid"]: x for x in json.load(open(out))["days"]["2026-11-30"]["rows"]}
        assert r[30]["res"] == "VOID" and r[10]["res"] == "MISS"

def test_questionable_kept_traded_dropped():
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "a.json"); setup(d, inj={"status": "Day-To-Day"}); B.run(d, out, now(10))
        r = {x["pid"]: x for x in json.load(open(out))["days"]["2026-11-30"]["rows"]}
        assert r[20]["status_tag"] == "Questionable"
        setup(d, team2="SJS"); B.run(d, out, now(11))
        r = {x["pid"]: x for x in json.load(open(out))["days"]["2026-11-30"]["rows"]}
        assert 20 not in r

def test_grade_bands():
    assert [B.grade(x) for x in (0.45, 0.36, 0.32, 0.28, 0.24, 0.2, 0.17, 0.13, 0.05)] == ["A+", "A", "A-", "B+", "B", "B-", "C+", "C", "D"]
