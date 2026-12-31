'use strict';
const $ = id => document.getElementById(id);
const esc = x => String(x ?? '—').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const num = n => Number.isFinite(n) ? (n>0?'+':'')+n.toFixed(2) : '—';
const pct = (n,unit='%') => Number.isFinite(n) ? '<span class="'+(n>0?'pos':n<0?'neg':'')+'">'+num(n)+unit+'</span>' : '—';
const ratio = (a,b) => b ? (a*100/b).toFixed(1)+'%' : '—';
const card = content => '<section class="card">'+content+'</section>';
const note = t => '<p class="note">'+t+'</p>';
const metrics = items => '<div class="metrics">'+items.map(([name,value,detail])=>'<div class="card metric"><div class="muted">'+name+'</div><strong>'+value+'</strong><small>'+detail+'</small></div>').join('')+'</div>';
const table = (heads,body) => '<div class="scroll"><table><thead><tr>'+heads.map(h=>'<th>'+h+'</th>').join('')+'</tr></thead><tbody>'+body+'</tbody></table></div>';
const tr = cells => '<tr>'+cells.map(c=>'<td>'+c+'</td>').join('')+'</tr>';
const line = (a,b) => '<div class="line"><span>'+a+'</span><b>'+b+'</b></div>';
const pill = s => '<span class="pill '+(s==='新信号'?'fresh':s==='走弱'?'soft':'')+'">'+esc(s)+'</span>';

