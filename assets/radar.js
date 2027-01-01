'use strict';
const $ = id => document.getElementById(id);
const esc = x => String(x ?? '—').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const number = x => Number.isFinite(x) ? x.toFixed(2) : '—';
const percent = x => Number.isFinite(x)
  ? '<span class="'+(x>0?'pos':x<0?'neg':'')+'">'+(x>0?'+':'')+number(x)+'%</span>' : '—';
const delta = x => !Number.isInteger(x) ? '—' : x>0 ? '↑ '+x : x<0 ? '↓ '+(-x) : '持平';
const note = t => '<p class="note">'+t+'</p>';
const title = s => ({'持续强势':'持续走强'})[s] || s;
const row = values => '<tr>'+values.map(v=>'<td>'+v+'</td>').join('')+'</tr>';
function table(headings, body) {
  return '<div class="scroll"><table><thead><tr>'+headings.map(h=>'<th scope="col">'+h+'</th>').join('')+
    '</tr></thead><tbody>'+body+'</tbody></table></div>';
}
function selectMarket(key) {
  const buttons = [...document.querySelectorAll('#radar [data-market]')];
  const selected = buttons.find(b => b.dataset.market === key) || buttons[0];
  for (const b of buttons) {
    b.setAttribute('aria-pressed', String(b === selected));
    $(b.getAttribute('aria-controls')).hidden = b !== selected;
  }
}
for (const b of document.querySelectorAll('#radar [data-market]')) {
  b.onclick = () => {
    selectMarket(b.dataset.market);
    history.replaceState(null, '', '#'+b.dataset.market);
  };
}
function fromHash() { selectMarket(location.hash.slice(1).replace(/^replay-/i,'').toUpperCase()); }
window.addEventListener('hashchange', fromHash);
fromHash();

// Keep the evidence ranking's close date separate from the current narrative.
let snapshotDate = null, currentCloseDate = null;
function updateCloseLabel() {
  const asof=$('asof');
  if(!snapshotDate) { asof.textContent=''; return; }
  const behind=currentCloseDate && currentCloseDate>snapshotDate;
  asof.textContent=' · '+snapshotDate+' 收盘'+
    (behind?'（主线 '+currentCloseDate+' 收盘；榜单待更新）':'');
}
document.addEventListener('radar-judgment',event=>{
  const root=event.target;
  if(root?.dataset?.current!=='CN')return;
  const r=event.detail, asOf=r?.asOf;
  // Only an explicitly validated closing observation is a reference close.
  // An intraday timestamp, invalid record or failed fetch is not a missing close.
  const day=typeof asOf==='string'&&/^20\d\d-\d\d-\d\dT15:00:00\+08:00$/.test(asOf)?asOf.slice(0,10):null;
  const date=day?new Date(day+'T07:00:00Z'):null;
  currentCloseDate=['verified','stale'].includes(root.dataset.state)&&r?.status==='verified'&&
    date&&Number.isFinite(+date)&&date.toISOString().slice(0,10)===day&&
    ![0,6].includes(date.getUTCDay())?day:null;
  updateCloseLabel();
});

