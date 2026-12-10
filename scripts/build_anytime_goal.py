#!/usr/bin/env python3
"""Anytime Goalscorer matchup board for NHL Lab -> data/anytime_goal.json.

Display-only. Reads files NHL Lab already publishes (slate.json model chances, games.json,
players.json + players/*.json official game logs, goalie_starters.json, shotmap/ goalie shot
logs for team xGA, nhl_puckdrop_prices.json, ml_snap.json). It never writes any of them and
never feeds picks, grading, Highlighted plays or alerts.

No hindsight:
  * Every form/season/matchup number for a row uses only games dated BEFORE that row's game.
  * A game's rows are rebuilt only while the game has not started (state FUT/PRE and the
    scheduled puck drop is still ahead). After that the stored rows are frozen verbatim;
    only the result fields (goals, HIT/MISS/VOID) are filled in once the game is final.
  * Grades are absolute bands of the model's own pre-game chance, so a later game on the
    same day can never change an earlier game's grade.
"""
import argparse, datetime as dt, glob, json, os, re, unicodedata, zoneinfo
from collections import defaultdict

ET = zoneinfo.ZoneInfo("America/New_York")
KEEP_DAYS = 10
OPEN = ("FUT", "PRE")
FINAL = ("OFF", "FINAL")
# Absolute grade bands on the model's pre-game anytime-goal chance (backtested calibration
# Nov 14-29: rows priced 30-40% scored 33%, 40%+ scored 48%).
BANDS = [(0.40, "A+"), (0.35, "A"), (0.31, "A-"), (0.27, "B+"), (0.23, "B"), (0.19, "B-"),
         (0.16, "C+"), (0.12, "C"), (0.0, "D")]
STATUS_MAP = [("day-to-day", "Questionable"), ("questionable", "Questionable"), ("doubtful", "Doubtful"),
              ("injured reserve", "Out"), ("out", "Out"), ("suspend", "Out")]


def grade(p):
    for lo, g in BANDS:
        if p is not None and p >= lo: return g
    return "D"


def nk(s):
    return re.sub(r"[^a-z]", "", unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower())


def implied(a):
    if a is None: return None
    return round(100 / (a + 100), 3) if a > 0 else round(-a / (-a + 100), 3)


def status_tag(inj):
    if not inj: return None
    s = (inj.get("status") or "").lower()
    if s in ("ir", "ltir"): return "Out"
    for k, v in STATUS_MAP:
        if k in s: return v
    return None


def game_start(g):
    try:
        return dt.datetime.strptime(g["date"] + " " + g["time"], "%Y-%m-%d %I:%M %p").replace(tzinfo=ET)
    except Exception:
        return None


def is_open(g, now):
    st = game_start(g)
    return g.get("state") in OPEN and (st is None or now < st)


