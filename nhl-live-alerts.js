/* NHL Lab: Live tab "Shots Without a Point" (Look at for 1+ point live).
   Data: https://nhl-live-alerts.kuritzmike.workers.dev/data/nhl_live_alerts.json + nhl_live_record.json (live Worker),
   falling back to https://betlab.sportslabshq.com/data/ copies if the Worker fails, times out, or returns non-OK/invalid JSON.
   Display only. Results & Record sits at the bottom in one collapsible section. */
(function(){
'use strict';
const BL='https://betlab.sportslabshq.com/data/';
const WK='https://nhl-live-alerts.kuritzmike.workers.dev/data/';
const WK_TIMEOUT=8000;
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const POS={C:'C',L:'LW',R:'RW',D:'D'};
const pct=v=>v==null?'—':(+v).toFixed(1)+'%';
const todayET=()=>new Date().toLocaleDateString('en-CA',{timeZone:'America/New_York'});
let LV=null,RC=null,timer=null,host=null;
const css=`.nlv-bar{display:flex;gap:8px;flex-wrap:wrap;align-items:center;justify-content:space-between;background:var(--p);border:1px solid var(--b);border-radius:12px;padding:10px 12px;margin-bottom:12px}
.nlv-dot{display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--r);animation:nlvp 1.6s infinite;vertical-align:1px}
@keyframes nlvp{0%{box-shadow:0 0 0 0 rgba(255,107,122,.6)}70%{box-shadow:0 0 0 7px rgba(255,107,122,0)}100%{box-shadow:0 0 0 0 rgba(255,107,122,0)}}
.nlv-grid{display:grid;gap:12px;grid-template-columns:repeat(auto-fill,minmax(460px,1fr))}
.nlv-card{background:var(--p2);border:1px solid var(--b);border-radius:12px;padding:12px;display:flex;flex-direction:column;gap:8px}
.nlv-top{display:flex;justify-content:space-between;align-items:center;gap:6px;flex-wrap:wrap}
.nlv-pl{display:flex;align-items:center;gap:10px}.nlv-pl img.hs{width:44px;height:44px;border-radius:50%;background:var(--p);object-fit:cover;border:1px solid var(--b)}
.nlv-pl img.lg{width:20px;height:20px;vertical-align:-4px}
.nlv-look{font-size:12px;font-weight:800;color:var(--g)}
.nlv-row{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px}
.nlv-cell{background:var(--p);border:1px solid var(--b);border-radius:8px;padding:7px 9px}
.nlv-cell .l{font-size:10px;color:var(--m);text-transform:uppercase;font-weight:800;letter-spacing:.05em;text-align:left}
.nlv-cell .v{font-size:15px;font-weight:900;margin-top:2px}.nlv-cell .s{font-size:11px;color:var(--m)}
.nlv-b{display:inline-flex;align-items:center;gap:5px;font-size:10.5px;font-weight:800;padding:2px 8px;border-radius:99px;border:1px solid var(--b);background:var(--p);white-space:nowrap}
.nlv-b.live{background:#ff6b7a26;border-color:#ff6b7a73;color:#fda4af}.nlv-b.hit{background:#3ddc9724;border-color:#3ddc9773;color:var(--g)}.nlv-b.miss{background:#ff6b7a1f;border-color:#ff6b7a66;color:#ff8a95}
#nlv-results{margin:22px 0 10px}#nlv-results>summary{cursor:pointer;list-style:none;display:flex;align-items:center;gap:10px;flex-wrap:wrap;font-weight:800;font-size:14px;padding:12px 14px;border-radius:12px;background:linear-gradient(180deg,#101a31,#0d1629);border:1px solid var(--b);min-height:44px}
#nlv-results>summary::-webkit-details-marker{display:none}#nlv-results>summary .car{margin-left:auto;color:#7dd3fc;font-size:12px}
#nlv-results[open]>summary .car::after{content:'Hide'}#nlv-results:not([open])>summary .car::after{content:'Show'}
.nlv-chip{display:inline-flex;align-items:center;padding:3px 9px;border-radius:99px;font-size:11.5px;font-weight:800;background:#13233f;border:1px solid #2b4570;color:#cfe3ff}
.nlv-counters{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px}.nlv-counter{flex:1 1 100px;min-width:90px;background:#0b1326;border:1px solid #22304f;border-radius:10px;padding:8px 10px;text-align:center}
.nlv-counter .v{font-size:17px;font-weight:900}.nlv-counter .l{font-size:10.5px;color:var(--m);text-transform:uppercase;letter-spacing:.04em;font-weight:800;margin-top:2px}
@media(max-width:640px){.nlv-grid{grid-template-columns:1fr}.nlv-row{grid-template-columns:repeat(2,minmax(0,1fr))}}`;
function injectCss(){if(document.getElementById('nlv-css'))return;const s=document.createElement('style');s.id='nlv-css';s.textContent=css;document.head.appendChild(s)}

function card(a){
  const r=a.result, now=a.now||{}, live=!r;
  const logo=a.side==='away'?a.away_logo:a.home_logo;
  const res=r?`<div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;font-size:12px"><span class="nlv-b ${r.hit?'hit':'miss'}">${r.hit?'Finished with a point':'No point'} · ${esc(r.goals)}G ${esc(r.assists)}A</span><span class="nlv-b">Final ${esc(r.final)}</span></div>`
    :`<div class="small m">Now: <b style="color:var(--t)">${esc(a.away)} ${esc(now.as??a.as)} – ${esc(a.home)} ${esc(now.hs??a.hs)}</b> · ${esc(now.label||a.at)}</div>`;
  return `<div class="nlv-card" style="border-color:${live?'rgba(255,107,122,.55)':'var(--b)'}">
    <div class="nlv-top"><span class="nlv-b ${live?'live':''}">${live?'<span class="nlv-dot"></span>LIVE ALERT':'FINAL'}</span><span class="small m">Highlighted ${esc(a.fired_et)}</span></div>
    <div class="small m">${esc(a.away_name||a.away)} ${esc(a.as)} @ ${esc(a.home_name||a.home)} ${esc(a.hs)} · <b style="color:var(--t)">${esc(a.at)}</b></div>
    <div class="nlv-pl">${a.headshot?`<img class="hs" src="${esc(a.headshot)}" alt="" loading="lazy" onerror="this.style.visibility='hidden'">`:''}
      <div><div style="font-size:16px;font-weight:900"><a class="nhl-pl-link" data-pid="${esc(a.player_id)}" href="#player/${esc(a.player_id)}">${esc(a.player)}</a> ${logo?`<img class="lg" src="${esc(logo)}" alt="">`:''} <span class="m" style="font-size:12px"><a href="#team/${esc(a.team)}">${esc(a.team)}</a> · ${esc(POS[a.pos]||a.pos)}${a.sweater?' · #'+esc(a.sweater):''}</span></div>
      <div class="nlv-look">Look at for 1+ point live</div></div></div>
    <div class="nlv-row">
      <div class="nlv-cell"><div class="l">Shots on goal</div><div class="v">${esc(a.sog)}</div><div class="s">floor ${esc(a.floor||2)}+</div></div>
      <div class="nlv-cell"><div class="l">Shot attempts</div><div class="v">${esc(a.att)}</div><div class="s">${esc(a.sog)} SOG · ${esc(a.missed)} missed · ${esc(a.blocked)} blocked</div></div>
      <div class="nlv-cell"><div class="l">Points</div><div class="v">${esc(a.pts)}</div><div class="s">at alert</div></div>
      <div class="nlv-cell"><div class="l">TOI</div><div class="v">${esc(a.toi)}</div><div class="s">at alert</div></div>
    </div>${res}</div>`;
}

function results(){
  const R=RC||{}, A=(LV&&LV.alerts)||[], gradedToday=A.filter(a=>a.result);
  const rec=R.n?`${R.hits}/${R.n} · ${pct(R.pct)}`:'No graded alerts yet';
  const rows=gradedToday.length?`<div class="tw" style="margin-top:10px"><table><tr><th>Player</th><th>Team</th><th>At</th><th>SOG</th><th>Attempts</th><th>Final pts</th><th>Result</th></tr>${gradedToday.map(a=>`<tr><td>${esc(a.player)}</td><td>${esc(a.team)}</td><td>${esc(a.at)}</td><td>${esc(a.sog)}</td><td>${esc(a.att)}</td><td>${esc(a.result.points)}</td><td class="${a.result.hit?'g':'r'}">${a.result.hit?'Hit':'Miss'}</td></tr>`).join('')}</table></div>`:'';
  return `<details id="nlv-results"><summary>📊 Results &amp; Record <span class="nlv-chip">${esc(rec)}</span>${R.pending?`<span class="nlv-chip">${esc(R.pending)} pending</span>`:''}<span class="car"></span></summary>
    <div class="card" style="margin-top:10px"><h3>Forward record</h3>
      <div class="nlv-counters">
        <div class="nlv-counter"><div class="v">${esc(R.n||0)}</div><div class="l">Graded</div></div>
        <div class="nlv-counter"><div class="v g">${esc(R.hits||0)}</div><div class="l">Hit (1+ point)</div></div>
        <div class="nlv-counter"><div class="v">${pct(R.pct)}</div><div class="l">Hit rate</div></div>
        <div class="nlv-counter"><div class="v">${esc(R.pending||0)}</div><div class="l">Pending</div></div>
      </div>
      <div class="small m" style="margin-top:8px">${esc(R.note||'Forward record: highlighted players who finished with 1+ point. No prices are logged, so this is a hit rate, not units.')}${R.since?' Since '+esc(R.since)+'.':''}</div>
      ${gradedToday.length?`<h3 style="margin-top:12px">Graded today</h3>${rows}`:''}
    </div></details>`;
}

function draw(){
  if(!host||!document.body.contains(host))return;
  const wasOpen=!!host.querySelector('#nlv-results[open]');
  const stale=LV&&LV.date&&LV.date!==todayET();
  const A=(LV&&!stale&&LV.alerts)||[], act=A.filter(a=>!a.result), done=A.filter(a=>a.result);
  host.innerHTML=`<h2>🔴 Live · Shots Without a Point</h2>
    <div class="nlv-bar"><span style="font-weight:800"><span class="nlv-dot"></span>&nbsp; Look at for 1+ point live</span>
      <span class="small m">${LV&&LV.updated_et?'Updated '+esc(LV.updated_et):'Waiting for the first update'}${LV&&LV.live_games!=null?' · '+esc(LV.live_games)+' game'+(LV.live_games===1?'':'s')+' live':''} · refreshes every minute</span></div>
    <div class="card small" style="padding:10px 12px"><b>Rule:</b> <span class="m">${esc((LV&&LV.rule)||'Live NHL, from 10:00 elapsed in the 1st through 10:00 left in the 3rd: the top forward on each team with 2+ shots on goal and 0 points. Look at for 1+ point live.')}</span><br><span class="m">No live prices are shown; check the live 1+ point price first.</span></div>
    ${act.length?`<h3 style="margin:6px 0 10px">Active (${act.length})</h3><div class="nlv-grid">${act.map(card).join('')}</div>`
      :`<div class="card m" style="text-align:center;padding:22px">No active alerts right now.${LV&&LV.live_games?' Watching '+esc(LV.live_games)+' live game'+(LV.live_games===1?'':'s')+'.':' Alerts appear here while games are live.'}</div>`}
    ${done.length?`<h3 style="margin:16px 0 10px">Earlier today (${done.length})</h3><div class="nlv-grid">${done.map(card).join('')}</div>`:''}
    ${results()}
    <div class="small m" style="margin:10px 0 20px">Highlighted live look · For informational and entertainment purposes only · 21+ · Not betting advice · Gambling problem? 1-800-GAMBLER</div>`;
  if(wasOpen){const d=host.querySelector('#nlv-results');if(d)d.open=true}
}

async function load(){
  const v=Math.floor(Date.now()/6e4);
  const fetchJson=(u,ms)=>{
    const ac=typeof AbortController!=='undefined'?new AbortController():null;
    const t=ac&&ms?setTimeout(()=>ac.abort(),ms):null;
    return fetch(u+'?v='+v,{cache:'no-store',signal:ac?ac.signal:undefined}).then(r=>r.ok?r.json():null).catch(()=>null).finally(()=>{if(t)clearTimeout(t)});
  };
  const isObj=j=>!!j&&typeof j==='object'&&!Array.isArray(j);
  // Each file: Worker first; Bet Lab copy only if the Worker fails, times out, is non-OK, or is not the expected JSON shape.
  const get=async(file,valid)=>{
    const w=await fetchJson(WK+file,WK_TIMEOUT);
    if(isObj(w)&&valid(w))return w;
    const b=await fetchJson(BL+file);
    return isObj(b)?b:null;
  };
  const [a,r]=await Promise.all([
    get('nhl_live_alerts.json',j=>Array.isArray(j.alerts)),
    get('nhl_live_record.json',j=>j.n!=null||j.hits!=null)
  ]);
  if(a)LV=a; if(r)RC=r;
  draw();
}

window.NHLLiveAlerts=function(el){
  injectCss(); host=el; draw(); load();
  clearInterval(timer);
  timer=setInterval(()=>{ if((location.hash.slice(1)||'').split('/')[0]!=='swplive'||!document.body.contains(host)){clearInterval(timer);return} load(); },60000);
};
})();
