#!/usr/bin/env python3
"""NHL Hub "Lines" pop-up data -> data/hub_lines.json (+ data/lines_history.json snapshot store).

Display only. Never writes any other file, never feeds projections, picks, grading, alerts or boards.

Lines are inferred, game by game, from official league shift data:
  * 5v5 forward trios / D pairs = the combinations that shared the most 5-on-5 ice time in the team's MOST RECENT game
    (so a coach's line change shows up after one game instead of being averaged away).
  * PP / PK units use the last up-to-3 games weighted 1 / 0.5 / 0.25 (special-teams time per game is small and noisy).
  * For a game in progress or final today, tonight's own shifts are used once enough of the game has been played.
  * Dressed players and healthy scratches come from the official game sheet once it is posted (about puck drop).
  * Before that, the lineup is PROJECTED = last game's lines, with players now listed Out / IR tagged in place.
Each processed game is stored once in lines_history.json (compact), so a run only fetches games it has not seen.
Game-to-game changes compare the projected (or tonight's) lines with the previous game's lines.
On any failure the previous files are kept (exit 0, warning printed).
"""
import argparse, datetime as dt, json, os, sys, time, urllib.request, zoneinfo
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations

ET = zoneinfo.ZoneInfo("America/New_York")
UA = {"User-Agent": "Mozilla/5.0 (SportsLabs NHL Hub lines)"}
KEEP_GAMES = 6          # per team in lines_history.json
KEEP_DAYS = 14          # daily snapshots kept
FINAL = ("OFF", "FINAL")
LIVE = ("LIVE", "CRIT")
MIN_LIVE_SEC = 900      # tonight's shifts replace the projection after ~15 min of game clock
OUT_WORDS = ("out", "injured", "ir", "suspend")


def now_et():
    return dt.datetime.now(ET)


def get(url, tries=3):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20) as r:
                return json.load(r)
        except Exception:
            time.sleep(1.5 * (i + 1))
    return None


def mmss(t):
    try:
        m, s = str(t).split(":"); return int(m) * 60 + int(s)
    except Exception:
        return None