class Ctx:
    def __init__(self, data):
        L = lambda f, d=None: json.load(open(os.path.join(data, f))) if os.path.exists(os.path.join(data, f)) else d
        self.data = data
        self.games = {g["id"]: g for g in L("games.json", [])}
        self.slate = L("slate.json", {"rows": [], "goalies": []})
        self.players = {p["id"]: p for p in L("players.json", [])}
        self.starters = L("goalie_starters.json", {}) or {}
        self.snap = L("ml_snap.json", {}) or {}
        pr = (L("nhl_puckdrop_prices.json", {}) or {}).get("rows", {})
        self.px = {}
        for k, v in pr.items():
            if "|Anytime Goal|" not in k: continue
            try: d = dt.datetime.fromisoformat(v["start"].replace("Z", "+00:00")).astimezone(ET).date().isoformat()
            except Exception: d = k.split("|")[-1]
            self.px[(nk(v.get("player")), d)] = v
        self.logs = {}
        self.logged = set()  # (gid, team) pairs that already have official logs
        for f in glob.glob(os.path.join(data, "players", "*.json")):
            d = json.load(open(f))
            if d.get("pos") == "G": continue
            rows = [r for r in (d.get("log") or []) if len(r) >= 10]
            prev = [r for r in (d.get("logPrev") or []) if len(r) >= 10]
            self.logged.update((r[0], r[2]) for r in rows)
            self.logs[d["id"]] = (sorted(rows, key=lambda r: r[1], reverse=True), sorted(prev, key=lambda r: r[1], reverse=True))
        # team goals-against and xGA by game date (current season, finished games only)
        self.ga = defaultdict(list)  # team -> [(date, ga)]
        for g in self.games.values():
            if g.get("hs") is None or g.get("state") not in FINAL: continue
            self.ga[g["home"]].append((g["date"], g["as_"])); self.ga[g["away"]].append((g["date"], g["hs"]))
        self.xga = defaultdict(lambda: defaultdict(float))  # team -> date -> xGA
        idx = L(os.path.join("shotmap", "index.json"), {}) or {}
        G = idx.get("games") or []
        cur = str(idx.get("cur", ""))[:4]
        for f in glob.glob(os.path.join(data, "shotmap", "g", "*.json")):
            try: d = json.load(open(f))
            except Exception: continue
            for r in d.get("games") or []:
                if len(r) < 6 or r[0] >= len(G): continue
                gm = G[r[0]]
                if cur and not str(gm[0]).startswith(cur): continue
                team = gm[3] if r[2] == gm[2] else gm[2]
                self.xga[team][r[1]] += r[5] or 0
        self.slg = {(g.get("gid"), g.get("team")): g for g in self.slate.get("goalies", [])}

    # ---------- pre-game-only numbers ----------
    def form(self, pid, date):
        cur, prev = self.logs.get(pid, ([], []))
        c = [r for r in cur if r[1] < date]
        p = [r for r in prev if r[1] < date]
        both = c + p
        l5, l10 = both[:5], both[:10]
        gp = len(c); gw = sum(1 for r in c if r[5] > 0); goals = sum(r[5] for r in c)
        shots10 = round(sum(r[7] for r in l10) / len(l10), 1) if l10 else None
        toi5 = round(sum(r[9] for r in l5) / len(l5) / 60, 1) if l5 else None
        return dict(l5=[r[5] for r in l5], l10=[r[5] for r in l10], l5_hits=sum(1 for r in l5 if r[5] > 0),
                    l10_hits=sum(1 for r in l10 if r[5] > 0), szn_gp=gp, szn_games_w_goal=gw, szn_goals=goals,
                    szn_rate=round(gw / gp, 3) if gp else None, sog10=shots10, toi5=toi5)

    def team_def(self, date):
        out = {}
        for t in set(list(self.ga) + list(self.xga)):
            g = [x for d, x in self.ga.get(t, []) if d < date]
            xg = [v for d, v in self.xga.get(t, {}).items() if d < date]
            out[t] = dict(ga=round(sum(g) / len(g), 2) if g else None, xga=round(sum(xg) / len(xg), 2) if xg else None)
        for k in ("ga", "xga"):
            vals = sorted([v[k] for v in out.values() if v[k] is not None])
            for t, v in out.items():  # 32 = allows the most (softest), 1 = allows the least
                v[k + "_rk"] = (sum(1 for x in vals if x < v[k]) + 1) if v[k] is not None else None
        return out

    def goalie(self, gid, team):
        s = self.slg.get((gid, team)) or {}
        c = self.starters.get(f"{gid}|{team}") or {}
        name = c.get("name") or s.get("goalie")
        if not name: return None
        conf = (c.get("status") == "Confirmed") or (s.get("status") == "Confirmed")
        same = not c.get("name") or c.get("name") == s.get("goalie")
        return dict(name=name, status="Confirmed" if conf else "Projected",
                    sv=s.get("sv") if same else None, l10_sv=s.get("l10_sv") if same else None,
                    gsax=s.get("l10_gsax") if same else None, weak=bool(s.get("weak_goalie")) if same else False)


