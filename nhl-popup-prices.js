/* NHL player pop-up: Props & Charts prices from Bet Lab's existing NHL prop feed (preview, Jan 2 2027).
   Additive only. Lazy-loads https://betlab.sportslabshq.com/data/props_nhl.json on the first player open,
   so page load is unchanged. Shows only prices Bet Lab actually posted; "—" where there is no price.
   Book letters only (Book A, Book P ...), never a sportsbook name. Display only; never feeds Highlighted plays. */
(function(){
"use strict";
const SRC='https://betlab.sportslabshq.com/data/props_nhl.json';
const ORDER_SK=['Anytime Goal','Points','Assists','Shots on Goal'];
const ORDER_G=['Saves'];
const SHORT={'Anytime Goal':'Anytime Goal','Points':'Points','Assists':'Assists','Shots on Goal':'Shots','Saves':'Saves'};
const E=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const TA={SJ:'SJS',LA:'LAK',NJ:'NJD',TB:'TBL'};const ta=t=>TA[t]||t;
const nm=s=>String(s||'').normalize('NFKD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/ jr\.?$/,'').replace(/ sr\.?$/,'').replace(/[^a-z]/g,'');
const etD=t=>{const d=new Date(t);return isNaN(d)?'':d.toLocaleDateString('en-CA',{timeZone:'America/New_York'})};
const etT=t=>{const d=new Date(t);return isNaN(d)?'':d.toLocaleString('en-US',{timeZone:'America/New_York',month:'short',day:'numeric',hour:'numeric',minute:'2-digit'})+' ET'};
const okPrice=v=>v!=null&&v!==''&&Number.isFinite(+v)&&+v!==0&&Math.abs(+v)>=100;
const am=v=>okPrice(v)?(+v>0?'+':'')+Math.round(+v):'—';
const imp=v=>{if(!okPrice(v))return null;v=+v;return v<0?(-v)/(-v+100):100/(v+100)};
const pct=x=>x==null?'—':Math.round(x*100)+'%';
function DD(){try{return (typeof D!=='undefined'&&D)||window.D||{}}catch(e){return window.D||{}}}
let FEED=null,PENDING=null;
const SEL={}; // player id -> selected market

function load(){
 if(FEED)return Promise.resolve(FEED);
 if(!PENDING)PENDING=fetch(SRC+'?t='+Date.now()).then(r=>r.ok?r.json():null).then(d=>{FEED=Array.isArray(d)?d:(d&&Array.isArray(d.props)?d.props:[]);return FEED}).catch(()=>{FEED=[];return FEED});
 return PENDING;
}
function bookLetter(row){
 // Prefer the book stored on the ladder step whose price equals the posted over price.
 const lad=Array.isArray(row.ladder)?row.ladder:[];
 for(const s of lad){if(Array.isArray(s)&&s[1]!=null&&+s[1]===+row.ov&&/^(Book|Exchange) [A-Z]$/.test(String(s[2]||'')))return s[2]}
 // Otherwise the letter Bet Lab prints next to this same price in its own text.
 const t=row.execution_thesis||{};
 const txt=[t.entry_timing,t.target_execution,t.summary].filter(Boolean).join(' ');
 const want=am(row.ov);
 const re=/\(?(Book [A-Z]|Exchange [A-Z])\)?\s*\(?([+-]\d+)\)?|([+-]\d+)\s*\((Book [A-Z]|Exchange [A-Z])\)/g;
 let m;while((m=re.exec(txt))){const b=m[1]||m[4],p=m[2]||m[3];if(b&&p===want)return b}
 return null;
}
function underPrice(row){
 const lad=Array.isArray(row.ladder)?row.ladder:[];
 for(const s of lad){if(Array.isArray(s)&&s.length>5&&s[1]!=null&&+s[1]===+row.ov&&s[4]!=null&&okPrice(s[4])&&Math.abs(+s[4]-(+s[1]))>0)return {price:+s[4]}}
 return null;
}
function gameDate(p){
 const s=(DD().slate)||{};
 const r=[...(s.rows||[]),...(s.tagged_rows||[])].find(x=>String(x.pid)===String(p.id));
 if(r&&r.date)return r.date;
 if(p.next&&p.next.date)return p.next.date;
 return null;
}
function marketsFor(p,feed){
 const order=p.pos==='G'?ORDER_G:ORDER_SK;
 const day=gameDate(p),key=nm(p.name);
 const mine=(feed||[]).filter(r=>nm(r.player)===key&&(!r.team||!p.team||ta(r.team)===ta(p.team))&&(!day||!r.time||etD(r.time)===day));
 return order.map(mk=>{
  const rows=mine.filter(r=>r.market===mk);
  const r=rows[0]||null;
  if(!r)return {market:mk,row:null,price:null};
  return {market:mk,row:r,price:okPrice(r.ov)?+r.ov:null};
 });
}
function modelFor(p,mk,line){
 const s=(DD().slate)||{};
 const r=[...(s.rows||[]),...(s.tagged_rows||[])].find(x=>String(x.pid)===String(p.id));
 if(!r)return null;
 if(mk==='Anytime Goal')return r.pGm??r.pG??null;
 // Only compare with the model when the posted line is the one the model prices (1+ point, 3+ shots).
 if(mk==='Points')return line!=null&&+line===0.5?(r.pP??null):null;
 if(mk==='Shots on Goal')return line!=null&&+line===2.5?(r.p3S??null):null;
 return null;
}
function lineTxt(mk,line){
 if(mk==='Anytime Goal')return 'Yes';
 if(line==null||!Number.isFinite(+line))return '—';
 return 'O '+line;
}
function kpi(l,v,cls){return '<div class="nhl-pp-k"><span>'+E(l)+'</span><b'+(cls?' class="'+cls+'"':'')+'>'+v+'</b></div>'}
function paint(card,p,feed){
 const ms=marketsFor(p,feed);
 const priced=ms.filter(m=>m.price!=null).length;
 let sel=SEL[p.id];
 if(!sel||!ms.some(m=>m.market===sel)){const f=ms.find(m=>m.price!=null)||ms[0];sel=f?f.market:null}
 SEL[p.id]=sel;
 const m=ms.find(x=>x.market===sel)||ms[0];
 const pills='<div class="nhl-pp-pills" role="tablist" aria-label="Prop markets">'+ms.map(x=>{
  const on=x.market===sel,ln=x.row?(x.market==='Anytime Goal'?'':(x.row.line!=null?' '+x.row.line:'')):'';
  return '<button type="button" role="tab" aria-selected="'+(on?'true':'false')+'" class="pill nhl-pp-pill'+(on?' on':'')+'" data-nhl-pp="'+E(x.market)+'">'+E(SHORT[x.market]||x.market)+E(ln)+' <b>'+(x.price!=null?am(x.price):'—')+'</b></button>'}).join('')+'</div>';
 let body='';
 if(m){
  const r=m.row,book=r&&m.price!=null?bookLetter(r):null,un=r&&m.price!=null&&m.market!=='Anytime Goal'?underPrice(r):null;
  const model=modelFor(p,m.market,m.row?m.row.line:null),fair=m.price!=null?imp(m.price):null;
  const edge=model!=null&&fair!=null?Math.round((model-fair)*1000)/10:null;
  body='<div class="nhl-pp-grid">'
   +kpi('Line',E(m.row?lineTxt(m.market,m.row.line):'—'))
   +kpi(m.market==='Anytime Goal'?'Price (Yes)':'Over price',m.price!=null?am(m.price)+(book?' <small>'+E(book)+'</small>':''):'—')
   +kpi('Implied chance',pct(fair))
   +kpi('Sports Labs model chance',model!=null?pct(model):'—')
   +kpi('Edge',edge==null?'—':(edge>0?'+':'')+edge.toFixed(1)+' pts',edge==null?'':edge>=0?'g':'r')
   +'</div>'
   +'<div class="nhl-pp-meta">'+(r&&m.price!=null?(r.upd?'Price as of '+E(etT(r.upd)):'Posted price')+(r.time?' · game '+E(etT(r.time)):''):'No price posted for this market')+' · books shown by letter · — means no price posted</div>';
 }
 card.innerHTML='<div class="nhl-pp-hd"><h3 style="margin:0">Props &amp; Charts <span class="small m" style="font-weight:500">· posted prices · '+priced+' of '+ms.length+' markets priced</span></h3></div>'+pills+body;
 card.querySelectorAll('[data-nhl-pp]').forEach(b=>{b.onclick=e=>{e.stopPropagation();SEL[p.id]=b.dataset.nhlPp;paint(card,p,feed)}});
}
async function mount(container,id){
 try{
  if(!container)return;
  const host=container.querySelector('.nhl-mu-prof')||container;
  if(host.querySelector('.nhl-pp'))return;
  const hero=host.querySelector('.card.hero');
  if(!hero)return;
  const p=await fetchPlayerSafe(id);
  if(!p)return;
  const card=document.createElement('div');card.className='card nhl-pp';card.innerHTML='<h3 style="margin:0">Props &amp; Charts</h3><div class="small m">Loading posted prices…</div>';
  // Place right after the existing model/price box when it is there, otherwise after the hero. Nothing existing moves.
  // Keep every existing element where it is: go past the Shot Map link and the existing model/price box, then insert.
  let anchor=hero, nx=hero.nextElementSibling;
  while(nx&&(nx.classList.contains('filters')||(nx.classList.contains('card')&&nx.querySelector('.ovb')))){anchor=nx;nx=nx.nextElementSibling}
  if(anchor===hero&&hero.nextElementSibling){}
  anchor.insertAdjacentElement('afterend',card);
  const feed=await load();
  if(!card.isConnected)return;
  paint(card,p,feed);
 }catch(e){console.warn('NHL props preview skipped',e)}
}
async function fetchPlayerSafe(id){
 try{if(typeof fetchPlayerObj==='function')return await fetchPlayerObj(id)}catch(e){}
 return (DD().players||[]).find(x=>String(x.id)===String(id))||null;
}
function css(){
 if(document.getElementById('nhl-pp-css'))return;
 const s=document.createElement('style');s.id='nhl-pp-css';
 s.textContent='.nhl-pp-pills{display:flex;gap:6px;flex-wrap:wrap;margin:8px 0 10px}.nhl-pp .pill.nhl-pp-pill{cursor:pointer;display:inline-flex;align-items:center;gap:5px;min-height:34px;padding:6px 12px;border-radius:999px;font-weight:700;font-size:12px}.nhl-pp .pill.nhl-pp-pill b{font-weight:800}.nhl-pp .pill.nhl-pp-pill.on{background:var(--a);color:#000;border-color:var(--a)}'
  +'.nhl-pp-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:6px}.nhl-pp-k{background:#ffffff0d;border-radius:8px;padding:6px 8px;min-width:0}.nhl-pp-k span{display:block;font-size:10px;color:var(--m);line-height:1.2}.nhl-pp-k b{font-size:14px}.nhl-pp-k b small{font-size:10px;font-weight:600;color:var(--m)}'
  +'.nhl-pp-meta{font-size:10.5px;color:var(--m);margin-top:6px}@media(max-width:600px){.nhl-pp-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}';
 document.head.appendChild(s);
}
css();
window.NHLPopupPrices={mount,bookLetter,marketsFor,_setFeed:d=>{FEED=d}};
// Full player page (#player/ID): add the section after the page renders.
window.addEventListener('hashchange',()=>{const [v,arg]=(location.hash.slice(1)||'').split('/');if(v==='player'&&arg)setTimeout(()=>mount(document.getElementById('app'),arg),0)});
if((location.hash.slice(1)||'').split('/')[0]==='player')window.addEventListener('load',()=>{const arg=location.hash.slice(1).split('/')[1];if(arg)mount(document.getElementById('app'),arg)});
})();