# ---------------------------------------------------------------- per-game parse
def parse_game(gid):
    """Return {team: record} from official shift data + play-by-play + game sheet; None if not available yet."""
    sh = get(f"https://api.nhle.com/stats/rest/en/shiftcharts?cayenneExp=gameId={gid}")
    pbp = get(f"https://api-web.nhle.com/v1/gamecenter/{gid}/play-by-play")
    rr = get(f"https://api-web.nhle.com/v1/gamecenter/{gid}/right-rail")
    if not pbp: return None
    home, away = pbp["homeTeam"]["abbrev"], pbp["awayTeam"]["abbrev"]
    tid = {pbp["homeTeam"]["id"]: home, pbp["awayTeam"]["id"]: away}
    pos, names, nums, dressed = {}, {}, {}, {home: [], away: []}
    for r in pbp.get("rosterSpots") or []:
        pid = r["playerId"]; t = tid.get(r.get("teamId"))
        if not t: continue
        pos[pid] = r.get("positionCode") or "F"
        names[pid] = f'{(r.get("firstName") or {}).get("default", "")} {(r.get("lastName") or {}).get("default", "")}'.strip()
        nums[pid] = r.get("sweaterNumber")
        dressed[t].append(pid)
    scr = {home: [], away: []}
    gi = (rr or {}).get("gameInfo") or {}
    for side, t in (("homeTeam", home), ("awayTeam", away)):
        for s in (gi.get(side) or {}).get("scratches") or []:
            scr[t].append(s["id"])
            names.setdefault(s["id"], f'{(s.get("firstName") or {}).get("default", "")} {(s.get("lastName") or {}).get("default", "")}'.strip())
    ev = []
    for p in pbp.get("plays") or []:
        sc = p.get("situationCode"); per = (p.get("periodDescriptor") or {}).get("number", 1)
        t = mmss(p.get("timeInPeriod", ""))
        if sc and len(sc) == 4 and t is not None and per <= 4: ev.append(((per - 1) * 1200 + t, sc))
    ev.sort()
    shifts = {}
    for r in (sh or {}).get("data") or []:
        if r.get("typeCode") != 517 or (r.get("period") or 9) > 4: continue
        a, b = mmss(r.get("startTime")), mmss(r.get("endTime"))
        if a is None or b is None or b <= a: continue
        off = (r["period"] - 1) * 1200
        shifts.setdefault((r["teamAbbrev"], r["playerId"]), []).append((off + a, off + b))
    end = max((b for v in shifts.values() for _, b in v), default=0)
    # state per second
    st = ["1551"] * (end + 1); j = 0; cur = "1551"
    for s in range(end + 1):
        while j < len(ev) and ev[j][0] <= s: cur = ev[j][1]; j += 1
        st[s] = cur
    out = {}
    for team, side in ((home, "h"), (away, "a")):
        on = [[] for _ in range(end + 1)]
        for (tm, pid), v in shifts.items():
            if tm != team: continue
            for a, b in v:
                for s in range(a, min(b, end + 1)): on[s].append(pid)
        toi, evs, pps, pks, pev, ppp, ppk = {}, {}, {}, {}, {}, {}, {}
        for s in range(end):
            c = st[s]; ag, ask, hsk, hg = int(c[0]), int(c[1]), int(c[2]), int(c[3])
            mine, theirs = (hsk, ask) if side == "h" else (ask, hsk)
            goalies_in = ag == 1 and hg == 1
            kind = "ev" if (mine == theirs == 5 and goalies_in) else "pp" if (mine > theirs and goalies_in) else "pk" if (mine < theirs and goalies_in) else None
            sk = [p for p in on[s] if pos.get(p) != "G"]
            for p in on[s]: toi[p] = toi.get(p, 0) + 1
            if not kind: continue
            d, pd = {"ev": (evs, pev), "pp": (pps, ppp), "pk": (pks, ppk)}[kind]
            for p in sk: d[p] = d.get(p, 0) + 1
            for x, y in combinations(sorted(sk), 2): pd[(x, y)] = pd.get((x, y), 0) + 1
        out[team] = dict(toi=toi, ev=evs, pp=pps, pk=pks, pev=pev, ppp=ppp, ppk=ppk)
    gs = pbp.get("gameState")
    return dict(gid=gid, date=pbp.get("gameDate"), state=gs, home=home, away=away, clock=end, pos=pos, names=names, nums=nums,
                dressed=dressed, scratches=scr, teams=out)


def ov(d, a, b):
    return d.get((a, b) if a < b else (b, a), 0)


SEASON_TOI = {}   # pid -> season avg TOI (min), filled in main(); steadies line order for balanced teams


def line_rank(units, t):
    if not units: return units
    ev = [sum(t["ev"].get(p, 0) for p in u["p"]) / max(1, len(u["p"])) for u in units]
    sz = [sum(SEASON_TOI.get(int(p), 0) for p in u["p"]) / max(1, len(u["p"])) for u in units]
    nz = lambda a: [(x - min(a)) / ((max(a) - min(a)) or 1) for x in a]
    e, z = nz(ev), nz(sz)
    sc = [0.6 * e[i] + 0.4 * z[i] for i in range(len(units))]
    return [u for _, u in sorted(zip(sc, units), key=lambda x: -x[0])]