let daily, study, market='CN', view='watch', selected='', sort='excess5', stage='全部', search='';
const mkt = () => daily?.markets?.[market] ?? (market==='crypto'?study?.crypto?.market:study?.markets?.[market]);
const isCrypto = () => market==='crypto';
const isCurrent = () => Boolean(daily?.markets?.[market]);
function sync(group,active) {
  for(const b of $(group).querySelectorAll('button')) b.setAttribute('aria-pressed',String(b.dataset.value===active));
}
function chart(d,row){
  const vals = [...d.trace,...row.trace], high=Math.max(...vals,1), low=Math.min(...vals,-1);
  const x=i=>38+264*i/20, y=n=>12+125*(high-n)/(high-low);
  const path=series=>series.map((v,i)=>(i?'L':'M')+x(i)+','+y(v)).join(' ');
  const marker=d.dates.indexOf(row.signal);
  const grid=[high,0,low].map(v=>'<path d="M38 '+y(v)+'H304" stroke="var(--rule)"/><text x="33" y="'+(y(v)+3)+'" text-anchor="end">'+v.toFixed(1)+'%</text>').join('');
  return '<div class="legend"><span class="blue">'+esc(row.name)+'</span><span class="dash">'+esc(d.benchmark)+'</span></div>'+
    '<svg class="chart" viewBox="0 0 314 166" role="img" aria-label="过去20个交易日累计涨幅对比"><g font-size="10" fill="var(--muted)">'+grid+
    [0,10,20].map(i=>'<text x="'+x(i)+'" y="157" text-anchor="'+(i===20?'end':i?'middle':'start')+'">'+d.dates[i].slice(5)+'</text>').join('')+'</g>'+
    '<path d="'+path(d.trace)+'" stroke="var(--axis)" stroke-dasharray="4 3" stroke-width="1.5" fill="none"/>'+
    '<path d="'+path(row.trace)+'" stroke="var(--blue)" stroke-width="2.3" stroke-linejoin="round" fill="none"/>'+
    (marker>=0?'<circle cx="'+x(marker)+'" cy="'+y(row.trace[marker])+'" r="4.3" fill="var(--blue)" stroke="var(--paper)" stroke-width="1.5"/>':'')+'</svg>';
}
function renderDetail(d,row){
  const target=$('detail');
  if(!row){target.innerHTML='筛选后没有匹配标的。';return}
  const pos=row.age==null?'未触发':esc(row.signal)+' · '+(row.age?row.age+' 个交易日前':'本交易日');
  const leader=isCurrent()&&market==='CN'?daily.leaders?.find(x=>x.id===row.id):null;
  let extra='';
  if(leader){
    extra='<h3>成分交叉核对</h3>'+note(leader.overlap?'两个页面核对到 '+leader.overlap+' 只同代码成分，以下同时进入中财网 5 日榜。':'本次成分交集未通过核对。');
    extra+=leader.stocks.map(r=>line(esc(r.name)+' · '+esc(r.code),pct(r.ret))).join('');
    if(leader.overlap&&!leader.stocks.length)extra+=note('已核对的成分中没有符合条件的个股。');
  }
  target.innerHTML='<p>最近信号　'+pos+'</p><div class="pair"><div>'+chart(d,row)+
    note('20 日累计涨幅。圆点表示最近一次提示。')+'</div><div>'+
    [1,5,20,60,120].map(n=>line(n+' 日　<span class="small">从 '+d.from[n]+'</span>',pct(row['r'+n]))).join('')+
    line('20 日超额',pct(row.excess20,' 个百分点'))+'</div></div>'+extra;
}
function fillRows(){
  const d=mkt(), rows=d.rows.filter(r=>(stage==='全部'||stage===r.stage)&&(r.name+r.id).toLowerCase().includes(search.toLowerCase()));
  rows.sort((a,b)=>b[sort]-a[sort]||a.rank-b.rank);
  const key={excess5:'5 日超额',r5:'5 日',r20:'20 日',r60:'60 日',r120:'120 日'}[sort];
  const others=['r5','r20','excess5'].filter(k=>k!==sort).slice(0,2);
  const label=k=>({r5:'5 日',r20:'20 日',excess5:'5 日超额'}[k]);
  const val=(r,k)=>pct(r[k],k==='excess5'?'':'%');
  $('list').innerHTML=rows.length?table([market==='CN'?'板块':'行业 ETF','状态',key,...others.map(label),'信号日'],
    rows.map(r=>{
      const open=selected===r.id;
      return '<tr data-id="'+esc(r.id)+'" class="'+(open?'active':'')+'"><td><button aria-expanded="'+open+'">'+esc(r.name)+'</button> <span class="ticker small">'+esc(r.id.split('.')[1])+(r.delta?' · '+(r.delta>0?'↑':'↓')+Math.abs(r.delta):'')+'</span></td><td>'+pill(r.stage)+'</td><td>'+val(r,sort)+'</td><td>'+val(r,others[0])+'</td><td>'+val(r,others[1])+'</td><td>'+esc(r.signal?.slice(5))+'</td></tr>'+
        (open?'<tr class="expanded"><td colspan="6"><div id="detail"></div></td></tr>':'');
    }).join('')):note('没有匹配的结果，可切换到全部或清空搜索。');
  if($('detail'))renderDetail(d,rows.find(r=>r.id===selected));
}
function otherLists(){
  const broad=daily?.broad ?? (daily?.schema===1?{total:daily.total_count,rows:daily.rank_1}:null);
  const stocks=daily?.stock?.['5day'];
  const title=daily?.schema===1?'首版独立快照':'收盘补充榜';
  const block=(!broad||!stocks||market!=='CN')?'':'<details class="card"><summary>'+title+' · '+esc(daily.date)+' · 板块与个股</summary>'+
    note('单日广度用于扩大观察范围，不参与上方多日信号。个股按中财网复权源榜排列，排名保留原始顺序。')+
    '<div class="pair"><div><h3>板块单日榜 · 来源 '+broad.total+' 行</h3>'+table(['板块','当日','上涨广度'],broad.rows.map(r=>tr([esc(r.name),pct(r.r1),pct(r.breadth)])).join(''))+'</div>'+
    '<div><h3>个股 5 日源榜 · '+esc(stocks.from)+' 起</h3>'+table(['股票','源排名','涨幅'],stocks.rows.map(r=>tr([esc(r.name)+' · '+esc(r.code),r.provider_rank,pct(r.ret)])).join(''))+'</div></div></details>';
  const hist=(daily?.history||[]).filter(h=>h.markets?.[market]).reverse();
  const names=Object.fromEntries(mkt().rows.map(r=>[r.id,r.name]));
  const showIds=ids=>ids.map(id=>esc(names[id]||id)).join('、')||'无';
  return block+(hist.length?'<details class="card"><summary>已发布排名记录</summary>'+hist.map(h=>line(esc(h.markets[market].date),showIds(h.markets[market].rank.slice(0,3)))+note('当日触发 '+showIds(h.markets[market].alerts))).join('')+'</details>':'');
}
function watch(){
  const d=mkt();
  if(!d)return '<div class="callout">这一市场暂无通过核对的行情。</div>';
  if(isCrypto())return '<p class="lead">BTC 过去 24 小时涨跌幅为 '+pct(d.btc)+'。下表列出 '+d.count+' 只合约中相对最强的 15 只。</p>'+
    card('<h2>24 小时相对强弱</h2>'+note('BTC 走低时看抗跌，BTC 走高时看谁跑赢。超额单位为百分点，回撤按 5 分钟收盘价计算。')+
    table(['合约','超额','24 小时','区间最大回撤'],d.rows.map(r=>tr(['<b>'+esc(r.symbol)+'</b>',pct(r.excess,''),pct(r.r24),pct(r.dd)])).join('')));
  const recently=d.rows.filter(r=>r.stage==='新信号'), strong=d.rows.filter(r=>r.stage==='持续走强');
  const names=rs=>rs.length?rs.slice(0,4).map(r=>esc(r.name)).join('、')+(rs.length>4?'等 '+rs.length+' 个':''):'暂无';
  return '<p class="lead"><b>近 3 日新信号</b>　'+names(recently)+'<br><b>持续走强</b>　'+names(strong)+'</p>'+
    card('<div class="row"><h2>相对强度榜</h2><select id="sort" aria-label="排序">'+[['excess5','5 日超额'],['r5','5 日涨幅'],['r20','20 日涨幅'],['r60','60 日涨幅'],['r120','120 日涨幅']].map(([key,label])=>'<option value="'+key+'" '+(sort===key?'selected':'')+'>'+label+' ↓</option>').join('')+'</select></div>'+
    note('超额 = 板块涨幅 − '+esc(d.benchmark)+'涨幅，单位为百分点。点击名称查看各周期和起算日。')+
    '<div class="tools">'+['全部','新信号','持续走强','走弱'].map(s=>'<button data-stage="'+s+'" aria-pressed="'+(stage===s)+'">'+s+'</button>').join('')+
    '<input aria-label="搜索名称或代码" type="search" placeholder="名称或代码" id="search" value="'+esc(search)+'"></div><div id="list"></div>')+
    otherLists();
}
function bar(label,val,base){
  const row=(t,n,c)=>'<div class="row"><span>'+t+'</span><b>'+n.toFixed(1)+'%</b></div><div class="track"><i class="'+c+'" style="width:'+n+'%"></i></div>';
  return row(label,val,'')+row('日常覆盖率',base,'normal');
}
function review(){
  if(!study)return '<div class="callout">回测文件暂时不可用。</div>';
  if(isCrypto()){
    const s=study.crypto;
    if(!s)return note('没有足够的历史扫描。');
    return metrics([['强势样本捕获率',ratio(s.hits,s.events),s.hits+' / '+s.events+' 个币次'],['提醒误报占比',ratio(s.false,s.settled),s.false+' / '+s.settled+' 次提醒'],['后续平均涨幅',pct(s.mean),'均隔 '+s.hours+' 小时复查']])+
      card('<h2>抗跌排名能延续吗？</h2>'+note('每次取过去 24 小时跑赢 BTC 最多的前 10%（向下取整）。后续涨幅至少 5%，且跑赢 BTC 至少 5 个百分点，才算强势。捕获率以所有符合条件的币次为分母。')+
      line('随机同规模入选比例',s.baseline+'%')+line('有后续记录的观察窗口',s.windows+' / '+s.decisions)+line('扫描点间最差回撤',pct(s.worst))+
      note('从 '+s.scans+' 次完整扫描中，每隔至少 24 小时取首次记录，在 24 至 30 小时内取下一次可用扫描。缺少复查窗口的 '+(s.decisions-s.windows)+' 次不纳入统计。可复查窗口中另有 '+s.missing+' 个币次缺价，其中入选 '+s.unknown+' 次。未计交易成本、资金费率或滑点。采样稀疏会低估盘中回撤。')+
      note('扫描常由 BTC 下跌触发，窗口可能部分重叠。结果仅描述原跟踪器留存的市场池，不能与股票市场的 10 日指标直接比较。'));
  }
  const s=study.stats[market], f=s.forward['10'];
  const top=metrics([['上涨区间开始前',ratio(s.earlyHits,s.earlyCount),s.earlyHits+' / '+s.earlyCount+' 次'],['达标前有信号',ratio(s.hits,s.events),s.hits+' / '+s.events+' 次 · 中位领先 '+s.lead+' 日'],['提醒误报占比',ratio(s.false,s.settled),s.false+' / '+s.settled+' 次']]);
  const frame='<div class="callout">在这组历史样本中，信号多出现在上涨途中。'+(market==='US'?'美股仅有 '+s.events+' 次达标行情。':'部分板块高度重叠，不能把每次达标视为独立事件。')+'结果不能当作未来命中概率。</div>';
  const compare='<div class="pair">'+card('<h2>能提前看到启动吗？</h2>'+note('达标日记为 T。检查 T−14 至 T−10 收盘是否出现过信号，即 10 日涨幅开始累积之前的 5 次机会。')+
    bar('区间开始前',100*s.earlyHits/s.earlyCount,s.earlyBaseline))+
    card('<h2>上涨过程中能跟上吗？</h2>'+note('检查 T−10 至 T−1 收盘是否已经提示。两项在 T−10 重合，不能相加。同日才提示不算提前。')+
    bar('达标前',100*s.hits/s.events,s.baseline))+'</div>';
  const results=card('<h2>信号之后的表现</h2>'+note('按下一交易日开盘到第 N 日收盘估算，扣除 0.2% 往返成本。回撤取各次信号从入场到每日收盘的最大峰谷跌幅，再列出其中最差的一次。')+
    table(['持有期','样本','平均收益','正收益比例','最差回撤'],Object.entries(s.forward).map(([n,x])=>tr([n+' 日',x.count,pct(x.mean),ratio(x.positive,x.count),pct(x.worst)])).join(''))+
    note('作对照，同一标的池每个可评估交易日都入场，10 日平均收益为 '+pct(s.unconditional10)+'，有信号时为 '+pct(f.mean)+'。这些是逐次统计，并非可交易组合净值。'));
  const evidence=card('<div class="row"><h2>达标记录</h2><div class="tools"><select id="symbol" aria-label="按标的筛选"><option value="">全部标的</option>'+study.markets[market].rows.map(x=>'<option value="'+esc(x.id)+'">'+esc(x.name)+'</option>').join('')+'</select><select id="outcome" aria-label="按命中情况筛选"><option value="all">全部 '+s.events+' 次</option><option value="miss">达标前漏报</option><option value="early">区间前已提示</option></select></div></div>'+
    note('可按标的查看提前提示和漏报。跨年日期保留年份。')+'<div id="events"></div>');
  const extra=market==='CN'?note('排除五个点名案例对应板块后，剩余 '+study.other.size+' 个板块，区间开始前提示 '+study.other.earlyHits+'/'+study.other.earlyCount+' 次，达标前提示 '+study.other.hits+'/'+study.other.events+' 次，提醒误报占比 '+ratio(study.other.false,study.other.settled)+'。'):'';
  const prior=study.prior;
  const check=market==='CN'&&prior?note('用相同规则回放 2025 年 3 月至 12 月，区间开始前提示 '+prior.earlyHits+'/'+prior.events+' 次，达标前提示 '+prior.hits+'/'+prior.events+' 次，提醒误报占比 '+ratio(prior.false,prior.settled)+'。这仍是同一组固定板块。'):'';
  return frame+top+compare+results+card('<h2>怎样计数</h2>'+
    note('在 '+s.size+' 个固定标的中，10 日涨幅首次达到 8% 且跑赢基准至少 5 个百分点记为一次事件。两次事件至少相隔 21 个交易日，需重新跨过门槛。日常覆盖率为同一标的普通交易日期间有信号的比例，按达标次数加权。')+
    note('发出提醒后 10 日内没有新达标事件就记误报。尚未满 10 日的 '+s.pending+' 次不计。按发生日期分别统计事件和提醒，年初事件可能对应上一年的提醒。')+
    note('固定样本由研究时选定，使用当前可取得的历史序列，存在选样和幸存者偏差。历史回放不代表当时已经发过通知，也未验证领先首条新闻。')+extra+check)+evidence;
}
function fillEvents(mode){
 const id=$('symbol').value;
 const fmt=d=>!d?'—':esc(d.startsWith(study.start.slice(0,4))?d.slice(5):d);
 const all=study.stats[market].episodes.filter(e=>!id||e.id===id);
 const rows=all.filter(e=>mode==='all'||(mode==='miss'?!e.signal:e.early));
 const info=id?note('共达标 '+all.length+' 次，区间开始前提示 '+all.filter(e=>e.early).length+' 次，达标前提示 '+all.filter(e=>e.signal).length+' 次。'):'';
 $('events').innerHTML=info+(rows.length?table(['标的','起算日','达标日','10 日涨幅','区间前信号','达标前信号','领先'],rows.map(e=>tr([esc(e.name),fmt(e.base),fmt(e.date),pct(e.r10),fmt(e.early),fmt(e.signal),e.lead?e.lead+' 日':'漏报'])).join('')):note('该条件下没有记录。'));
}
function examples(){
 if(!study)return note('暂无案例数据。');
 const part=(x,kind)=>'<h3>'+kind+' · '+esc(x.name)+'</h3>'+line('提示日期',x.signal?x.signal+' · 提前 '+x.lead+' 日':x.sameDay?'当日才触发':x.full?'未提前触发':'资料不足')+
   (x.signal?line('后续 10 日 / 最大回撤',x.r10==null?'窗口未满或缺日':pct(x.r10)+' / '+pct(x.dd)):'')+(!x.full?note('新股或缺日，观察期不完整。'):'');
 return '<div class="callout">这 5 个案例用于检验具体时间点。已知上涨后选出的个股不能证明当时能从全市场选中它们。行业指数也只能近似反映细分题材。</div>'+
 '<div class="cases">'+study.cases.map(x=>card('<div class="row"><h2>'+esc(x.label)+'</h2><span class="small">'+esc(x.date)+'</span></div>'+
 '<a class="small" href="'+esc(/^https:\/\//.test(x.url)?x.url:'#')+'" target="_blank" rel="noopener">'+esc(x.why)+' ↗</a>'+part(x.proxy,'板块')+(x.stock?part(x.stock,'个股'):'')+
 (x.label==='网络安全'?note('12 月 29 日为集中上涨的对照日，未必是首次报道或本轮首次达标。'):'')+
 (x.label==='电力'?note('仅检验指数强弱，未把国企治理或资产证券化预期认定为涨幅原因。'):'')
 )).join('')+'</div>'+note('每个对照日向前查 10 个交易日，不计对照日自身。收益以信号后的下一交易日开盘为起点，扣除 0.2% 假设成本，未模拟涨停排队或成交量约束。');
}
function render(){
 sync('markets',market);sync('views',view);
 const d=mkt();
 $('context').textContent=view==='examples'?'2026 年 · 板块和个股独立核对':view==='review'?
  (isCrypto()&&study?.crypto?study.crypto.start+' 至 '+study.crypto.market.date.slice(0,10)+' · 历史扫描复核':(study?study.start+' 至 '+study.end+' · 历史回放':'回测不可用')):
  d?((isCurrent()?'收盘快照':'历史样本')+' · '+d.date+(isCrypto()?' UTC · 非实时':(' · '+d.rows.length+(market==='CN'?' 个固定板块':' 只行业 ETF')+' · 基准 '+d.benchmark))):'数据暂不可用';
 $('root').innerHTML=view==='examples'?examples():view==='review'?review():watch();
 if($('list'))fillRows();
 if($('events'))fillEvents('all');
}
function resetList(){stage='全部';search='';sort='excess5';selected=''}
$('markets').onclick=e=>{
 const b=e.target.closest('button');if(!b)return;market=b.dataset.value;if(view==='examples'&&market!=='CN')view='watch';resetList();render();
};
$('views').onclick=e=>{
 const b=e.target.closest('button');if(!b)return;view=b.dataset.value;if(view==='examples'){market='CN';resetList()}render();
};
$('root').onclick=e=>{
 const b=e.target.closest('button'),row=e.target.closest('tr[data-id]');
 if(row){
   const id=row.dataset.id;selected=selected===id?'':id;fillRows();
   $('list').querySelector('[data-id="'+CSS.escape(id)+'"] button').focus({preventScroll:true});
   return;
 }
 if(b?.dataset.stage){stage=b.dataset.stage;selected='';render()}
 if(b?.dataset.action){view=b.dataset.action;render()}
};
$('root').onchange=e=>{
 if(e.target.id==='sort'){sort=e.target.value;selected='';fillRows()}
 if(['outcome','symbol'].includes(e.target.id))fillEvents($('outcome').value);
};
$('root').oninput=e=>{if(e.target.id==='search'){search=e.target.value.trim();fillRows()}};
async function load(path){
 const r=await fetch('./assets/data/'+path+'.json',{cache:'no-store'});
 if(!r.ok)throw Error('load failed');return r.json();
}
async function init(){
 const [a,b]=await Promise.allSettled([load('market-radar'),load('radar-study')]);
 if(a.value?.schema===1||a.value?.schema===2&&a.value.version==='rs-1')daily=a.value;
 if(b.value?.version==='rs-1')study=b.value;
 if(!daily||!study){$('failure').hidden=false;$('failure').textContent=!daily?'每日快照不可用，只展示可核对的历史研究。':'历史回测文件不可用。'}
 render();
}
init().catch(()=>{$('failure').hidden=false;$('failure').textContent='无法核对数据格式，已停止展示。';$('root').replaceChildren()});
