#!/usr/bin/env python3
"""Anytime Goal Board reasoning (reasoning_v2). Display only, deterministic, template-built.

Every number comes from fields the board already carries (or from the slate row it is built from).
Nothing is estimated, no free text is generated, and no outcome of the game itself is ever used.
Output (additive; existing fields are untouched):
  reasoning_v2 = {"v": 1, "summary": str, "bullets": [{"k": label, "t": text}, ...], "risk": str}
"""

def _pct(x):
    return None if x is None else int(round(x * 100))


def _sv(x):
    return None if x is None else ("%.3f" % x).lstrip("0")


def _num(x, d=1):
    return None if x is None else (("%." + str(d) + "f") % x).rstrip("0").rstrip(".") if d else str(int(round(x)))


def _am(p):
    return None if p is None else ("%+d" % p)


def _ev_line(code):
    if not code:
        return None
    s = str(code).upper()
    if s.startswith("L") and s[1:].isdigit():
        return "line %s" % s[1:]
    return None


def _drivers(r, src):
    """(strength, phrase) pairs, strongest first; used for the one-line summary."""
    d = []
    pp, pkr = r.get("pp_unit"), r.get("pk_rank")
    if pp in ("PP1", "PP2") and pkr is not None and pkr >= 24:
        d.append((3 if pp == "PP1" else 2, "%s time against a weak penalty kill" % pp))
    elif pp == "PP1":
        d.append((2, "top power-play unit"))
    g = r.get("goalie") or {}
    if g.get("weak"):
        d.append((3, "a weak opposing goalie"))
    if r.get("opp_xga_rk") is not None and r["opp_xga_rk"] >= 25:
        d.append((2, "a defense that gives up chances (#%d of 32)" % r["opp_xga_rk"]))
    n5 = len(r.get("l5") or [])
    if n5 >= 4 and (r.get("l5_hits") or 0) >= 3:
        d.append((2, "scoring in %d of his last %d" % (r["l5_hits"], n5)))
    if r.get("xs") is not None and r["xs"] >= 2.5:
        d.append((1, "high shot volume (%s expected)" % _num(r["xs"], 2)))
    if r.get("ev_line") == "L1":
        d.append((1, "first-line minutes"))
    d.sort(key=lambda x: -x[0])
    return [p for _, p in d]