def build_ev(t, pos, dressed):
    F = [p for p in dressed if pos.get(p) in ("C", "L", "R") and t["ev"].get(p, 0) > 0]
    D = [p for p in dressed if pos.get(p) == "D" and t["ev"].get(p, 0) > 0]
    lines, rem = [], list(F)
    for _ in range(4):
        if len(rem) < 3:
            if rem and len(lines) == 3: lines.append(dict(p=list(rem), sec=0)); rem = []
            break
        best = max(combinations(rem, 3), key=lambda c: (ov(t["pev"], c[0], c[1]) + ov(t["pev"], c[0], c[2]) + ov(t["pev"], c[1], c[2]), sum(t["ev"].get(x, 0) for x in c)))
        sec = min(ov(t["pev"], best[0], best[1]), ov(t["pev"], best[0], best[2]), ov(t["pev"], best[1], best[2]))
        lines.append(dict(p=list(best), sec=sec)); rem = [p for p in rem if p not in best]
    lines = line_rank(lines, t)
    pairs, rem = [], list(D)
    for _ in range(3):
        if len(rem) < 2: break
        a, b = max(combinations(rem, 2), key=lambda c: (ov(t["pev"], *c), t["ev"].get(c[0], 0) + t["ev"].get(c[1], 0)))
        pairs.append(dict(p=[a, b], sec=ov(t["pev"], a, b))); rem = [p for p in rem if p not in (a, b)]
    pairs = line_rank(pairs, t)
    for u in lines: u["p"] = order_fwd(u["p"], pos)
    for u in pairs: u["p"] = sorted(u["p"], key=lambda p: -t["ev"].get(p, 0))
    return lines, pairs


def order_fwd(trio, pos):
    """Left wing - center - right wing where positions allow."""
    L = [p for p in trio if pos.get(p) == "L"]; C = [p for p in trio if pos.get(p) == "C"]; R = [p for p in trio if pos.get(p) == "R"]
    out = [None, None, None]
    if C: out[1] = C.pop(0)
    if L: out[0] = L.pop(0)
    if R: out[2] = R.pop(0)
    rest = L + C + R
    for i in range(3):
        if out[i] is None and rest: out[i] = rest.pop(0)
    return [p for p in out if p is not None] + rest


def build_special(acc, key_s, key_p, size, n_units, min_sec):
    cand = sorted([p for p, s in acc[key_s].items() if s >= min_sec], key=lambda p: -acc[key_s][p])
    units, used = [], set()
    for _ in range(n_units):
        rem = [p for p in cand if p not in used]
        if not rem: break
        a = rem[0]; mates = sorted(rem[1:], key=lambda x: -ov(acc[key_p], a, x))[:size - 1]
        mates = [m for m in mates if ov(acc[key_p], a, m) >= min_sec / 2] or mates[:size - 1]
        u = [a] + mates; used |= set(u); units.append(dict(p=u, sec=int(acc[key_s][a])))
    return units


def blend_special(recs):
    acc = dict(pp={}, pk={}, ppp={}, ppk={})
    for w, r in zip((1.0, 0.5, 0.25), recs):
        for k in acc:
            for key, v in (r.get(k) or {}).items():
                key = tuple(int(x) for x in key.split("-")) if isinstance(key, str) and "-" in key else (int(key) if isinstance(key, str) else key)
                acc[k][key] = acc[k].get(key, 0) + w * v
    return acc


def compact_team(g, team):
    """Per-game record stored in history (lines + the special-teams numbers needed to blend later)."""
    t = g["teams"][team]; dressed = g["dressed"][team]
    lines, pairs = build_ev(t, g["pos"], dressed)
    gl = [p for p in dressed if g["pos"].get(p) == "G"]
    starter = max(gl, key=lambda p: t["toi"].get(p, 0)) if gl else None
    k = lambda d: {f"{a}-{b}": v for (a, b), v in d.items() if v >= 10}
    return dict(gid=g["gid"], date=g["date"], opp=g["away"] if g["home"] == team else g["home"], home=g["home"] == team,
                state=g["state"], clock=g["clock"], F=lines, D=pairs, G=starter,
                dressed=dressed, scratches=g["scratches"][team],
                toi={str(p): v for p, v in t["toi"].items()}, ev={str(p): v for p, v in t["ev"].items()},
                pp={str(p): v for p, v in t["pp"].items()}, pk={str(p): v for p, v in t["pk"].items()},
                ppp=k(t["ppp"]), ppk=k(t["ppk"]),
                pos={str(p): g["pos"].get(p) for p in dressed + g["scratches"][team]},
                names={str(p): g["names"].get(p, "") for p in dressed + g["scratches"][team]},
                nums={str(p): g["nums"].get(p) for p in dressed})


