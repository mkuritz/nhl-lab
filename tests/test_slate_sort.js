// Sort helpers mirrored from index.html: descending numeric, nulls last, finite only.
function amImp(o){if(o==null||!isFinite(+o)||+o===0)return null;o=+o;return o<0?(-o)/(-o+100):100/(o+100)}
function cmpDesc(av,bv){const na=av==null||av===""||!isFinite(+av),nb=bv==null||bv===""||!isFinite(+bv);if(na&&nb)return 0;if(na)return 1;if(nb)return -1;return(+bv)-(+av)}
function mine(r,k){return k==='pG'?(r.pGm??r.pG):r[k]}
function xgOf(r,k){const v=k==='p3S'?r.xs:r.flurry_xg;return v==null||v===""||!isFinite(+v)?null:+v}
function edgeOf(r,k){const m=r._book,o=mine(r,k);if(!m||m.fair==null||o==null||!isFinite(+m.fair)||!isFinite(+o))return null;return+o-+m.fair}
function sorter(smode,k){return(a,b)=>smode==='edge'?(cmpDesc(edgeOf(a,k),edgeOf(b,k))||cmpDesc(mine(a,k),mine(b,k))):smode==='xg'?(cmpDesc(xgOf(a,k),xgOf(b,k))||cmpDesc(mine(a,k),mine(b,k))):(cmpDesc(mine(a,k),mine(b,k))||cmpDesc(xgOf(a,k),xgOf(b,k)))}

let failed=0;
function eq(name,a,b){const ok=JSON.stringify(a)===JSON.stringify(b);if(!ok){failed++;console.error('FAIL',name,a,'!=',b)}else console.log('ok',name)}
function almost(name,a,b){const ok=Math.abs(a-b)<1e-9;if(!ok){failed++;console.error('FAIL',name,a,'!=',b)}else console.log('ok',name)}

almost('amImp -110', amImp(-110), 110/210);
almost('amImp +150', amImp(150), 100/250);
eq('amImp null', amImp(null), null);
eq('amImp zero', amImp(0), null);
eq('amImp string junk', amImp('abc'), null);

eq('cmp null last vs number', [1,2].find(()=>cmpDesc(null,0.5)>0) && cmpDesc(null,0.5)>0, true);
eq('nulls last descending', ['a','b','c'].map((id,i)=>({id,v:[0.2,null,0.5][i]})).sort((a,b)=>cmpDesc(a.v,b.v)).map(x=>x.id), ['c','a','b']);
eq('string numbers coerced', ['a','b'].map((id,i)=>({id,v:['0.4','0.7'][i]})).sort((a,b)=>cmpDesc(a.v,b.v)).map(x=>x.id), ['b','a']);
eq('NaN treated as null (last)', ['a','b'].map((id,i)=>({id,v:[NaN,0.1][i]})).sort((a,b)=>cmpDesc(a.v,b.v)).map(x=>x.id), ['b','a']);

const rows=[
  {name:'HighP', pG:0.5, flurry_xg:0.40, xs:2.0, _book:{fair:0.48}},
  {name:'HighEdge', pG:0.30, flurry_xg:0.22, xs:1.5, _book:{fair:0.10}},
  {name:'NoBook', pG:0.45, flurry_xg:0.70, xs:4.0, _book:null},
  {name:'HighXG', pG:0.20, flurry_xg:0.80, xs:3.9, _book:{fair:0.25}},
  {name:'StrEdge', pG:'0.33', flurry_xg:'0.21', xs:'1.4', _book:{fair:'0.11'}},
];
eq('prob sort', rows.slice().sort(sorter('prob','pG')).map(r=>r.name), ['HighP','NoBook','StrEdge','HighEdge','HighXG']);
eq('edge sort nulls last', rows.slice().sort(sorter('edge','pG')).map(r=>r.name), ['StrEdge','HighEdge','HighP','HighXG','NoBook']);
eq('xg sort uses flurry_xg', rows.slice().sort(sorter('xg','pG')).map(r=>r.name), ['HighXG','NoBook','HighP','HighEdge','StrEdge']);
eq('xg shots uses xs', rows.slice().sort(sorter('xg','p3S')).map(r=>r.name), ['NoBook','HighXG','HighP','HighEdge','StrEdge']);

// zero xG is a real value and should sort ahead of null, not be collapsed with ||0
const z=[{name:'zero',flurry_xg:0,pG:0.1},{name:'missing',flurry_xg:null,pG:0.9},{name:'pos',flurry_xg:0.2,pG:0.2}];
eq('zero xG not treated as missing', z.slice().sort(sorter('xg','pG')).map(r=>r.name), ['pos','zero','missing']);

if(failed){console.error(failed,'failed');process.exit(1)}
console.log('all passed');