def build_row(ctx, r, gm, tdef, now_iso, src="model"):
    date = gm["date"]; pid = r["pid"]; opp = r.get("opp")
    f = ctx.form(pid, date)
    px = ctx.px.get((nk(r["name"]), date)) or {}
    od = tdef.get(opp, {})
    gl = ctx.goalie(gm["id"], opp)
    pl = ctx.players.get(pid) or {}
    p = r.get("pG")
    row = dict(pid=pid, name=r["name"], team=r["team"], opp=opp, home=bool(r.get("home")), pos=r.get("pos") or pl.get("pos"),
                gid=gm["id"], pG=round(p, 3) if p is not None else None, grade=grade(p), line="Yes 0.5",
                price=px.get("best"), book=px.get("book"), implied=implied(px.get("best")),
                pp_unit=r.get("pp_unit"), ev_line=r.get("ev_line"), pp_toi=r.get("pp_toi"),
                pk_rank=r.get("pk_rank"), xs=r.get("xs"), **f,
                opp_ga=od.get("ga"), opp_ga_rk=od.get("ga_rk"), opp_xga=od.get("xga"), opp_xga_rk=od.get("xga_rk"),
                goalie=gl, status_tag=status_tag(pl.get("inj")), at=now_iso, src=src)
    try:  # reasoning_v2: display-only text built from this row's own pre-game fields; never blocks the build
        import reasoning_v2 as _RV
        rv = _RV.build(row, r)
        if rv: row["reasoning_v2"] = rv
    except Exception as e:
        print("reasoning_v2 skipped:", e)
    return row