# ---------------------------------------------------------------- changes
def slots(rec, pp_units=None, pk_units=None):
    s = {}
    for i, u in enumerate(rec.get("F") or []):
        for p in u["p"]: s[int(p)] = ("F", i + 1)
    for i, u in enumerate(rec.get("D") or []):
        for p in u["p"]: s[int(p)] = ("D", i + 1)
    return s


def mates(rec, pid):
    for grp in ("F", "D"):
        for u in rec.get(grp) or []:
            if pid in [int(x) for x in u["p"]]: return {int(x) for x in u["p"]} - {pid}
    return set()


def unit_sec(rec, pid):
    for grp in ("F", "D"):
        for u in rec.get(grp) or []:
            if pid in [int(x) for x in u["p"]]: return u.get("sec") or 0
    return 0


def unit_of(units, pid):
    for i, u in enumerate(units or []):
        if pid in [int(x) for x in u["p"]]: return i + 1
    return 0


NOTE = {
    "promoted": "More even-strength minutes with better linemates: points and shots chances tick up.",
    "demoted": "Fewer minutes in a lower group: points and shots chances lean lower.",
    "new_mates": "Same slot, new linemates: watch whether the new combo creates chances.",
    "pp1_up": "PP1 time is the biggest driver of points: a clear boost to points and goal chances.",
    "pp1_down": "Lost PP1 time: points chances take the biggest hit.",
    "pp_on": "Added to a power-play unit: small boost to points.",
    "pp_off": "No longer on a power-play unit: points chances lean lower.",
    "pk_on": "Now killing penalties: more total minutes, little scoring upside.",
    "scratched": "Not dressing: any of his props would void.",
    "out": "Listed out: any of his props would void.",
    "returned": "Back in the lineup: his numbers use his normal role until a game is played.",
    "dtd": "Day-to-day: check closer to puck drop.",
    "not_dressed": "Not dressed tonight: any of his props would void.",
    "dressed": "Dressed tonight: his line spot shows once enough of the game is played.",
    "goalie": "A different goalie changes the opponent's scoring chances more than any skater move.",
}


