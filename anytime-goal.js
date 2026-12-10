/* NHL Lab · Anytime Goal Board. Display only. Reads data/anytime_goal.json (built by scripts/build_anytime_goal.py).
   Each game's rows are frozen at its last pre-puck-drop build; results are filled in after the game is final. */
(function(){
const CSS=`.atg h2{margin:0 0 4px;font-size:19px}.atg .sub{color:var(--m);font-size:12px;margin:0 0 10px;line-height:1.5}
.atg .ctl{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0}.atg .ctl .lb{font-size:11px;color:var(--m);align-self:center;margin-right:2px;text-transform:uppercase;letter-spacing:.04em}
.atg button.pb{appearance:none;-webkit-appearance:none;font:600 12px/1 system-ui,sans-serif;color:var(--m);background:var(--p2);border:1px solid var(--b);border-radius:99px;padding:8px 13px;cursor:pointer;white-space:nowrap}
.atg button.pb:hover{color:var(--t)}.atg button.pb.on{background:var(--a);border-color:var(--a);color:#001018}.atg button.pb:focus-visible{outline:2px solid var(--a);outline-offset:2px}
.atg .gr{display:inline-block;min-width:34px;text-align:center;border-radius:99px;font-weight:800;padding:3px 8px;font-size:12px}
.atg .gA{background:#0c2b20;color:#6ee7b7;border:1px solid #1d6b4c}.atg .gB{background:#0f2440;color:#93c5fd;border:1px solid #1e4b80}.atg .gC{background:#2a2205;color:#fcd34d;border:1px solid #6b5512}.atg .gD{background:#3a0f18;color:#fca5a5;border:1px solid #7a1f30}
.atg .bars{display:inline-flex;gap:2px;vertical-align:middle}.atg .bars i{display:inline-block;width:8px;height:15px;border-radius:2px;background:#3a2030}.atg .bars i.h{background:var(--g)}
.atg .rk{display:inline-block;min-width:30px;text-align:center;border-radius:99px;padding:1px 6px;font-size:11px;font-weight:700}
.atg .r5{background:#14532d;color:#bbf7d0}.atg .r4{background:#1f3d2b;color:#a7f3d0}.atg .r3{background:#26304f;color:#e2e8f0}.atg .r2{background:#4a2a12;color:#fed7aa}.atg .r1{background:#5b1a22;color:#fecaca}
.atg .tag{font-size:10px;font-weight:700;padding:1px 7px;border-radius:99px;margin-left:4px;vertical-align:middle}.atg .tQ{background:#2a2205;color:var(--y);border:1px solid #6b5512}.atg .tO{background:#3a0f18;color:var(--r);border:1px solid #7a1f30}
.atg .res{font-size:11px;font-weight:800;padding:2px 8px;border-radius:99px}.atg .HIT{background:#0c2b20;color:var(--g)}.atg .MISS{background:#3a0f18;color:var(--r)}.atg .VOID{background:#26304f;color:var(--m)}.atg .PEND{background:#1a2340;color:var(--m)}
.atg td small,.atg .mt{color:var(--m);font-size:11px}.atg .ln{display:block;color:var(--m);font-size:11px;margin-top:1px}.atg tr.lk td{opacity:.92}
.atg .more{margin-top:10px}.atg .leg{display:flex;flex-wrap:wrap;gap:6px;align-items:center;font-size:11px;color:var(--m);margin-top:8px}
.atg details.rs>summary{list-style:none;cursor:pointer;font-weight:700;font-size:15px;display:flex;align-items:center;gap:8px}.atg details.rs>summary::-webkit-details-marker{display:none}
.atg details.rs>summary:after{content:'▾';color:var(--m);margin-left:auto;transition:transform .15s}.atg details.rs[open]>summary:after{transform:rotate(180deg)}
.atg .cnt{display:grid;grid-template-columns:repeat(auto-fill,minmax(118px,1fr));gap:8px;margin:10px 0}.atg .cnt div{background:var(--p2);border-radius:10px;padding:8px 10px}.atg .cnt b{display:block;font-size:16px}.atg .cnt span{font-size:11px;color:var(--m)}
.atg .cards{display:none}
@media(max-width:700px){.atg .tw{display:none}.atg .cards{display:block}.atg button.pb{padding:8px 11px}
.atg .cd{border-bottom:1px solid var(--b);padding:10px 2px}.atg .cd .t{display:flex;align-items:center;gap:8px}.atg .cd .t .n{font-weight:700;flex:1;min-width:0}.atg .cd .t .pc{font-weight:800;font-size:17px}
.atg .cd .kv2{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:4px 10px;margin-top:6px;font-size:12px}.atg .cd .kv2 .k{color:var(--m);font-size:10px;display:block;text-transform:uppercase;letter-spacing:.03em}.atg .ctl{flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none;padding-bottom:2px}.atg .ctl::-webkit-scrollbar{display:none}}`;
let S={view:'best',pos:'all',game:'all',n:25,rday:null},J=null,CTX=null;
const e=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const pc=x=>x==null?'–':Math.round(x*100)+'%';
const rkc=r=>r==null?'r3':r>=27?'r5':r>=21?'r4':r>=12?'r3':r>=6?'r2':'r1';
const px=r=>r.price==null?'<span class="mt">no price yet</span>':`<b>${r.price>0?'+':''}${r.price}</b> <small>${e(r.book||'')}</small>${r.implied!=null?`<span class="ln">${pc(r.implied)} implied</span>`:''}`;
const tagc=t=>!t?'':`<span class="tag ${t==='Questionable'?'tQ':'tO'}">${e(t)}</span>`;
const bars=a=>`<span class="bars">${(a||[]).slice().reverse().map(g=>`<i class="${g>0?'h':''}" title="${g} G"></i>`).join('')}</span>`;
const nm=r=>{const P=CTX&&CTX.pl;return P?P(r.pid,r.name):e(r.name)};
const soft=r=>((r.opp_xga_rk||16)+(r.opp_ga_rk||16))/2+(r.goalie&&r.goalie.weak?4:0);
function gl(r){const g=r.goalie;if(!g)return'<span class="mt">TBD</span>';const ln=g.name.split(' ').slice(-1)[0];return `${e(ln)} <span class="pill ${g.status==='Confirmed'?'ok':'proj'}">${g.status==='Confirmed'?'Confirmed':'Projected'}</span>${g.l10_sv!=null?`<span class="ln">L10 SV ${(+g.l10_sv).toFixed(3).replace(/^0/,'')}${g.gsax!=null?` · GSAx ${g.gsax>0?'+':''}${g.gsax}`:''}</span>`:''}`}
function lockTxt(r,day){const g=day.games[r.gid]||{};if(g.open)return'';return r.res?`<span class="res ${r.res}">${r.res}${r.goals?` · ${r.goals} G`:''}</span>`:'<span class="res PEND">🔒 Locked</span>'}
let EL=null;
function why(r){const R=r.reasoning_v2;if(!R)return'';if(!window.SLReason){if(!window.__slrReq){window.__slrReq=1;const sc=document.createElement('script');sc.src='https://sportslabshq.com/sl/reasoning.js?v=1';sc.onload=()=>{if(EL&&document.body.contains(EL))draw(EL)};document.head.appendChild(sc)}return''}
return SLReason.pill(r.gid+'|'+r.pid,R,{title:r.name,sub:r.team+' '+(r.home?'vs':'@')+' '+r.opp+' · Anytime goal',tags:['Grade '+r.grade,pc(r.pG)+' chance']})}
function role(r){return [r.pp_unit&&r.pp_unit!=='-'?r.pp_unit:null,r.ev_line].filter(Boolean).join(' · ')}
function list(day){let L=day.rows.filter(r=>(S.pos==='all'||(S.pos==='D'?r.pos==='D':r.pos!=='D'))&&(S.game==='all'||String(r.gid)===S.game));
 if(S.view!=='best'){L=L.filter(r=>(r.pG||0)>=0.18);L.sort((a,b)=>S.view==='soft'?soft(b)-soft(a)||b.pG-a.pG:soft(a)-soft(b)||b.pG-a.pG)}return L}
function row(r,day){const g=day.games[r.gid]||{};const opp=`${r.home?'vs':'@'} ${e(r.opp)}`;return `<tr class="${g.open?'':'lk'}"><td class="l"><b>#${r.rank}</b></td><td class="l">${nm(r)}${tagc(r.status_tag)}<span class="ln">${e(r.team)} ${opp} · ${e(r.pos||'')}${role(r)?' · '+e(role(r)):''}</span>${why(r)?`<div style="margin-top:5px">${why(r)}</div>`:''}</td>
<td><span class="gr g${r.grade[0]}">${r.grade}</span></td><td><b>${pc(r.pG)}</b></td><td>Yes 0.5<span class="ln">${px(r)}</span></td>
<td>${bars(r.l5)} <small>${r.l5_hits}/${(r.l5||[]).length}</small></td><td>${r.l10_hits}/${(r.l10||[]).length}</td><td>${r.szn_games_w_goal}/${r.szn_gp} <small>${pc(r.szn_rate)}</small><span class="ln">${r.szn_goals} G</span></td>
<td>${r.opp_xga!=null?`<span class="rk ${rkc(r.opp_xga_rk)}">#${r.opp_xga_rk}</span> <small>${r.opp_xga} xGA/g</small>`:'–'}<span class="ln">${r.opp_ga!=null?`<span class="rk ${rkc(r.opp_ga_rk)}">#${r.opp_ga_rk}</span> ${r.opp_ga} GA/g`:''}</span></td>
<td class="l">${gl(r)}</td><td>${r.pp_toi!=null?r.pp_toi+' min':'–'}<span class="ln">TOI L5 ${r.toi5??'–'} · SOG L10 ${r.sog10??'–'}</span></td><td>${lockTxt(r,day)}</td></tr>`}
function card(r,day){const opp=`${r.home?'vs':'@'} ${e(r.opp)}`;return `<div class="cd"><div class="t"><b>#${r.rank}</b><span class="gr g${r.grade[0]}">${r.grade}</span><span class="n">${nm(r)}${tagc(r.status_tag)}<span class="ln">${e(r.team)} ${opp} · ${e(r.pos||'')}${role(r)?' · '+e(role(r)):''}</span></span><span class="pc">${pc(r.pG)}</span></div>
<div class="kv2"><div><span class="k">Yes 0.5</span>${px(r)}</div><div><span class="k">Last 5</span>${bars(r.l5)} ${r.l5_hits}/${(r.l5||[]).length} · L10 ${r.l10_hits}/${(r.l10||[]).length}</div><div><span class="k">Season games w/ goal</span>${r.szn_games_w_goal}/${r.szn_gp} (${pc(r.szn_rate)})</div>
<div><span class="k">Opp xGA · GA per game</span>${r.opp_xga!=null?`<span class="rk ${rkc(r.opp_xga_rk)}">#${r.opp_xga_rk}</span> ${r.opp_xga}`:'–'} · ${r.opp_ga??'–'}</div><div><span class="k">Opp goalie</span>${gl(r)}</div><div><span class="k">PP TOI · TOI L5</span>${r.pp_toi??'–'} · ${r.toi5??'–'}</div></div>${lockTxt(r,day)||why(r)?`<div style="margin-top:6px;display:flex;gap:8px;align-items:center;flex-wrap:wrap">${why(r)}${lockTxt(r,day)}</div>`:''}</div>`}
function results(){const ds=Object.keys(J.days).sort().reverse().filter(d=>J.days[d].rows.some(r=>r.res));if(!ds.length)return'';const d=S.rday&&ds.includes(S.rday)?S.rday:ds[0];const day=J.days[d],R=day.results||{};
 const G=['A+','A','A-','B+','B','B-','C+','C','D'];const fx=o=>o?`${o.hit}–${o.miss}${o.void?` <small>· ${o.void} void</small>`:''}${o.pending?` <small>· ${o.pending} pending</small>`:''}`:'–';
 const hr=o=>o&&o.hit+o.miss?Math.round(100*o.hit/(o.hit+o.miss))+'%':'–';
 const exp=g=>{const o=R.by_grade&&R.by_grade[g];return o&&o.hit+o.miss&&o.exp_sum!=null?Math.round(100*o.exp_sum/(o.hit+o.miss))+'%':'–'};
 const top=day.rows.filter(r=>r.rank<=25);
 return `<div class="card"><details class="rs"><summary>📊 Results <span class="mt" style="font-weight:600">graded from official box scores · anytime goal = 1+ goal · didn't play = void</span></summary>
<div class="ctl">${ds.map(x=>`<button class="pb ${x===d?'on':''}" data-rday="${x}">${new Date(x+'T12:00').toLocaleDateString('en-US',{weekday:'short',month:'short',day:'numeric'})}</button>`).join('')}</div>
<div class="cnt"><div><span>Top 10</span><b>${fx(R.top10)}</b><span>${hr(R.top10)} hit</span></div><div><span>Top 25</span><b>${fx(R.top25)}</b><span>${hr(R.top25)} hit</span></div></div>
<div class="tw"><table><tr><th class="l">Grade</th><th>Hits–misses</th><th>Hit rate</th><th>Model expected</th></tr>${G.filter(g=>R.by_grade&&R.by_grade[g]).map(g=>`<tr><td class="l"><span class="gr g${g[0]}">${g}</span></td><td>${fx(R.by_grade[g])}</td><td>${hr(R.by_grade[g])}</td><td>${exp(g)}</td></tr>`).join('')}</table></div>
<div class="cards">${G.filter(g=>R.by_grade&&R.by_grade[g]).map(g=>`<div class="cd"><div class="t"><span class="gr g${g[0]}">${g}</span><span class="n">${fx(R.by_grade[g])}</span><span class="pc">${hr(R.by_grade[g])}</span></div><div class="mt">model expected ${exp(g)}</div></div>`).join('')}</div>
<h3 style="margin:14px 0 6px;font-size:14px">Top 25 as locked before puck drop</h3><div>${top.map(r=>`<div style="display:flex;gap:8px;align-items:center;padding:5px 0;border-bottom:1px solid var(--b);font-size:13px"><b style="min-width:30px">#${r.rank}</b><span class="gr g${r.grade[0]}">${r.grade}</span><span style="flex:1;min-width:0">${nm(r)} <span class="mt">${e(r.team)} ${r.home?'vs':'@'} ${e(r.opp)} · ${pc(r.pG)}${r.price!=null?` · ${r.price>0?'+':''}${r.price}`:''}</span></span><span class="res ${r.res||'PEND'}">${r.res||'Pending'}${r.goals?` · ${r.goals} G`:''}</span></div>`).join('')}</div></details></div>`}
function draw(el){EL=el;const day=J.days[J.today]||J.days[Object.keys(J.days).sort().pop()];const L=list(day);const gs=Object.entries(day.games);
 const upd=new Date(J.updated).toLocaleString('en-US',{timeZone:'America/New_York',month:'short',day:'numeric',hour:'numeric',minute:'2-digit'});
 const ttl={best:'Best anytime goal chances',soft:'Softest matchups',tough:'Toughest matchups'}[S.view];
 el.innerHTML=`<div class="atg"><div class="card"><h2>🚨 Anytime Goal Board</h2><div class="sub">${new Date((J.today||'')+'T12:00').toLocaleDateString('en-US',{weekday:'long',month:'short',day:'numeric'})} · updated ${upd} ET. Every skater on tonight's slate, ranked by our model's chance he scores at least once (line: Yes 0.5). Each game locks at puck drop: its ranks and grades never change after that, and no game's result is used in its own row.</div>
<div class="ctl"><span class="lb">View</span>${[['best','Best'],['soft','Softest matchups'],['tough','Toughest matchups']].map(([k,l])=>`<button class="pb ${S.view===k?'on':''}" data-k="view" data-v="${k}">${l}</button>`).join('')}</div>
<div class="ctl"><span class="lb">Position</span>${[['all','All skaters'],['F','Forwards'],['D','Defense']].map(([k,l])=>`<button class="pb ${S.pos===k?'on':''}" data-k="pos" data-v="${k}">${l}</button>`).join('')}</div>
<div class="ctl"><span class="lb">Game</span><button class="pb ${S.game==='all'?'on':''}" data-k="game" data-v="all">All games</button>${gs.map(([id,g])=>`<button class="pb ${S.game===id?'on':''}" data-k="game" data-v="${id}">${g.open?'':'🔒 '}${e(g.away)} @ ${e(g.home)} <span class="mt">${e(g.score?g.score.join('–'):g.time||'')}</span></button>`).join('')}</div>
<h3 style="margin:12px 0 6px;font-size:15px">${ttl} <span class="mt">(${L.length})</span></h3>
<div class="tw"><table><tr><th class="l">#</th><th class="l">Player</th><th>Grade</th><th>Model</th><th>Line · price</th><th>L5 goals</th><th>L10</th><th>Season</th><th>Opp defense</th><th class="l">Opp goalie</th><th>PP TOI</th><th></th></tr>${L.slice(0,S.n).map(r=>row(r,day)).join('')}</table></div>
<div class="cards">${L.slice(0,S.n).map(r=>card(r,day)).join('')}</div>
<div class="more">${S.n<L.length?`<button class="pb" data-more="1">Show 25 more (${Math.min(S.n+25,L.length)} of ${L.length})</button>`:''} ${S.n>25?'<button class="pb" data-more="0">Back to top 25</button>':''}</div>
<div class="leg"><span>Opponent defense rank:</span><span class="rk r5">#27–32 soft</span><span class="rk r4">#21–26</span><span class="rk r3">#12–20</span><span class="rk r2">#6–11</span><span class="rk r1">#1–5 tough</span><span>· bars = last 5 games, green = scored</span></div>
<p class="small m" style="margin-top:10px;line-height:1.5"><b>Grade</b> comes straight from the model chance: A+ 40%+, A 35%+, A- 31%+, B+ 27%+, B 23%+, B- 19%+, C+ 16%+, C 12%+, D below. <b>Season</b>: games with a goal out of games played this season. <b>Opp defense</b>: expected goals and goals allowed per game this season, ranked 1–32 (32 = allows the most). <b>Opp goalie</b>: projected until the team confirms. Players listed Questionable, Doubtful, Out or Not in lineup stay on the board with a tag; traded or released players are removed. Prices are the best posted Yes price before puck drop, books anonymized. Research only, not Highlighted plays. Team data partly from MoneyPuck.com.</p></div>
${results()}</div>`;
 el.querySelectorAll('[data-k]').forEach(b=>b.onclick=()=>{S[b.dataset.k]=b.dataset.v;S.n=25;draw(el)});
 el.querySelectorAll('[data-more]').forEach(b=>b.onclick=()=>{S.n=b.dataset.more==='1'?S.n+25:25;draw(el)});
 el.querySelectorAll('[data-rday]').forEach(b=>b.onclick=()=>{S.rday=b.dataset.rday;draw(el);const d=el.querySelector('details.rs');if(d)d.open=true})}
window.NHLATG=async function(el,ctx){CTX=ctx||{};if(!document.getElementById('atg-css')){const s=document.createElement('style');s.id='atg-css';s.textContent=CSS;document.head.appendChild(s)}
 try{J=await fetch('data/anytime_goal.json?t='+Date.now()).then(r=>{if(!r.ok)throw 0;return r.json()})}catch(x){el.innerHTML='<div class="card m">The Anytime Goal Board is unavailable right now.</div>';return}draw(el)};
})();