function snapshotTime(data) {
  const close = Date.parse(data.date+'T15:00:00+08:00');
  const checked = Date.parse(data.checked_at);
  const now = Date.now();
  // Dot writes Shanghai time with a numeric offset, including for next-morning checks.
  if (!/^20\d\d-\d\d-\d\d$/.test(data.date) || !Number.isFinite(close) ||
      new Date(close).toISOString().slice(0,10) !== data.date ||
      [0,6].includes(new Date(close).getUTCDay()) ||
      !/^20\d\d-\d\d-\d\dT\d\d:\d\d:\d\d\+08:00$/.test(data.checked_at) ||
      !Number.isFinite(checked) || checked < close || checked > now ||
      new Date(checked+8*3600000).toISOString().slice(0,19) !== data.checked_at.slice(0,19)) {
    throw Error('Invalid session or observation');
  }
  const age = Math.floor((now - close)/86400000);
  return data.date+' 上海收盘 · '+data.checked_at.slice(5,16).replace('T',' ')+' 核对（北京时间）'+
    (age >= 3 ? ' · 快照距今 '+age+' 天' : '');
}
function detail(r, data) {
  const leader=data.leaders?.find(t=>t.id===r.id);
  const strength=Number.isFinite(r.breadth)?r.breadth.toFixed(1)+'%':'—';
  const stocks=leader?.stocks?.length?note('当日领涨　'+leader.stocks.map(s=>esc(s.name)+' '+percent(s.r1)).join('　')):'';
  const source=/^\/concept\/[A-Za-z0-9%_.-]+\/$/.test(r.id)
    ? '　<a href="https://www.tetegu.cn'+esc(r.id)+'" target="_blank" rel="noopener">查看来源 ↗</a>':'';
  return '<tr class="expanded"><td colspan="7"><div id="detail">'+
    '综合第 '+r.rank+' 名　当日 '+percent(r.r1)+'　近 5 日 '+percent(r.r5)+'　近 20 日 '+percent(r.r20)+
    note('上涨广度 '+strength+'　上涨 '+esc(r.up)+' 家，下跌 '+esc(r.down)+' 家'+source)+stocks+
    '</div></td></tr>';
}
function archive(data) {
  const stocks=data.stock?.['5day'];
  let result='';
  if(stocks?.rows?.length && stocks.to===data.date) {
    result+='<details class="card"><summary>个股 5 日榜</summary>'+note(esc(stocks.from)+' 至 '+esc(stocks.to)+' · 中财网复权涨幅，保留来源名次')+
      table(['个股','源排名','涨幅'],stocks.rows.map(r=>row([esc(r.name)+' · '+esc(r.code),esc(r.provider_rank),percent(r.ret)])).join(''))+'</details>';
  }
  if(data.history?.length>1) {
    result+='<details class="card"><summary>历次板块排名</summary>'+data.history.slice().reverse().map(h=>
      note(esc(h.date)+'　'+h.top.slice(0,5).map(r=>esc(r.name)).join('、'))).join('')+'</details>';
  }
  return result;
}
function render(data) {
  const keys=['top','emerging','rank_1','rank_5','rank_20'];
  const context=snapshotTime(data);
  if(data.schema!==1 || !Number.isInteger(data.scored_count) || data.scored_count<1 ||
      keys.some(k=>!Array.isArray(data[k])) || !data.top.length)throw Error('Invalid snapshot');
  const byId=new Map();
  for(const key of keys) for(const r of data[key]){
    if(typeof r.id!=='string' || !r.id || typeof r.name!=='string' || !r.name.trim() ||
       !Number.isInteger(r.rank) || r.rank<1 || r.rank>data.scored_count || !Number.isFinite(r.score))
      throw Error('Invalid row');
    if(!r.style && !byId.has(r.id))byId.set(r.id,r);
  }
  const all=[...byId.values()].sort((a,b)=>a.rank-b.rank);
  if(!all.length || all.length>data.scored_count)throw Error('Invalid coverage');
  const hasChanges=all.some(r=>Number.isInteger(r.rank_delta));
  const stages=['全部','新启动观察','持续走强','高位分化'];
  const controls=stages.map((s,i)=>'<button type="button" data-stage="'+s+'" aria-pressed="'+(i===0)+'">'+s+'</button>').join('');
  $('root').innerHTML=note(esc(context))+note('当日有 '+data.scored_count+' 个可评分板块，合并公开榜单后展示 '+all.length+
    ' 个。'+(hasChanges?'':'暂无可比的上次排名。'))+
    '<section class="card"><div class="row"><h2>相对强度榜</h2><select aria-label="排序" id="sort">'+
    '<option value="score">综合强度 ↓</option><option value="rank_delta"'+(hasChanges?'':' disabled')+'>名次提升 ↓</option>'+
    '<option value="r1">当日涨幅 ↓</option><option value="r5">近 5 日 ↓</option><option value="r20">近 20 日 ↓</option></select></div>'+
    note('点开名称查看详情。板块近 5 日、20 日可能缺少交易日，仅供筛查。')+
    '<div class="tools">'+controls+'<input type="search" id="search" placeholder="搜索本表板块" aria-label="搜索本表板块"></div>'+
    '<div id="list"></div></section>'+archive(data);
  let filter='全部', open=null;
  function fill() {
    const q=$('search').value.trim().toLowerCase(), k=$('sort').value;
    const visible=all.filter(r=>(filter==='全部'||title(r.stage)===filter)&&r.name.toLowerCase().includes(q));
    const val=r=>Number.isFinite(r[k])?r[k]:-Infinity;
    visible.sort((a,b)=>val(b)-val(a)||a.rank-b.rank);
    const field={score:'强度',rank_delta:'变化',r1:'当日',r5:'近 5 日',r20:'近 20 日'};
    const fields=[k,...Object.keys(field).filter(f=>f!==k)];
    const value=(r,f)=>f==='score'?number(r.score):f==='rank_delta'?delta(r.rank_delta):percent(r[f]);
    const body=visible.map((r,i)=>{
      const expanded=open===r.id;
      return '<tr data-id="'+i+'" class="'+(expanded?'active':'')+'"><td><button aria-expanded="'+expanded+'">'+esc(r.name)+'</button></td>'+
        '<td><span class="pill '+(r.stage==='新启动观察'?'fresh':'')+'">'+esc(title(r.stage))+'</span></td>'+
        fields.map(f=>'<td data-col="'+f+'">'+value(r,f)+'</td>').join('')+'</tr>'+(expanded?detail(r,data):'');
    }).join('');
    $('list').innerHTML=body?table(['板块','状态',...fields.map(f=>field[f])],body):note('当前条件下没有匹配板块。');
    $('list').onclick=e=>{
      const tr=e.target.closest('tr[data-id]');
      if(!tr)return;
      const i=tr.dataset.id;
      open=open===visible[i].id?null:visible[i].id;
      fill();
      $('list').querySelector('[data-id="'+i+'"] button').focus({preventScroll:true});
    };
  }
  for(const b of document.querySelectorAll('[data-stage]'))b.onclick=()=>{
    filter=b.dataset.stage;open=null;
    for(const t of document.querySelectorAll('[data-stage]'))t.setAttribute('aria-pressed',String(t===b));
    fill();
  };
  $('sort').onchange=$('search').oninput=()=>{open=null;fill()};
  fill();
  snapshotDate=data.date;
  updateCloseLabel();
  $('context').hidden=true;
  $('evidence').hidden=false;
}
async function init() {
  const response=await fetch('./assets/data/market-radar.json',{cache:'no-store'});
  if(!response.ok)throw Error('Unavailable');
  render(await response.json());
}
init().catch(()=>{
  snapshotDate=null;
  updateCloseLabel();
  $('context').textContent='暂时无法核对收盘快照，请稍后重试。';
  $('context').hidden=false;
  $('evidence').hidden=true;
  $('root').replaceChildren();
});