def diff(cur, prev, cur_pp, prev_pp, cur_pk, prev_pk, names, unavailable):
    out = []
    if not prev: return out
    cs, ps = slots(cur), slots(prev)
    nm = lambda p: names.get(str(p)) or names.get(p) or str(p)
    pd = {int(p) for p in prev.get("dressed") or []}
    cd = {int(p) for p in cur.get("dressed") or []}
    cscr = {int(p) for p in cur.get("scratches") or []}
    seen = set()
    for p in sorted(set(cs) | set(ps) | (pd - cd), key=lambda x: (cs.get(x, ("Z", 9)), x)):
        if p in seen: continue
        seen.add(p)
        c, q = cs.get(p), ps.get(p)
        lab = lambda s: ("Line " if s[0] == "F" else "Pair ") + str(s[1])
        same_unit = c and q and mates(cur, p) == mates(prev, p) and mates(cur, p)
        if same_unit and abs(c[1] - q[1]) < 2: continue
        weak = c and q and (unit_sec(cur, p) < 120 or unit_sec(prev, p) < 120)   # leftover / injury-shortened unit: no level call
        if c and q and c[0] == q[0]:
            if weak and c[1] != q[1]:
                new = mates(cur, p) - mates(prev, p)
                if new: out.append(dict(pid=p, kind="new_mates", text=f"{lab(c)}, now with {', '.join(nm(x) for x in sorted(new))} (limited time together)", note=NOTE["new_mates"]))
            elif c[1] < q[1]: out.append(dict(pid=p, kind="promoted", text=f"Up to {lab(c)} from {lab(q)}", note=NOTE["promoted"]))
            elif c[1] > q[1]: out.append(dict(pid=p, kind="demoted", text=f"Down to {lab(c)} from {lab(q)}", note=NOTE["demoted"]))
            else:
                new = mates(cur, p) - mates(prev, p)
                if new: out.append(dict(pid=p, kind="new_mates", text=f"{lab(c)}, now with {', '.join(nm(x) for x in sorted(new))}", note=NOTE["new_mates"]))
        elif c and not q:
            if p in unavailable: continue
            out.append(dict(pid=p, kind="returned", text=f"Back in the lineup on {lab(c)}", note=NOTE["returned"]))
        elif q and not c and p in pd:
            if p in unavailable: out.append(dict(pid=p, kind="out", text=f"Out (was {lab(q)})", note=NOTE["out"]))
            elif p in cscr: out.append(dict(pid=p, kind="scratched", text=f"Scratched (was {lab(q)})", note=NOTE["scratched"]))
    for p in sorted(set().union(*[set(map(int, u["p"])) for u in (cur_pp or []) + (prev_pp or [])]) if (cur_pp or prev_pp) else []):
        a, b = unit_of(cur_pp, p), unit_of(prev_pp, p)
        if p in unavailable or a == b: continue
        if a == 1: out.append(dict(pid=p, kind="pp1_up", text="Moved up to PP1" if b else "Added to PP1", note=NOTE["pp1_up"]))
        elif b == 1 and a: out.append(dict(pid=p, kind="pp1_down", text="Moved from PP1 to PP2", note=NOTE["pp1_down"]))
        elif b == 1: out.append(dict(pid=p, kind="pp1_down", text="Off the power play (was PP1)", note=NOTE["pp1_down"]))
        elif a and not b: out.append(dict(pid=p, kind="pp_on", text=f"Added to PP{a}", note=NOTE["pp_on"]))
        elif b and not a: out.append(dict(pid=p, kind="pp_off", text=f"Off the power play (was PP{b})", note=NOTE["pp_off"]))
    for p in sorted(set().union(*[set(map(int, u["p"])) for u in (cur_pk or [])]) if cur_pk else []):
        if p in unavailable: continue
        if not unit_of(prev_pk, p): out.append(dict(pid=p, kind="pk_on", text=f"Now on PK{unit_of(cur_pk, p)}", note=NOTE["pk_on"]))
    return out


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data"))
    ap.add_argument("--no-fetch", action="store_true", help="use only lines_history.json (tests)")
    a = ap.parse_args()
    DD = a.data_dir
    J = lambda n, d=None: json.load(open(os.path.join(DD, n))) if os.path.exists(os.path.join(DD, n)) else d
    games, players, slate = J("games.json", []), J("players.json", []), J("slate.json", {}) or {}
    hot = {h["pid"]: h for h in (J("hot.json", []) or [])}
    gstart = J("goalie_starters.json", {}) or {}
    hist = J("lines_history.json", {}) or {}
    H = hist.setdefault("games", {}); daily = hist.setdefault("daily", {})
    PL = {p["id"]: p for p in players}
    for p in players:
        if (p.get("cur") or {}).get("toi"): SEASON_TOI[p["id"]] = float(p["cur"]["toi"])
    now = now_et(); today = now.strftime("%Y-%m-%d")
    days = sorted(set((slate.get("days") or []) + [today]))
    upcoming_days = [d for d in days if d >= today][:2] or [today]
    up = [g for g in games if g["date"] in upcoming_days]
    teams_up = sorted({g["away"] for g in up} | {g["home"] for g in up})
    # 1) finals not yet in history (last 3 per team for every team that plays soon; last 1 for the rest)
    finals = [g for g in games if g["state"] in FINAL]
    need = set()
    allteams = sorted({g["away"] for g in games} | {g["home"] for g in games})
    for ab in allteams:
        have = {r["gid"] for r in H.get(ab, []) if r.get("state") in FINAL}
        tg = [g for g in finals if ab in (g["home"], g["away"])][-(3 if ab in teams_up else 1):]
        need |= {g["id"] for g in tg if g["id"] not in have}
    def start_et(g):
        try: return dt.datetime.strptime(f'{g["date"]} {g.get("time") or "7:00 PM"}', "%Y-%m-%d %I:%M %p").replace(tzinfo=ET)
        except Exception: return None
    live_today = [g for g in up if g["date"] == today and (g["state"] in LIVE + FINAL or ((start_et(g) or now) - now).total_seconds() <= 5400)]
    need |= {g["id"] for g in live_today}
    parsed = {}
    if not a.no_fetch and need:
        with ThreadPoolExecutor(6) as ex:
            for gid, res in zip(sorted(need), ex.map(parse_game, sorted(need))):
                if res: parsed[gid] = res
    for gid, g in parsed.items():
        for team in (g["home"], g["away"]):
            if not g["dressed"][team]: continue
            rec = compact_team(g, team)
            lst = [r for r in H.get(team, []) if r["gid"] != gid] + [rec]
            lst.sort(key=lambda r: (r["date"], r["gid"]))
            H[team] = lst[-KEEP_GAMES:]
    # 2) per upcoming game, per side
    LASTPLAYED = {}
    for ab, lst in H.items():
        for r in lst:
            for q in r.get("dressed") or []: LASTPLAYED[int(q)] = max(LASTPLAYED.get(int(q), ""), r["date"])

    def inj(pid):
        p = PL.get(int(pid)); i = (p or {}).get("inj") or {}
        s = str(i.get("status", "")).lower()
        if i and LASTPLAYED.get(int(pid), "") > str(i.get("date") or ""): return ""
        return ("Out" if s.startswith(OUT_WORDS) else "Day-to-day" if ("day" in s or "quest" in s) else (i.get("status") or "")) if i else ""
    G_BY = {}
    for r in (slate.get("goalies") or []):
        G_BY[(r.get("gid"), r.get("team"))] = r
    OUT = dict(updated=now.isoformat(timespec="minutes"), updatedET=now.strftime("%b %-d, %-I:%M %p ET"), games={}, teams={}, players={},
               method="Lines are inferred from shared ice time in official league shift data, game by game. Even-strength lines and pairs "
                      "come from each team's most recent game; power-play and penalty-kill units blend the last three games. Before the "
                      "game sheet is posted the lineup is projected from the last game.", _built=now.astimezone(dt.timezone.utc).isoformat(timespec="minutes"))
    for g in up:
        gk = str(g["id"]); OUT["games"][gk] = dict(id=g["id"], date=g["date"], time=g.get("time"), state=g["state"], away=g["away"], home=g["home"], sides={})
        for side, ab in (("away", g["away"]), ("home", g["home"])):
            past = [r for r in H.get(ab, []) if r["gid"] != g["id"] and r["date"] <= g["date"] and r.get("state") in FINAL]
            tonight = next((r for r in H.get(ab, []) if r["gid"] == g["id"]), None)
            use_tonight = tonight and (tonight["state"] in FINAL or tonight["clock"] >= MIN_LIVE_SEC) and len(tonight["F"]) >= 3
            base = tonight if use_tonight else (past[-1] if past else None)
            prev = (past[-1] if use_tonight else (past[-2] if len(past) > 1 else None)) if past else None
            if not base: OUT["games"][gk]["sides"][side] = dict(team=ab, kind="none"); continue
            sp_recs = [tonight] + past[::-1] if use_tonight else past[::-1]
            acc = blend_special(sp_recs[:3])
            PP = build_special(acc, "pp", "ppp", 5, 2, 30)
            PK = build_special(acc, "pk", "ppk", 4, 2, 30)
            pacc = blend_special(sp_recs[1:4]) if len(sp_recs) > 1 else None
            PPp = build_special(pacc, "pp", "ppp", 5, 2, 30) if pacc else []
            PKp = build_special(pacc, "pk", "ppk", 4, 2, 30) if pacc else []
            names = dict(base.get("names") or {})
            for r in sp_recs[:4]: [names.setdefault(k, v) for k, v in (r.get("names") or {}).items()]
            confirmed = bool(tonight) and bool(tonight.get("dressed"))
            dressed = [int(p) for p in (tonight or base)["dressed"]] if confirmed else [int(p) for p in base["dressed"]]
            scratches = [int(p) for p in (tonight or {}).get("scratches") or []] if confirmed else []
            unavailable = {p for p in dressed + [x["id"] for x in players if x["team"] == ab] if inj(p) == "Out"} if not confirmed else set()
            # roster: current team skaters not in the lineup
            roster = [x["id"] for x in players if x["team"] == ab]
            extras = []
            for pid in roster:
                if pid in dressed or pid in scratches: continue
                extras.append(pid)
            tags = {}
            for pid in set(dressed) | set(roster) | set(scratches):
                s = inj(pid)
                if confirmed:
                    if pid in scratches: tags[pid] = s if s else "Scratched"
                    elif pid not in dressed: tags[pid] = s or "Not dressed"
                    elif s == "Day-to-day": tags[pid] = "Day-to-day"
                else:
                    if pid in dressed and s: tags[pid] = s
                    elif pid not in dressed: tags[pid] = s or "Not in last lineup"
            gs = gstart.get(f'{g["id"]}|{ab}') or {}
            gr = G_BY.get((g["id"], ab)) or {}
            goalie = None
            if confirmed and use_tonight and base.get("G"): goalie = dict(id=base["G"], status="Confirmed", name=names.get(str(base["G"]), ""))
            elif gs.get("id") or gr.get("gid_"):
                goalie = dict(id=gs.get("id") or gr.get("gid_"), name=gs.get("name") or gr.get("goalie"),
                              status="Confirmed" if (gs.get("status") or gr.get("status")) == "Confirmed" else "Projected")
            elif base.get("G"): goalie = dict(id=base["G"], status="Projected", name=names.get(str(base["G"]), ""))
            base = json.loads(json.dumps(base))   # copy: tags below must not leak into history
            pre_lines = confirmed and not use_tonight   # game sheet posted, lines not readable yet: last game's lines, tonight's dressed list
            not_dressed = {int(p) for p in base["dressed"]} - set(dressed) if pre_lines else set()
            # mark unavailable / not-dressed players in place (never removed)
            for grp in ("F", "D"):
                for u in base[grp]:
                    u["out"] = [int(p) for p in u["p"] if int(p) in unavailable or int(p) in not_dressed]
            changes = []
            if pre_lines:
                ss = slots(base)
                lab = lambda s_: ("Line " if s_[0] == "F" else "Pair ") + str(s_[1])
                for pid in sorted(not_dressed):
                    if PL.get(pid, {}).get("pos") == "G" or (base.get("pos") or {}).get(str(pid)) == "G": continue
                    changes.append(dict(pid=pid, kind="not_dressed", text="Not dressed tonight" + (f" (was {lab(ss[pid])})" if pid in ss else ""), note=NOTE["not_dressed"]))
                for pid in sorted(set(dressed) - {int(p) for p in base["dressed"]}):
                    if (tonight.get("pos") or {}).get(str(pid)) == "G": continue
                    changes.append(dict(pid=pid, kind="dressed", text="In tonight's lineup (not in the last game)", note=NOTE["dressed"]))
            seen_c = {c["pid"] for c in changes}
            changes += [c for c in diff(dict(base, dressed=[int(p) for p in base["dressed"]], scratches=[]) if pre_lines else dict(base, dressed=dressed, scratches=scratches),
                                        prev, PP, PPp, PK, PKp, names, unavailable) if c["pid"] not in seen_c]
            # anybody listed out now who was in the last lineup and isn't already covered
            covered = {c["pid"] for c in changes}
            for pid in sorted(unavailable):
                if pid in covered or pid not in [int(x) for x in base["dressed"]]: continue
                changes.append(dict(pid=pid, kind="out", text="Listed out since the last game", note=NOTE["out"]))
            lastG = (prev if use_tonight else base).get("G") if (prev if use_tonight else base) else None
            if goalie and goalie.get("id") and lastG and int(goalie["id"]) != int(lastG):
                changes.insert(0, dict(pid=int(goalie["id"]), kind="goalie", text=f'{goalie["status"]} starter; {names.get(str(lastG)) or (PL.get(int(lastG)) or {}).get("name", "another goalie")} started the last game', note=NOTE["goalie"]))
            for pid in dressed:
                if tags.get(pid) == "Day-to-day" and pid not in covered:
                    changes.append(dict(pid=pid, kind="dtd", text="Day-to-day", note=NOTE["dtd"]))
            kind = ("tonight" if use_tonight else "confirmed") if confirmed else "projected"
            OUT["games"][gk]["sides"][side] = dict(
                team=ab, kind=kind, basis=dict(gid=base["gid"], date=base["date"], opp=base["opp"]),
                prev=dict(gid=prev["gid"], date=prev["date"], opp=prev["opp"]) if prev else None,
                F=[dict(p=[int(x) for x in u["p"]], sec=u["sec"], out=u.get("out", [])) for u in base["F"]],
                D=[dict(p=[int(x) for x in u["p"]], sec=u["sec"], out=u.get("out", [])) for u in base["D"]],
                PP=[dict(p=u["p"], sec=u["sec"]) for u in PP], PK=[dict(p=u["p"], sec=u["sec"]) for u in PK],
                G=goalie, dressed=dressed, scratches=scratches, extras=extras, tags={str(k): v for k, v in tags.items() if v},
                changes=changes, ev={str(p): int(v) for p, v in (base.get("ev") or {}).items()},
                toi={str(p): int(v) for p, v in (base.get("toi") or {}).items()},
                ppsec={str(p): int(v) for p, v in (base.get("pp") or {}).items()}, clock=base.get("clock"))
            # player detail for every id shown
            ids = set(dressed) | set(scratches) | set(extras) | {int(p) for u in PP + PK for p in u["p"]}
            if goalie and goalie.get("id"): ids.add(int(goalie["id"]))
            for pid in ids:
                k = str(pid)
                if k in OUT["players"]: continue
                p = PL.get(pid) or {}
                log = []
                pf = os.path.join(DD, "players", f"{pid}.json")
                if os.path.exists(pf):
                    try: log = (json.load(open(pf)).get("log") or [])[:5]
                    except Exception: log = []
                hrow = hot.get(pid) or {}
                pos = p.get("pos") or (base.get("pos") or {}).get(k) or ""
                OUT["players"][k] = dict(
                    n=p.get("name") or names.get(k, k), t=p.get("team") or ab, pos=pos, num=p.get("num") or (base.get("nums") or {}).get(k),
                    l5=[[r[1], r[3], r[4], r[5], r[6], r[7], r[9]] for r in log if len(r) > 9] if pos != "G" else [],
                    cur={kk: (p.get("cur") or {}).get(kk) for kk in ("gp", "g", "a", "p", "s", "ppp", "toi", "sv", "gaa", "w") if (p.get("cur") or {}).get(kk) is not None},
                    streak=dict(pt=hrow.get("ptStreak"), g=hrow.get("gStreak"), toiD=hrow.get("toiDelta"), pp=hrow.get("ppToi"), notes=(hrow.get("oppNotes") or [])[:2]) if hrow else None,
                    inj=(p.get("inj") or {}).get("status") if p.get("inj") else None)
        OUT["games"][gk]["confirmed"] = all(OUT["games"][gk]["sides"].get(s, {}).get("kind") in ("confirmed", "tonight") for s in ("away", "home"))
    # 3) daily snapshot of every team's current lines (game-to-game record), keep KEEP_DAYS
    snap = {}
    for ab, lst in H.items():
        if not lst: continue
        r = lst[-1]
        snap[ab] = dict(gid=r["gid"], date=r["date"], F=[u["p"] for u in r["F"]], D=[u["p"] for u in r["D"]], G=r.get("G"))
    daily[today] = snap
    for d in sorted(daily)[:-KEEP_DAYS]: daily.pop(d, None)
    hist["updated"] = OUT["updated"]
    tmp = os.path.join(DD, ".hub_lines.tmp")
    json.dump(hist, open(tmp, "w"), separators=(",", ":")); os.replace(tmp, os.path.join(DD, "lines_history.json"))
    json.dump(OUT, open(tmp, "w"), separators=(",", ":")); os.replace(tmp, os.path.join(DD, "hub_lines.json"))
    print(f"hub_lines: {len(OUT['games'])} games, {len(OUT['players'])} players, fetched {len(parsed)} games, history teams {len(H)}")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # display only: keep the previous files
        print(f"::warning::hub lines build failed, kept previous files: {type(e).__name__}: {e}")
        sys.exit(0)
