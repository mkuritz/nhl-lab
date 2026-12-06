/* NHL Hub · Lines sheet (display only).
   A "Lines" pill on each Daily Slate game opens an animated sheet: both teams on a rink (4 forward lines, 3 D pairs,
   PP / PK units, starting goalie), rich player cards, what changed since the last game, scratches and injuries.
   Uses data/hub_lines.json (loaded on first open) plus data the hub already has loaded (slate chances, prices,
   hit rates, teams). Missing numbers are hidden, never filled in. Nothing here moves any projection or board. */
(function () {
  "use strict";
  const LN = { R: null, TM: null, load: null, S: null, root: null, lastFocus: null };
  const g$ = (id) => document.getElementById(id);
  const E = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const pct = (x) => Math.round(x * 100) + "%";
  const am = (o) => (o > 0 ? "+" + o : String(o));
  const hasN = (v) => v != null && v !== "" && isFinite(Number(v));
  const mmss = (s) => (s == null ? "" : Math.floor(s / 60) + ":" + String(Math.round(s % 60)).padStart(2, "0"));
  const initials = (n) => String(n || "?").trim().split(/[\s.]+/).filter(Boolean).map((w, i, a) => (i === 0 || i === a.length - 1 ? w[0] : "")).join("").toUpperCase().slice(0, 2) || "?";
  const surname = (n) => { const p = String(n || "").trim().split(/\s+/); return p.length > 1 ? p.slice(1).join(" ") : p[0] || ""; };
  const bookLbl = (b) => (/^(Book|Exchange) [A-Z]{1,2}$/.test(String(b || "")) ? b : "");   // only anonymized book labels ever show
  const fmtDay = (d) => { try { return new Date(d + "T12:00").toLocaleDateString("en-US", { month: "short", day: "numeric" }); } catch (e) { return d; } };
  const METRIC = { pG: "goal", pP: "point", p3S: "3+ SOG" };
  const CH = { promoted: "▲", demoted: "▼", new_mates: "↔", pp1_up: "▲", pp1_down: "▼", pp_on: "+", pp_off: "−", pk_on: "+", returned: "↩", dressed: "↩", scratched: "✕", out: "✕", not_dressed: "✕", dtd: "!", goalie: "G" };

  /* ---------- data ---------- */
  function loadData() {
    if (LN.load) return LN.load;
    const v = (typeof D !== "undefined" && D.meta && D.meta.updated) || Date.now();
    LN.load = Promise.all([
      fetch("data/hub_lines.json?v=" + encodeURIComponent(v)).then((r) => (r.ok ? r.json() : null)).catch(() => null),
      fetch("data/team_model.json?v=" + encodeURIComponent(v)).then((r) => (r.ok ? r.json() : null)).catch(() => null),
    ]).then(([r, tm]) => { LN.R = r; LN.TM = tm; });
    return LN.load;
  }
  const slateRow = (pid, gid) => ((typeof D !== "undefined" && D.slate && D.slate.rows) || []).find((r) => String(r.pid) === String(pid) && (!gid || String(r.gid) === String(gid)));
  const chanceOf = (r, k) => { if (!r) return null; const v = typeof mine === "function" ? mine(r, k) : r[k]; return hasN(v) ? +v : null; };

  /* ---------- model ---------- */
  function buildSide(S, w) {
    const sd = (S.g.sides || {})[w] || { team: S.g[w], kind: "none" };
    const P = (LN.R && LN.R.players) || {};
    const changes = {};
    (sd.changes || []).forEach((c) => { (changes[c.pid] = changes[c.pid] || []).push(c); });
    const slot = {};
    (sd.F || []).forEach((u, i) => u.p.forEach((p, j) => { slot[p] = slot[p] || {}; slot[p].ev = "L" + (i + 1); slot[p].evPos = u.p.length === 3 ? ["LW", "C", "RW"][j] : "F"; }));
    (sd.D || []).forEach((u, i) => u.p.forEach((p, j) => { slot[p] = slot[p] || {}; slot[p].ev = "D" + (i + 1); slot[p].evPos = j ? "RD" : "LD"; }));
    (sd.PP || []).forEach((u, i) => u.p.forEach((p) => { slot[p] = slot[p] || {}; slot[p].pp = "PP" + (i + 1); }));
    (sd.PK || []).forEach((u, i) => u.p.forEach((p) => { slot[p] = slot[p] || {}; slot[p].pk = "PK" + (i + 1); }));
    const gid = sd.G && sd.G.id;
    const outSet = new Set([].concat(...(sd.F || []).map((u) => u.out || []), ...(sd.D || []).map((u) => u.out || [])));
    const ids = new Set([].concat(sd.dressed || [], sd.scratches || [], sd.extras || [], gid ? [gid] : []));
    const players = {};
    ids.forEach((pid) => {
      const k = String(pid), h = P[k] || {}, r = slateRow(pid, S.g.id);
      const tag = (sd.tags || {})[k] || "";
      const dressed = (sd.dressed || []).includes(pid);
      const isG = (h.pos || "") === "G";
      if (isG && String(pid) !== String(gid) && !dressed) return;   // only the listed starter / dressed goalies
      let status;
      if (sd.kind === "projected") status = outSet.has(pid) ? (tag || "Out") : slot[pid] && slot[pid].ev ? "Projected" : String(pid) === String(gid) ? (sd.G.status === "Confirmed" ? "Confirmed" : "Projected") : (tag || "Extra");
      else status = outSet.has(pid) ? (tag || "Not dressed") : dressed ? (String(pid) === String(gid) ? "Starting" : isG ? "Backup" : "Dressed") : (tag || "Not dressed");
      const p = {
        pid: k, name: h.n || k, pos: h.pos || "", num: h.num, team: w, abbr: sd.team, isG, row: r || null, h,
        slot: slot[pid] || {}, status, tag, changes: changes[pid] || [], out: outSet.has(pid),
        pG: chanceOf(r, "pG"), pP: chanceOf(r, "pP"), p3S: chanceOf(r, "p3S"), xs: r && hasN(r.xs) ? +r.xs : null,
        evSec: (sd.ev || {})[k], toiSec: (sd.toi || {})[k], ppSec: (sd.ppsec || {})[k],
      };
      p.inLineup = !!(p.slot.ev || (isG && String(pid) === String(gid))) && !p.out;
      players[k] = p;
    });
    if (gid && players[String(gid)]) players[String(gid)].goalieStatus = sd.G.status;
    return { w, sd, players, kind: sd.kind };
  }
  function derive(S, p) {
    const r = p.row, k = p.pid;
    p.props = [];
    if (r && typeof bookOf === "function") {
      [["pG", "Anytime goal"], ["pP", "1+ point"], ["p3S", "3+ SOG"]].forEach(([key, lbl]) => {
        let m = null; try { m = bookOf(r, key); } catch (e) { m = null; }
        const H = ((typeof D !== "undefined" && D.hitRates) || {})[k] || {}, l10 = (H[key] || {}).l10;
        const rate = l10 && l10[1] ? `${l10[0]}/${l10[1]} L10` : "";
        if ((m && hasN(m.best)) || rate) p.props.push({ lbl, odds: m && hasN(m.best) ? +m.best : null, book: bookLbl(m && m.book), rate });
      });
    } else {
      const H = ((typeof D !== "undefined" && D.hitRates) || {})[k] || {};
      [["pG", "Anytime goal"], ["pP", "1+ point"], ["p3S", "3+ SOG"]].forEach(([key, lbl]) => { const l10 = (H[key] || {}).l10; if (l10 && l10[1]) p.props.push({ lbl, odds: null, book: "", rate: `${l10[0]}/${l10[1]} L10` }); });
    }
    const c = p.h.cur || {};
    p.form = (p.h.l5 || []).map((x) => ({ d: x[0], opp: x[1], ha: x[2], g: x[3], a: x[4], s: x[5], toi: x[6] }));
    p.toiL5 = p.form.length ? p.form.reduce((t, x) => t + (x.toi || 0), 0) / p.form.length : null;
    const st = p.h.streak || {};
    p.hot = [];
    if (st.pt >= 3) p.hot.push(`${st.pt}-game point streak`);
    if (st.g >= 2) p.hot.push(`goals in ${st.g} straight`);
    if (hasN(st.toiD) && Math.abs(st.toiD) >= 1.5) p.hot.push(`ice time ${st.toiD > 0 ? "up" : "down"} ${Math.abs(st.toiD).toFixed(1)} min lately`);
    const sl = p.slot, bits = [];
    if (sl.ev) bits.push(sl.ev[0] === "L" ? `Line ${sl.ev.slice(1)} ${sl.evPos === "C" ? "center" : sl.evPos === "LW" ? "left wing" : sl.evPos === "RW" ? "right wing" : "forward"}` : `Pair ${sl.ev.slice(1)} ${sl.evPos === "LD" ? "left D" : "right D"}`);
    if (sl.pp) bits.push(sl.pp); if (sl.pk) bits.push(sl.pk);
    if (p.isG) bits.push(p.goalieStatus ? `${p.goalieStatus} starter` : "Goalie");
    const tl = [];
    if (p.toiSec) tl.push(`${mmss(p.toiSec)} TOI last game`);
    if (p.evSec) tl.push(`5v5 ${mmss(p.evSec)}`);
    if (p.ppSec) tl.push(`PP ${mmss(p.ppSec)}`);
    p.role = [bits.join(" · "), tl.join(", ")].filter(Boolean).join(" · ");
    if (!p.role && p.status) p.role = p.status;
    const ch = p.changes[0];
    let why = "";
    if (ch) why = `${ch.text}. ${ch.note}`;
    else if (r && (r.why || []).length) why = typeof sanitizeWhy === "function" ? sanitizeWhy(r.why[0]) : String(r.why[0]);
    else if (p.isG && hasN(c.sv)) why = `Season save rate ${(+c.sv).toFixed(3)}`;
    p.why = why;
    p.stats = p.isG
      ? [["SV%", hasN(c.sv) ? (+c.sv).toFixed(3).replace(/^0/, "") : null], ["GAA", hasN(c.gaa) ? (+c.gaa).toFixed(2) : null], ["Wins", c.w], ["GP", c.gp]]
      : [["G", c.gp ? c.g : null], ["A", c.gp ? c.a : null], ["Pts", c.gp ? c.p : null], ["SOG/g", c.gp && hasN(c.s) ? (c.s / c.gp).toFixed(1) : null], ["TOI", hasN(c.toi) ? (+c.toi).toFixed(1) : null], ["PPP", c.gp ? c.ppp : null]];
    p.stats = p.stats.filter((x) => x[1] != null && x[1] !== "");
  }

  /* ---------- html ---------- */
  const sideCls = (w) => (w === "away" ? "ln-away" : "ln-home");
  const stCls = (s) => (/^(Projected|Extra)$/.test(s) ? "st-proj" : /^(Confirmed|Starting|Dressed)$/.test(s) ? "st-start" : /Day-to-day/.test(s) ? "st-dtd" : /^(Backup)$/.test(s) ? "st-sq" : "st-out");
  const metricVal = (p, S) => (p.isG ? null : p[S.metric]);
  function chanceHTML(p, S, big) {
    const v = metricVal(p, S); if (v == null) return "";
    return `<div class="ln-ch${p.out ? " mu" : ""}${big ? " big" : ""}"><b>${pct(v)}</b><small>${p.out ? "pregame" : METRIC[S.metric]}</small></div>`;
  }
  function formHTML(p) {
    if (!p.form.length) return "";
    return `<div class="ln-form" aria-label="Last ${p.form.length} games, points"><span class="ln-lbl">Last ${p.form.length}</span>${p.form.map((x) => { const pts = (x.g || 0) + (x.a || 0); return `<span class="ln-fm${x.g > 0 ? " g" : pts > 0 ? " a" : ""}" title="${E(fmtDay(x.d))} ${x.ha === "H" ? "vs" : "@"} ${E(x.opp)}: ${x.g}G ${x.a}A, ${x.s} SOG, ${mmss(x.toi)} TOI">${pts}</span>`; }).join("")}<span class="ln-fm-k">pts</span></div>`;
  }
  function cardHTML(p, S, opt) {
    opt = opt || {};
    const props = p.props.map((x) => `<span class="ln-prop"><i>${E(x.lbl)}</i>${x.odds != null ? ` <b>${am(x.odds)}</b>` : ""}${x.book ? ` <em>${E(x.book)}</em>` : ""}${x.rate ? ` <u>${E(x.rate)}</u>` : ""}</span>`).join("");
    const top = p.rank ? `<span class="ln-top" title="Top ${p.rank} goal chance in this game">★ #${p.rank} goal chance</span>` : "";
    const chips = [p.slot.ev, p.slot.pp, p.slot.pk].filter(Boolean).map((x) => `<span class="ln-pos">${x}</span>`).join("");
    const ch3 = p.isG ? "" : [["pG", "Goal"], ["pP", "Point"], ["p3S", "3+ SOG"]].filter(([k]) => p[k] != null).map(([k, l]) => `<div><b>${pct(p[k])}</b><small>${l}</small></div>`).join("");
    const chg = p.changes.map((c) => `<div class="ln-chg k-${E(c.kind)}"><span class="ln-chg-i">${CH[c.kind] || "•"}</span><div><b>${E(c.text)}</b><small>${E(c.note)}</small></div></div>`).join("");
    return `<article class="ln-card ${stCls(p.status)} ${sideCls(p.team)}${p.rank ? " is-top" : ""}${opt.sel ? " sel" : ""}" data-ln-card="${E(p.pid)}" role="button" tabindex="0" aria-label="${E(p.name)}, open profile">
      <div class="ln-c-hd"><div class="ln-av">${E(initials(p.name))}${p.num ? `<span class="ln-num">${E(p.num)}</span>` : ""}</div>
      <div class="ln-c-id"><div class="ln-c-name">${E(p.name)}</div><div class="ln-c-sub">${p.pos ? `<span class="ln-pos">${E(p.pos)}</span>` : ""}${chips}<span class="ln-st ${stCls(p.status)}">${E(p.status)}</span>${top}</div></div>${chanceHTML(p, S)}</div>
      ${ch3 ? `<div class="ln-stats ln-ch3">${ch3}</div>` : ""}
      ${props ? `<div class="ln-props">${props}</div>` : ""}
      ${p.stats.length ? `<div class="ln-stats">${p.stats.map((x) => `<div><b>${E(x[1])}</b><small>${x[0]}</small></div>`).join("")}</div>` : ""}
      ${formHTML(p)}
      ${p.role ? `<div class="ln-role"><span class="ln-lbl">Role</span> ${E(p.role)}</div>` : ""}
      ${p.hot.length ? `<div class="ln-role ln-hot"><span class="ln-lbl">Form</span> ${E(p.hot.join(" · "))}</div>` : ""}
      ${chg && opt.full ? `<div class="ln-chgs">${chg}</div>` : ""}
      ${p.why && !(chg && opt.full) ? `<div class="ln-why"><span class="ln-lbl">Why</span> ${E(p.why)}</div>` : ""}
      ${opt.profile ? `<button type="button" class="ln-pill ln-prof" data-ln-open="${E(p.pid)}">Open full profile ›</button>` : ""}
    </article>`;
  }
  function nodeHTML(p, S, i) {
    const dim = (S.pos !== "all" && (S.pos === "F" ? (p.pos === "D" || p.isG) : S.pos === "D" ? p.pos !== "D" : !p.isG));
    const v = metricVal(p, S), c0 = p.changes.find((c) => c.kind !== "pk_on");
    return `<button type="button" class="ln-nd ${sideCls(p.team)}${p.rank ? " is-top" : ""}${S.sel === p.pid ? " sel" : ""}${dim ? " dim" : ""}${p.out ? " out" : ""}" data-ln-node="${E(p.pid)}" style="--i:${i}" aria-label="${E(p.name)}${v != null ? ", " + pct(v) + " " + METRIC[S.metric] : ""}${p.out ? ", " + E(p.status) : ""}">
      <span class="ln-nd-c">${p.num ? E(p.num) : E(initials(p.name))}${p.rank ? `<span class="ln-nd-star">★</span>` : ""}${c0 ? `<span class="ln-nd-chg k-${E(c0.kind)}" title="${E(c0.text)}">${CH[c0.kind] || "•"}</span>` : ""}</span>
      <span class="ln-nd-n">${E(surname(p.name))}</span>${p.out ? `<span class="ln-nd-out">${E(/Day/.test(p.status) ? "DTD" : /Scratch|Not dressed/.test(p.status) ? "Scratch" : "Out")}</span>` : v != null ? `<span class="ln-nd-p">${pct(v)}</span>` : p.isG && p.goalieStatus ? `<span class="ln-nd-g ${p.goalieStatus === "Confirmed" ? "ok" : ""}">${E(p.goalieStatus)}</span>` : ""}</button>`;
  }
  function rinkHTML(S, w) {
    const sd = S.sides[w], s = sd.sd, P = sd.players;
    if (sd.kind === "none" || !s.F) return `<div class="ln-rink ${sideCls(w)} empty"><div class="ln-nolu">No recent game to read lines from yet.</div></div>`;
    let i = 0;
    const row = (lab, ids, sec, unitTxt) => `<div class="ln-row"><div class="ln-rl"><b>${lab}</b>${sec ? `<small>${mmss(sec)} ${unitTxt}</small>` : ""}</div><div class="ln-rp">${ids.map((p) => (P[String(p)] ? nodeHTML(P[String(p)], S, i++) : "")).join("")}</div></div>`;
    let rows = "";
    if (S.unit === "ev") {
      rows = (s.F || []).map((u, k) => row("L" + (k + 1), u.p, u.sec, "together")).join("") + `<div class="ln-blue"></div>` + (s.D || []).map((u, k) => row("D" + (k + 1), u.p, u.sec, "together")).join("");
    } else if (S.unit === "pp") {
      rows = (s.PP || []).map((u, k) => row("PP" + (k + 1), u.p, u.sec, "PP time")).join("") || `<div class="ln-nolu">No power-play time in recent games.</div>`;
    } else {
      rows = (s.PK || []).map((u, k) => row("PK" + (k + 1), u.p, u.sec, "PK time")).join("") || `<div class="ln-nolu">No penalty-kill time in recent games.</div>`;
    }
    const gp = s.G && P[String(s.G.id)];
    const gRow = gp ? `<div class="ln-crease"><div class="ln-rl"><b>G</b></div><div class="ln-rp">${nodeHTML(gp, S, i++)}</div></div>` : "";
    return `<div class="ln-rink ${sideCls(w)}"><div class="ln-rink-hd">${typeof logo === "function" ? logo(s.team) : ""}<b>${E(teamName(s.team))}</b>${kindTag(sd)}</div><div class="ln-ice"><span class="ln-circ a"></span><span class="ln-circ b"></span>${rows}${gRow}</div></div>`;
  }
  const teamName = (ab) => ((typeof D !== "undefined" && D.teams && D.teams[ab]) || {}).name || ab;
  function kindTag(sd) {
    const k = sd.kind;
    const t = k === "tonight" ? "Tonight's lines" : k === "confirmed" ? "Confirmed lineup" : k === "projected" ? "Projected" : "No data";
    return `<span class="ln-st ${k === "projected" ? "st-proj" : k === "none" ? "st-sq" : "st-start"}">${t}</span>`;
  }
  function ctxHTML(S) {
    const tmg = ((LN.TM && LN.TM.games) || []).find((x) => String(x.id) === String(S.g.id));
    const T = (typeof D !== "undefined" && D.teams) || {};
    const ranks = (key, asc) => { const arr = Object.values(T).filter((t) => t.cur && hasN(t.cur[key])).sort((a, b) => (asc ? a.cur[key] - b.cur[key] : b.cur[key] - a.cur[key])); return (ab) => { const i = arr.findIndex((t) => t.abbrev === ab); return i < 0 ? null : { rk: i + 1, n: arr.length }; }; };
    const gaRk = ranks("gapg", true);
    const mk = (w) => {
      const sd = S.sides[w], ab = sd.sd.team, opp = w === "away" ? S.g.home : S.g.away, oc = (T[opp] || {}).cur || {}, mc = (T[ab] || {}).cur || {};
      const lam = Object.values(sd.players).filter((p) => p.inLineup && !p.isG && p.pG != null).reduce((t, p) => t + -Math.log(1 - Math.min(0.95, p.pG)), 0);
      const ln = [];
      if (lam > 0.3) ln.push(`<div><b>${lam.toFixed(1)}</b><small>expected goals</small></div>`);
      if (tmg && hasN(tmg.p_home_final)) ln.push(`<div><b>${Math.round((w === "home" ? tmg.p_home_final : 1 - tmg.p_home_final) * 100)}%</b><small>win chance</small></div>`);
      const rk = gaRk(opp);
      if (hasN(oc.gapg)) ln.push(`<div class="${rk && rk.rk > rk.n - 8 ? "warn" : ""}"><b>${(+oc.gapg).toFixed(2)}</b><small>${E(opp)} allow/g${rk ? ` · #${rk.rk} of ${rk.n}` : ""}</small></div>`);
      if (hasN(mc.pp) && hasN(oc.pk)) ln.push(`<div><b>${Math.round(mc.pp * 100)}%</b><small>PP vs ${E(opp)} PK ${Math.round(oc.pk * 100)}%</small></div>`);
      const n = (sd.sd.changes || []).filter((c) => c.kind !== "pk_on").length;
      return `<div class="ln-ctx ${sideCls(w)}"><div class="ln-ctx-h">${typeof logo === "function" ? logo(ab) : ""}<b>${E(teamName(ab))}</b>${kindTag(sd)}${n ? `<button type="button" class="ln-pill ln-chgbtn" data-ln-view="changes">${n} change${n > 1 ? "s" : ""}</button>` : ""}</div>${ln.length ? `<div class="ln-ctx-s">${ln.join("")}</div>` : ""}</div>`;
    };
    const all = allPlayers(S).filter((p) => !p.isG && p.pG != null && !p.out).sort((a, b) => b.pG - a.pG).slice(0, 3);
    const tops = all.map((p) => `<button type="button" class="ln-pill ln-toppl" data-ln-pick="${E(p.pid)}">★ ${E(p.name)} <b>${pct(p.pG)}</b></button>`).join("");
    return `<div class="ln-ctx-row">${mk("away")}${mk("home")}</div>${tops ? `<div class="ln-tops"><span class="ln-lbl">Top goal chances</span>${tops}</div>` : ""}`;
  }
  function controlsHTML(S) {
    const seg = (lbl, key, opts) => `<div class="ln-seg" role="group" aria-label="${lbl}">${lbl ? `<span class="ln-lbl">${lbl}</span>` : ""}${opts.map(([v, l]) => `<button type="button" class="ln-pill${S[key] === v ? " on" : ""}" data-ln-${key}="${v}" aria-pressed="${S[key] === v}">${l}</button>`).join("")}</div>`;
    return `<div class="ln-ctl">${seg("", "view", [["rink", "Rink"], ["list", "Player cards"], ["changes", "Changes"]])}
      ${S.view !== "changes" ? seg("Units", "unit", [["ev", "5v5"], ["pp", "Power play"], ["pk", "Penalty kill"]]) : ""}
      ${seg("Show", "metric", [["pG", "Goal"], ["pP", "Point"], ["p3S", "3+ SOG"]])}
      ${S.view === "list" ? seg("Sort", "sort", [["chance", "Chance"], ["line", "Line"], ["shots", "Shots"], ["toi", "TOI"]]) : ""}
      ${S.view !== "changes" ? seg("Position", "pos", [["all", "All"], ["F", "F"], ["D", "D"], ["G", "G"]]) : ""}</div>`;
  }
  function allPlayers(S) { return Object.values(S.sides.away.players).concat(Object.values(S.sides.home.players)); }
  function findP(S, pid) { return S.sides.away.players[pid] || S.sides.home.players[pid] || null; }
  const unitKey = (p, S) => (S.unit === "pp" ? p.slot.pp : S.unit === "pk" ? p.slot.pk : p.slot.ev) || "";
  const lineOrd = (p) => { const e = p.slot.ev || ""; return p.isG ? 0 : e[0] === "L" ? +e.slice(1) : e[0] === "D" ? 4 + +e.slice(1) : 20; };
  const passes = (p, S) => S.pos === "all" || (S.pos === "F" ? !p.isG && p.pos !== "D" : S.pos === "D" ? p.pos === "D" : p.isG);
  function sorted(list, S) {
    const a = list.filter((p) => passes(p, S)).slice();
    a.sort((x, y) => {
      if (S.sort === "line") return lineOrd(x) - lineOrd(y) || (y[S.metric] || 0) - (x[S.metric] || 0);
      if (S.sort === "shots") return (x.xs == null) - (y.xs == null) || (y.xs || 0) - (x.xs || 0);
      if (S.sort === "toi") return (y.toiSec || 0) - (x.toiSec || 0);
      return (x.out - y.out) || ((x[S.metric] == null) - (y[S.metric] == null)) || (y[S.metric] || 0) - (x[S.metric] || 0) || lineOrd(x) - lineOrd(y);
    });
    return a;
  }
  function outListHTML(S) {
    return ["away", "home"].map((w) => {
      const sd = S.sides[w], ps = Object.values(sd.players).filter((p) => !p.inLineup && !(p.isG && p.status === "Backup"));
      if (!ps.length) return "";
      const grp = (test, ttl) => { const a = sorted(ps.filter(test), { ...S, pos: "all", sort: "chance" }); return a.length ? `<div class="ln-strip-h">${ttl} <span>${a.length}</span></div><div class="ln-strip">${a.map((p) => `<button type="button" class="ln-chipp ${stCls(p.status)}${S.sel === p.pid ? " sel" : ""}" data-ln-node="${E(p.pid)}"><span class="ln-chipp-av">${E(initials(p.name))}</span><span class="ln-chipp-n">${E(p.name)}</span><span class="ln-pos">${E(p.pos)}</span><span class="ln-st ${stCls(p.status)}">${E(p.status)}</span></button>`).join("")}</div>` : ""; };
      return `<section class="ln-bn ${sideCls(w)}"><h4>${E(teamName(sd.sd.team))}</h4>${grp((p) => /Out|Injur|Suspend|IR/i.test(p.status), "Injured / out")}${grp((p) => /Scratch|Not dressed/i.test(p.status), "Scratched / not dressed")}${grp((p) => /Day-to-day/i.test(p.status), "Day-to-day")}${grp((p) => !/Out|Injur|Suspend|IR|Scratch|Not dressed|Day-to-day/i.test(p.status), sd.kind === "projected" ? "Extras (not in last lineup)" : "Other")}</section>`;
    }).join("");
  }
  function sideCard(S) {
    const sel = findP(S, S.sel) || sorted(allPlayers(S), { ...S, pos: "all", sort: "chance" })[0];
    return `<div class="ln-side"><div class="ln-side-h">Player card</div>${sel ? cardHTML(sel, S, { profile: true, full: true, sel: true }) : `<div class="ln-empty">Tap a player on the rink.</div>`}</div>`;
  }
  function rinkView(S) {
    const both = ((LN.root && LN.root.getBoundingClientRect().width) || window.innerWidth) > 900;
    const tabs = both ? "" : `<div class="ln-seg ln-tabs" role="group" aria-label="Team">${["away", "home"].map((w) => `<button type="button" class="ln-pill ${sideCls(w)}${S.tm === w ? " on" : ""}" data-ln-tm="${w}">${E(S.sides[w].sd.team)}</button>`).join("")}</div>`;
    const proj = [S.sides.away, S.sides.home].some((s) => s.kind === "projected");
    const conf = [S.sides.away, S.sides.home].some((s) => s.kind === "confirmed");
    const note = `<div class="ln-note">${proj ? "<b>Projected</b> = each team's lines from its last game, with players now listed out tagged in place. " : ""}${conf ? "<b>Confirmed lineup</b> = tonight's dressed players are official; line spots stay as last game's until enough of tonight's game is played. " : ""}Lines are read from shared ice time, so in-game shuffles can blur them. Times show how long a unit was on the ice together.</div>`;
    return `${tabs}<div class="ln-main"><div class="ln-rinks${both ? " two" : ""}">${both ? rinkHTML(S, "away") + rinkHTML(S, "home") : rinkHTML(S, S.tm)}</div>${sideCard(S)}</div>${note}<div class="ln-bench">${outListHTML(S)}</div>`;
  }
  function listView(S) {
    const tabs = `<div class="ln-seg ln-tabs" role="group" aria-label="Team">${["away", "home"].map((w) => `<button type="button" class="ln-pill ${sideCls(w)}${S.tm === w ? " on" : ""}" data-ln-tm="${w}">${E(teamName(S.sides[w].sd.team))} <span>${Object.keys(S.sides[w].players).length}</span></button>`).join("")}</div>`;
    const list = sorted(Object.values(S.sides[S.tm].players), S);
    return `${tabs}${list.length ? `<div class="ln-grid">${list.map((p) => cardHTML(p, S, { sel: S.sel === p.pid })).join("")}</div>` : `<div class="ln-empty">No players match these filters.</div>`}`;
  }
  function changesView(S) {
    return `<div class="ln-chcols">${["away", "home"].map((w) => {
      const sd = S.sides[w], C = (sd.sd.changes || []);
      const pv = sd.sd.prev, bs = sd.sd.basis;
      const g1 = (x) => `${fmtDay(x.date)} vs ${E(x.opp)}`;
      const since = sd.kind === "projected" ? (bs ? `Last game ${g1(bs)}${pv ? `, compared with ${g1(pv)}` : ""}` : "")
        : sd.kind === "confirmed" ? (bs ? `Tonight's dressed players compared with ${g1(bs)}${pv ? `; line moves are ${g1(bs)} compared with ${g1(pv)}` : ""}` : "")
        : (pv ? `Tonight's lines compared with ${g1(pv)}` : "");
      const body = C.length ? C.map((c) => { const p = sd.players[String(c.pid)]; return `<button type="button" class="ln-chg k-${E(c.kind)}" data-ln-pick="${E(c.pid)}"><span class="ln-chg-i">${CH[c.kind] || "•"}</span><div><b>${E(p ? p.name : c.pid)}</b> <span class="ln-chg-t">${E(c.text)}</span><small>${E(c.note)}</small></div></button>`; }).join("") : `<div class="ln-empty">No line changes from the previous game.</div>`;
      return `<section class="ln-chcol ${sideCls(w)}"><h4>${E(teamName(sd.sd.team))}</h4><div class="ln-since">${since}</div>${body}</section>`;
    }).join("")}</div><div class="ln-note">Changes are read game to game from who actually played together. A player is never taken off any board because of a line change; he is only tagged.</div>`;
  }
  function sheetHTML(S) {
    const g = S.g, lbl = g.confirmed ? "Confirmed lineups" : [S.sides.away, S.sides.home].some((s) => s.kind === "projected") ? "Projected lines" : "Lines";
    return `<div class="ln-sheet" role="dialog" aria-modal="true" aria-label="Lines ${E(g.away)} at ${E(g.home)}">
      <div class="ln-hd"><div class="ln-hd-t"><div class="ln-hd-m">${typeof logo === "function" ? logo(g.away) : ""}<h3>${E(teamName(g.away))} <i>at</i> ${E(teamName(g.home))}</h3>${typeof logo === "function" ? logo(g.home) : ""}</div>
        <div class="ln-hd-s">${E(fmtDay(g.date))} · ${E(g.time || "")} ET · <span class="ln-flag${g.confirmed ? " ok" : ""}">${lbl}</span>${LN.R && LN.R.updatedET ? ` <span class="ln-mut">updated ${E(LN.R.updatedET)}</span>` : ""}</div></div>
        <button type="button" class="ln-x" data-ln-close="1" aria-label="Close lines">×</button></div>
      <div class="ln-body">${ctxHTML(S)}${controlsHTML(S)}<div class="ln-view" id="ln-view">${S.view === "rink" ? rinkView(S) : S.view === "list" ? listView(S) : changesView(S)}</div></div></div>`;
  }

  /* ---------- state + render ---------- */
  function render(keepScroll) {
    const S = LN.S; if (!S || !LN.root) return;
    S.sides = { away: buildSide(S, "away"), home: buildSide(S, "home") };
    const ranked = allPlayers(S).filter((p) => !p.isG && p.pG != null && !p.out).sort((a, b) => b.pG - a.pG);
    ranked.slice(0, 3).forEach((p, i) => { p.rank = i + 1; });
    allPlayers(S).forEach((p) => derive(S, p));
    const body = LN.root.querySelector(".ln-body"), top = body ? body.scrollTop : 0;
    LN.root.innerHTML = `<div class="ln-scrim" data-ln-close="1"></div>${sheetHTML(S)}`;
    const nb = LN.root.querySelector(".ln-body"); if (nb && keepScroll) nb.scrollTop = top;
  }
  function openSheet(gid) {
    const root = LN.root = LN.root || (function () { const r = document.createElement("div"); r.id = "ln-root"; r.className = "ln-root"; document.body.appendChild(r); return r; })();
    LN.lastFocus = document.activeElement;
    root.innerHTML = `<div class="ln-scrim" data-ln-close="1"></div><div class="ln-sheet loading"><div class="ln-ld">Loading lines…</div></div>`;
    root.classList.add("open"); document.body.classList.add("ln-lock"); fitRoot();
    LN.S = { gid: String(gid), pending: true };
    const S0 = LN.S;
    loadData().then(() => {
      if (LN.S !== S0) return;
      const g = LN.R && LN.R.games && LN.R.games[String(gid)];
      if (!g) { root.querySelector(".ln-ld").textContent = "Lines for this game are not available yet."; return; }
      LN.S = { gid: String(gid), g, view: "rink", unit: "ev", metric: "pG", sort: "chance", pos: "all", tm: "away", sel: "" };
      render(false);
      const top = allPlayers(LN.S).filter((p) => p.rank === 1)[0]; if (top) { LN.S.sel = top.pid; LN.S.tm = top.team; render(true); }
      const bt = root.querySelector(".ln-x"); if (bt) bt.focus({ preventScroll: true });
    });
  }
  /* Size the sheet to what the phone actually shows: if the page behind is wider than the screen, a fixed
     full-screen layer would otherwise be as wide as the page and spill off the right edge. */
  function fitRoot() {
    const r = LN.root, vv = window.visualViewport; if (!r) return;
    if (vv && vv.width && Math.abs(vv.width - window.innerWidth) > 1) { r.style.left = vv.offsetLeft + "px"; r.style.top = vv.offsetTop + "px"; r.style.width = vv.width + "px"; r.style.height = vv.height + "px"; r.style.right = "auto"; r.style.bottom = "auto"; }
    else { r.style.left = r.style.top = r.style.width = r.style.height = r.style.right = r.style.bottom = ""; }
  }
  if (window.visualViewport) { window.visualViewport.addEventListener("resize", () => { if (LN.S) fitRoot(); }); window.visualViewport.addEventListener("scroll", () => { if (LN.S) fitRoot(); }); }
  function closeSheet() {
    if (!LN.root) return;
    LN.root.classList.remove("open"); document.body.classList.remove("ln-lock");
    const r = LN.root; LN.S = null;
    setTimeout(() => { if (!LN.S) r.innerHTML = ""; }, 320);
    if (LN.lastFocus && LN.lastFocus.focus) try { LN.lastFocus.focus({ preventScroll: true }); } catch (e) {}
  }
  function openProfile(pid) {
    if (typeof window.openNhlPlayerModal === "function") window.openNhlPlayerModal(pid);
    else location.hash = "#player/" + pid;
  }
  document.addEventListener("click", (e) => {
    const t = e.target;
    const b = t.closest && t.closest("[data-ln-game]");
    if (b) { e.preventDefault(); e.stopPropagation(); openSheet(b.getAttribute("data-ln-game")); return; }
    if (!LN.S || !LN.S.g || !LN.root || !LN.root.contains(t)) { if (LN.S && LN.root && LN.root.contains(t) && t.closest("[data-ln-close]")) closeSheet(); return; }
    const S = LN.S, c = (s) => t.closest(s);
    let el;
    if (c("[data-ln-close]")) { closeSheet(); return; }
    e.stopPropagation();
    if ((el = c("[data-ln-open]"))) { openProfile(el.getAttribute("data-ln-open")); return; }
    if ((el = c("[data-ln-view]"))) S.view = el.getAttribute("data-ln-view");
    else if ((el = c("[data-ln-unit]"))) S.unit = el.getAttribute("data-ln-unit");
    else if ((el = c("[data-ln-metric]"))) S.metric = el.getAttribute("data-ln-metric");
    else if ((el = c("[data-ln-sort]"))) S.sort = el.getAttribute("data-ln-sort");
    else if ((el = c("[data-ln-pos]"))) S.pos = el.getAttribute("data-ln-pos");
    else if ((el = c("[data-ln-tm]"))) S.tm = el.getAttribute("data-ln-tm");
    else if ((el = c("[data-ln-pick]"))) { S.sel = el.getAttribute("data-ln-pick"); const p = findP(S, S.sel); if (p) S.tm = p.team; S.view = "rink"; }
    else if ((el = c("[data-ln-node]"))) { S.sel = el.getAttribute("data-ln-node"); const p = findP(S, S.sel); if (p) S.tm = p.team; }
    else if ((el = c("[data-ln-card]"))) { if (S.view === "list") { S.sel = el.getAttribute("data-ln-card"); S.view = "rink"; } else { openProfile(el.getAttribute("data-ln-card")); return; } }
    else return;
    render(true);
    if (el && (el.hasAttribute("data-ln-node") || el.hasAttribute("data-ln-pick")) && window.matchMedia("(max-width:900px)").matches) { const sd = LN.root.querySelector(".ln-side"); if (sd) sd.scrollIntoView({ behavior: "smooth", block: "nearest" }); }
  }, true);
  document.addEventListener("keydown", (e) => {
    if (!LN.S) return;
    if (e.key === "Escape") { const pm = g$("nhl-pmodal-backdrop"); if (!(pm && pm.classList.contains("open"))) closeSheet(); return; }
    if ((e.key === "Enter" || e.key === " ") && e.target.matches && e.target.matches("[data-ln-card]")) { e.preventDefault(); openProfile(e.target.getAttribute("data-ln-card")); }
  }, true);
  let rz; window.addEventListener("resize", () => { clearTimeout(rz); rz = setTimeout(() => { if (LN.S) fitRoot(); if (LN.S && LN.S.g) render(true); }, 180); });
  window.__LN = LN;
  window.__LN_OPEN = openSheet;
})();