def build(r, src=None):
    """r: the finished board row. src: the slate row it was built from (may be None). Returns reasoning_v2 or None."""
    src = src or {}
    p = r.get("pG")
    if p is None:
        return None
    name = r.get("name") or "He"
    last = name.split()[-1] if name else "He"
    pc = _pct(p)
    B = []
    # chance vs price
    price, imp = r.get("price"), r.get("implied")
    nv = ((src.get("bG") or {}).get("nv"))
    if price is not None and imp is not None:
        gap = round((imp - p) * 100, 1)
        rel = "about the same as" if abs(gap) < 0.5 else ("%s pts below" % _num(abs(gap))) if gap < 0 else ("%s pts above" % _num(abs(gap)))
        t = "Our chance is %d%% (grade %s). %s at %s breaks even at %d%%, which is %s our number" % (pc, r.get("grade"), _am(price), r.get("book") or "the best book", _pct(imp), rel)
        if nv is not None:
            t += "; with the vig removed the market sits at %d%%" % _pct(nv)
        B.append({"k": "Chance vs price", "t": t + "."})
    else:
        B.append({"k": "Chance", "t": "Our chance is %d%% (grade %s). No price is posted yet." % (pc, r.get("grade"))})
    # scoring form
    gp, gw, gl = r.get("szn_gp"), r.get("szn_games_w_goal"), r.get("szn_goals")
    n5, n10 = len(r.get("l5") or []), len(r.get("l10") or [])
    if n5 or gp:
        parts = []
        if n5:
            parts.append("scored in %d of his last %d" % (r.get("l5_hits") or 0, n5))
        if n10 > n5:
            parts.append("%d of his last %d" % (r.get("l10_hits") or 0, n10))
        t = ", ".join(parts)
        if gp:
            t += ("; " if t else "") + "%d of %d games this season (%d%%) with %s goals" % (gw, gp, _pct(r.get("szn_rate")), gl)
        B.append({"k": "Scoring form", "t": t[0].upper() + t[1:] + "."})
    # shot volume and ice time
    vol = []
    if r.get("xs") is not None:
        vol.append("%s expected shots tonight" % _num(r["xs"], 2))
    if r.get("sog10") is not None:
        vol.append("%s shots per game over his last 10" % _num(r["sog10"]))
    if r.get("toi5") is not None:
        vol.append("%s minutes a night over his last 5" % _num(r["toi5"]))
    if vol:
        B.append({"k": "Volume", "t": ", ".join(vol)[0].upper() + ", ".join(vol)[1:] + "."})
    # role
    role = []
    pp = r.get("pp_unit")
    if pp and pp != "-":
        role.append("%s%s" % (pp, " with %s min of power-play time per game" % _num(r["pp_toi"]) if r.get("pp_toi") else ""))
    elif pp == "-":
        role.append("no power-play unit")
    el = _ev_line(r.get("ev_line"))
    if el:
        role.append("even-strength %s" % el)
    if role:
        B.append({"k": "Role", "t": ("; ".join(role))[0].upper() + ("; ".join(role))[1:] + "."})
    # opponent
    opp = r.get("opp")
    o = []
    if r.get("opp_xga") is not None:
        o.append("%s %s expected goals against per game (#%d of 32, 32 = gives up the most)" % (opp, _num(r["opp_xga"], 2), r["opp_xga_rk"]))
    if r.get("opp_ga") is not None:
        o.append("%s goals against per game (#%d)" % (_num(r["opp_ga"], 2), r["opp_ga_rk"]))
    t = ", ".join(o)
    if pp in ("PP1", "PP2") and r.get("pk_rank") is not None and src.get("pk_pct") is not None:
        t += ("; " if t else "") + "their penalty kill is %s%% (#%d of 32, 32 = worst)" % (_num(src["pk_pct"] * 100), r["pk_rank"])
    if t:
        B.append({"k": "Opponent", "t": t[0].upper() + t[1:] + "."})
    # goalie
    g = r.get("goalie")
    if g:
        bits = []
        if g.get("sv") is not None:
            bits.append("%s save rate this season" % _sv(g["sv"]))
        if g.get("l10_sv") is not None:
            bits.append("%s over his last 10" % _sv(g["l10_sv"]))
        if g.get("gsax") is not None:
            bits.append("%s goals saved above expected" % ("%+g" % g["gsax"]))
        t = "%s (%s)" % (g.get("name"), "confirmed starter" if g.get("status") == "Confirmed" else "projected starter")
        if bits:
            t += ": " + ", ".join(bits)
        if g.get("weak"):
            t += ". Flagged as a weak goalie"
        B.append({"k": "Goalie", "t": t + "."})
    else:
        B.append({"k": "Goalie", "t": "The opposing starter is not set yet."})
    # extra engine context (already-computed strings), skipping what the bullets above cover
    extra = []
    for w in (src.get("why") or []):
        wl = str(w).lower()
        if wl.startswith(("weak crease", "pp-heavy")) or "goalie" in wl:
            continue
        if len(extra) < 2:
            extra.append(str(w).rstrip("."))
    if extra:
        B.append({"k": "Also", "t": "; ".join(extra) + "."})
    # risk (first that applies)
    tag = r.get("status_tag")
    risk = None
    if tag:
        risk = "He is listed %s. Check that he is in the lineup before puck drop." % tag if tag != "Not in lineup" else "He is not in tonight's lineup list right now; the chance only holds if he plays."
    elif g and g.get("status") != "Confirmed" and ((g.get("weak")) or (r.get("opp_xga_rk") or 0) >= 25):
        risk = "The goalie edge rests on %s starting; he is only projected." % g.get("name")
    elif n5 >= 4 and not (r.get("l5_hits") or 0):
        risk = "He has not scored in his last %d games." % n5
    elif price is not None and imp is not None and p < imp - 0.01:
        risk = "The price asks for more than our chance: %d%% needed to break even against our %d%%." % (_pct(imp), pc)
    elif r.get("pos") == "D":
        risk = "Defensemen score on a small share of nights; at %d%% he misses in about %d of 100 games." % (pc, 100 - pc)
    else:
        risk = "One game is a small sample: at %d%% he fails to score in about %d of 100 games." % (pc, 100 - pc)
    # summary
    dr = _drivers(r, src)[:2]
    if dr:
        s = "%s has a %d%% chance to score (grade %s), helped by %s." % (name, pc, r.get("grade"), " and ".join(dr))
    else:
        s = "%s has a %d%% chance to score (grade %s), mostly from his season scoring rate." % (name, pc, r.get("grade"))
    return {"v": 1, "summary": s, "bullets": B, "risk": risk}