def run(data, out, now=None):
    now = now or dt.datetime.now(ET)
    now_iso = now.astimezone(ET).isoformat(timespec="minutes")
    ctx = Ctx(data)
    try: prev = json.load(open(out))
    except Exception: prev = {}
    days = prev.get("days", {})
    slate_rows = defaultdict(list)
    for r in ctx.slate.get("rows", []):
        if r.get("pos") == "G" or r.get("gid") is None: continue
        slate_rows[r["gid"]].append(r)
    dates = sorted(set(ctx.slate.get("days") or []) | set(days) | set(ctx.snap))
    today = now.astimezone(ET).date().isoformat()
    dates = [d for d in dates if d <= today][-KEEP_DAYS:] or [today]
    trim_before = (now.astimezone(ET).date() - dt.timedelta(days=2)).isoformat()
    for date in dates:
        day = days.setdefault(date, {"games": {}, "rows": []})
        if day.get("trimmed"): continue  # settled day: counters already stored, only its top 25 kept
        tdef = ctx.team_def(date)
        old = defaultdict(list)
        for r in day.get("rows", []): old[r["gid"]].append(r)
        rows = []
        for gid, gm in sorted((g["id"], g) for g in ctx.games.values() if g["date"] == date):
            meta = day["games"].get(str(gid), {})
            if is_open(gm, now) and slate_rows.get(gid):
                cur = {}
                for r in slate_rows[gid]:
                    pl = ctx.players.get(r["pid"]) or {}
                    if pl and pl.get("team") and pl["team"] != r["team"]: continue  # traded/released: drop
                    cur[r["pid"]] = build_row(ctx, r, gm, tdef, now_iso)
                for o in old.get(gid, []):  # keep-and-tag: dropped from tonight's list before puck drop
                    if o["pid"] in cur: continue
                    pl = ctx.players.get(o["pid"]) or {}
                    if pl and pl.get("team") and pl["team"] != o["team"]: continue
                    o = dict(o); o["status_tag"] = status_tag(pl.get("inj")) or "Not in lineup"; cur[o["pid"]] = o
                    try:  # only the risk line depends on the tag
                        import reasoning_v2 as _RV
                        if o.get("reasoning_v2"): o["reasoning_v2"] = dict(o["reasoning_v2"], risk=_RV.build(o, None)["risk"])
                    except Exception: pass
                rows += cur.values()
                meta = dict(open=True, at=now_iso)
            elif old.get(gid):
                rows += [dict(o) for o in old[gid]]          # frozen verbatim
                meta = dict(meta, open=False)
            else:
                snap = (ctx.snap.get(date) or {})                # first sight after puck drop: pre-game snapshot only
                fr = [dict(pid=int(k), name=v["name"], team=v["team"], opp=v.get("opp"), pG=v.get("pG"),
                           home=gm["home"] == v["team"]) for k, v in snap.items() if v.get("gid") == gid]
                if fr:
                    rows += [build_row(ctx, r, gm, tdef, None, src="snapshot") | {"at": snap[str(r["pid"])].get("at")} for r in fr]
                    meta = dict(open=False, at=max(snap[str(r["pid"])].get("at") or "" for r in fr), src="snapshot")
                else:
                    continue
            meta.update(away=gm["away"], home=gm["home"], time=gm.get("time"), state=gm.get("state"),
                        score=None if gm.get("hs") is None else [gm["as_"], gm["hs"]])
            day["games"][str(gid)] = meta
        # results (only once final; never changes the frozen pre-game fields)
        for r in rows:
            gm = ctx.games.get(r["gid"]) or {}
            r.pop("res", None); r.pop("goals", None)
            if gm.get("state") not in FINAL or gm.get("hs") is None: continue
            cur, _ = ctx.logs.get(r["pid"], ([], []))
            hit = next((x for x in cur if x[0] == r["gid"]), None)
            team_logged = (r["gid"], r["team"]) in ctx.logged
            if hit is not None: r["goals"] = hit[5]; r["res"] = "HIT" if hit[5] > 0 else "MISS"
            elif team_logged: r["res"] = "VOID"
        rows.sort(key=lambda r: (-(r.get("pG") or 0), r["name"]))
        for i, r in enumerate(rows, 1): r["rank"] = i
        day["rows"] = rows
        day["results"] = summarize(rows)
        if date < trim_before and all(g.get("state") in FINAL for g in day["games"].values()) and not any(r.get("res") is None for r in rows if r["rank"] <= 25):
            day["rows"] = [r for r in rows if r["rank"] <= 25]; day["trimmed"] = True
    days = {d: days[d] for d in sorted(days)[-KEEP_DAYS:]}
    res = dict(updated=now_iso, today=today, bands=[[g, lo] for lo, g in BANDS], days=days,
               note="Model anytime-goal chance and matchup context. Display only; not Highlighted plays.")
    tmp = out + ".tmp"; json.dump(res, open(tmp, "w"), separators=(",", ":"), ensure_ascii=False); os.replace(tmp, out)
    return res


def summarize(rows):
    by = defaultdict(lambda: dict(hit=0, miss=0, void=0, pending=0))
    top = {10: dict(hit=0, miss=0, void=0, pending=0), 25: dict(hit=0, miss=0, void=0, pending=0)}
    for r in rows:
        k = (r.get("res") or "pending").lower()
        by[r["grade"]][k] += 1
        if k in ("hit", "miss"): by[r["grade"]]["exp_sum"] = round(by[r["grade"]].get("exp_sum", 0) + (r.get("pG") or 0), 3)
        for n in top:
            if r["rank"] <= n: top[n][k] += 1
    return dict(by_grade=by, top10=top[10], top25=top[25])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
    ap.add_argument("--data", default=root); ap.add_argument("--out", default=None); ap.add_argument("--now", default=None)
    a = ap.parse_args()
    now = dt.datetime.fromisoformat(a.now).astimezone(ET) if a.now else None
    res = run(a.data, a.out or os.path.join(a.data, "anytime_goal.json"), now)
    print("anytime_goal days:", {d: len(v["rows"]) for d, v in res["days"].items()})
