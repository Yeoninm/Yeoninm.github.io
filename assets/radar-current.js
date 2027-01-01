// Independent public assessments. Neither a V1 ranking nor a replay can set a live leader.
(() => {
  'use strict';
  const clocks={CN:['Asia/Shanghai','北京时间'],US:['America/New_York','纽约时间'],CRYPTO:['UTC','UTC']};
  const stages=new Set(['启动','增强','延续','高位延续','分化','接力','退潮','结束']);
  const hosts=new Set(`github.com finance.eastmoney.com www.cls.cn www.stcn.com www.yicai.com
web.ifzq.gtimg.cn qt.gtimg.cn disc.static.szse.cn static.cninfo.com.cn www.cninfo.com.cn
star.sse.com.cn www.sse.com.cn www.szse.cn www.csindex.com.cn www.ssga.com
www.whitehouse.gov www.sec.gov www.nyse.com www.nasdaq.com stockanalysis.com www.reuters.com
data-api.binance.vision api.binance.com api.gateio.ws www.coindesk.com starknet.io forum.zcashcommunity.com`.split(/\s+/));
  const internal=/合成分组|测试分组|模拟时钟|模拟分组|随机价格|虚构主题|内部回归|测试数据|测试主题|测试主线|模拟行情|(?:^|[^a-z])(?:fixture|synthetic|simulation|simulated|mock|test|demo|dummy|debug|fake|sandbox|example|replay|shadow|asset\d+)(?![a-z])|[\x00-\x1f\u200b-\u200f\u202a-\u202e\ufeff]/i;
  const clean=x=>typeof x==='string'&&!internal.test(x.normalize('NFKC'));
  const words=x=>clean(x)&&x.trim()===x&&x.length>0&&x.length<=180;
  const shape=(obj,keys)=>obj&&typeof obj==='object'&&!Array.isArray(obj)&&
    Object.keys(obj).sort().join(' ')===keys.split(' ').sort().join(' ');
  function url(value) {
    try {
      if(typeof value!=='string'||/[\\\s]/.test(value)||!clean(decodeURIComponent(value)))return false;
      const u=new URL(value);
      if(!hosts.has(u.hostname)||!value.startsWith('https://'+u.hostname+'/')||u.pathname.length<2)return false;
      return u.hostname!=='github.com'||/^https:\/\/github\.com\/Yeoninm\/Yeoninm\.github\.io\/(?:commit\/[a-f0-9]{40}|issues\/[1-5]#issuecomment-\d+)$/.test(value);
    } catch {return false}
  }
  const link=(u,title)=>'<a href="'+esc(u)+'">'+esc(title)+'</a>';
  function wallTime(date,market){
    const parts=new Intl.DateTimeFormat('en-GB',{timeZone:clocks[market][0],hourCycle:'h23',
      year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit'}).formatToParts(date);
    const p=Object.fromEntries(parts.map(x=>[x.type,x.value]));
    return p.year+'-'+p.month+'-'+p.day+'T'+p.hour+':'+p.minute+':'+p.second;
  }
  const clock=(value,market)=>{
    if(typeof value!=='string'||!/^20\d\d-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d\d:\d\d$/.test(value))return false;
    const date=new Date(value);
    return Number.isFinite(+date)&&wallTime(date,market)===value.slice(0,19);
  };
  const date=d=>d.slice(5,10).replace('-','/');
  const time=d=>d.slice(0,16).replace('T',' ');
  const validDay=d=>typeof d==='string'&&/^20\d\d-\d\d-\d\d$/.test(d)&&
    Number.isFinite(Date.parse(d))&&new Date(d).toISOString().slice(0,10)===d;
  // The parity test compares every session with radar_core.sessions and US early closes.
  const closed={
    CN:{
      2025:'0101 0128-0204 0404 0501-0505 0602 1001-1008',
      2026:'0101-0103 0215-0223 0404-0406 0501-0505 0619-0621 0925-0927 1001-1007',
      2027:'0101-0103 0205-0213 0403-0405 0501-0505 0609 0915 1001-1007'
    },
    US:{
      2025:'0101 0109 0120 0217 0418 0526 0619 0704 0901 1127 1225',
      2026:'0101 0119 0216 0403 0525 0619 0703 0907 1126 1225',
      2027:'0101 0118 0215 0326 0531 0618 0705 0906 1125 1224'
    }
  };
  const early=new Set('2025-07-03 2025-11-28 2025-12-24 2026-11-27 2026-12-24 2027-11-26'.split(' '));
  const sessions={};
  const dayMs=86400000;
  function calendar(key) {
    if(sessions[key])return sessions[key];
    const days=new Map();
    for(const [year,exceptions] of Object.entries(closed[key])){
      const ranges=exceptions.split(' ').map(x=>x.split('-'));
      for(let t=Date.parse(year+'-01-01');t<=Date.parse(year+'-12-31');t+=dayMs){
        const d=new Date(t),iso=d.toISOString().slice(0,10),md=iso.slice(5).replace('-','');
        if(![0,6].includes(d.getUTCDay())&&!ranges.some(x=>x[0]<=md&&md<=x.at(-1)))days.set(iso,days.size);
      }
    }
    return sessions[key]=days;
  }
  function session(key,d) {
    if(!validDay(d))return undefined;
    return key==='CRYPTO'?Date.parse(d)/dayMs:calendar(key).get(d);
  }
  function closeTime(key,d,grace=0){
    const hour=key==='CN'?15:early.has(d)?13:16;
    return d+'T'+(hour+grace)+':00:00';
  }
  // Compare validated market-local wall times, including across New York DST changes.
  function validInterval(key,r){
    const d=r.asOf.slice(0,10),asOf=r.asOf.slice(0,19),expiry=r.validUntil.slice(0,19);
    if(key==='CRYPTO')return Date.parse(r.validUntil)<=Date.parse(d)+dayMs;
    if(session(key,d)===undefined||asOf>closeTime(key,d))return false;
    for(let n=0;n<15;n++){
      const next=new Date(Date.parse(d)+n*dayMs).toISOString().slice(0,10);
      if(session(key,next)===undefined)continue;
      const end=closeTime(key,next);
      if(end<=asOf)continue;
      return expiry<=closeTime(key,next,key==='US'?1:0);
    }
    return false;
  }
  function validSpan(key,s,r){
    const start=session(key,s.burst),first=session(key,s.first.slice(0,10)),now=session(key,r.asOf.slice(0,10));
    return [start,first,now].every(Number.isInteger)&&start<=now&&first<=now&&
      s.days===now-start+1&&s.lag===first-start;
  }
  function windowEnd(key,day){
    if(key!=='CRYPTO')return closeTime(key,day);
    return new Date(Date.parse(day)+dayMs).toISOString().slice(0,19);
  }
  function validReviewDates(key,v,r){
    const days=v.window;
    return Array.isArray(days)&&days.length===5&&
      days.every((d,i)=>session(key,d)!==undefined&&d>(i?days[i-1]:v.at.slice(0,10)))&&
      windowEnd(key,days.at(-1))>r.issuedAt.slice(0,19);
  }
  function expiredReview(key,v,now=new Date()){
    return wallTime(now,key)>=windowEnd(key,v.window.at(-1));
  }
  function validCore(s,r,key) {
    const reps=s.representatives,v=s.review;
    return shape(s,'id name why link stage burst first days lag record alertedAt review representatives')&&
      stages.has(s.stage)&&clock(s.first,key)&&Date.parse(s.first)<=Date.parse(r.asOf)&&url(s.record)&&
      validSpan(key,s,r)&&s.alertedAt===null&&
      Array.isArray(reps)&&[2,3].includes(reps.length)&&new Set(reps.map(x=>x.name)).size===reps.length&&
      reps.every(x=>shape(x,'name link role')&&words(x.name)&&url(x.link)&&['资金龙头','产业核心'].includes(x.role))&&
      new Set(reps.map(x=>x.role)).size===2&&
      (v===null||(shape(v,'at method outlook window source result')&&clock(v.at,key)&&Date.parse(v.at)<=Date.parse(r.issuedAt)&&words(v.method)&&words(v.outlook)&&
        validReviewDates(key,v,r)&&v.result===null&&url(v.source)));
  }

  // Frozen releases only. Do not derive these digests from the incoming feed.
  const reviewed={"CN":["b98945906093e67573698b43a1faa89ac3180dfa37fc5d8b549620b19e4eb681"],"US":["3e729d8dfc6ac5dfb1dd88692ae1bb5d9cedc63e4cbbecd6f8a6116c351846bd","a6fba603ac604eab07b066fbf4219ff131dd8dad17ec61f4e3ccd6a4561e86a1"],"CRYPTO":["dd8562030a39dd019fda05c92a5b23331c604ff72c868be6e50c54327e1c0f0a","a09972310dabdcbcc5ffc55c14f38e89fde6f97350cff4920b2d600539309822"]};
  function canonical(v){
    if(Array.isArray(v))return '['+v.map(canonical).join(',')+']';
    if(v!==null&&typeof v==='object')
      return '{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}';
    return JSON.stringify(v);
  }
  function binding(key,hex,prior){
    if(!reviewed[key].includes(hex)||(!prior&&reviewed[key].at(-1)!==hex))
      throw Error('unreviewed version');
  }
  function check(doc,key,prior=true) {
    const parsed=validate(doc,key);
    binding(key,require('node:crypto').createHash('sha256').update(canonical(doc),'utf8').digest('hex'),prior);
    return parsed;
  }
  async function trusted(doc,key,prior=false) {
    const parsed=validate(doc,key);
    const data=new TextEncoder().encode(canonical(doc));
    const digest=new Uint8Array(await globalThis.crypto.subtle.digest('SHA-256',data));
    binding(key,Array.from(digest,b=>b.toString(16).padStart(2,'0')).join(''),prior);
    return parsed;
  }

  function validate(doc,key) {
    if(!shape(doc,'schema market zone records')||!Object.hasOwn(clocks,key)||doc.schema!=='radar.current/1'||doc.market!==key||doc.zone!==clocks[key][0]||
       !Array.isArray(doc.records)||!doc.records.length)throw Error('wrong market');
    let prev=null;
    const seen=new Map();
    for(const r of doc.records){
      if(!shape(r,'asOf issuedAt validUntil method status context source change core watch')||r.status!=='verified'||![r.asOf,r.issuedAt,r.validUntil].every(x=>clock(x,key))||
         Date.parse(r.asOf)>Date.parse(r.issuedAt)||Date.parse(r.issuedAt)>Date.now()||
         Date.parse(r.validUntil)<=Date.parse(r.issuedAt)||!validInterval(key,r)||!words(r.context)||!url(r.source)||
         !Array.isArray(r.core)||!Array.isArray(r.watch)||r.core.length>3||r.watch.length>2||
         (prev&&(Date.parse(r.issuedAt)<=Date.parse(prev.issuedAt)||Date.parse(r.asOf)<=Date.parse(prev.asOf))))
        throw Error('bad or out-of-order observation');
      if(r.method==='archive/1'&&!prev&&!r.core.length&&!r.watch.length&&r.change===null&&r.source.startsWith('https://github.com/Yeoninm/Yeoninm.github.io/commit/')){prev=r;continue}
      const all=[...r.core,...r.watch],delta=r.change;
      if(r.method!=='manual/1'||new Set(all.map(x=>x.id)).size!==all.length||
         new Set(all.map(x=>x.name)).size!==all.length||
         all.some(x=>!words(x.id)||x.id.length>48||!x.id.startsWith(key.toLowerCase()+'-')||
           !/^[a-z]+-[a-z][a-z0-9]*(?:-[a-z0-9]+)*$/.test(x.id)||!words(x.name)||!words(x.why)||!url(x.link))||
         r.watch.some(x=>!shape(x,'id name why link'))||
         r.core.some(s=>!validCore(s,r,key))||
         (delta!==null&&(!shape(delta,'from type fact link')||!prev||delta.from!==prev.issuedAt||!stages.has(delta.type)||!words(delta.fact)||!url(delta.link))))
        throw Error('invalid evidence');
      for(const s of r.core) {
        const wave=s.id+'/'+s.burst;
        if(seen.has(wave)&&seen.get(wave)!==s.first)throw Error('first record changed');
        seen.set(wave,s.first);
      }
      prev=r;
    }
    if(prev.method!=='manual/1')throw Error('no current record');
    return {row:prev,previous:doc.records.at(-2)};
  }

  // Node runs the same validation as the public renderer, without a DOM or a network request.
  if(typeof document==='undefined'&&typeof module!=='undefined'){module.exports={check,calendar,closeTime,validInterval,validSpan,validReviewDates,expiredReview};return}

  function leader(s,r,key,changeLine='') {
    const unit=key==='CRYPTO'?' 个 UTC 日':' 个交易日',v=s.review;
    const lag=s.lag===0?'同日':(s.lag>0?'晚 ':'早 ')+Math.abs(s.lag)+unit;
    const roles=['产业核心','资金龙头'].map(role=>'<span>'+role+'　'+
      s.representatives.filter(x=>x.role===role).map(x=>link(x.link,x.name)).join('、')+'</span>').join('');
    const exit=({结束:'本轮已结束',退潮:'已进入退潮阶段',分化:'已出现分化，撤退尚未确认'})[s.stage]||'本次记录未确认撤退';
    const past=v&&expiredReview(key,v);
    const windowText=past?'已结束':v?date(v.window[0])+' – '+date(v.window.at(-1)):'待核实';
    return `<article class="judgment" data-story="${s.id}">
      <h3>${esc(s.name)} <span class="phase">${esc(s.stage)}</span></h3>
      <p class="difference">${esc(r.core[0]===s&&r.change?r.change.fact:s.why)}</p>
      <dl class="life">
        <div><dt>首次记录</dt><dd>${date(s.first)} <small>${lag}</small></dd></div>
        <div><dt>本轮爆发</dt><dd>${date(s.burst)}</dd></div>
        <div><dt>已持续${Date.parse(r.asOf)<Date.parse(r.validUntil)&&r.asOf.slice(0,10)===r.validUntil.slice(0,10)?'（含盘中）':''}</dt>
          <dd>第 ${s.days}${unit}</dd></div>
        <div><dt>复核窗口</dt><dd>${windowText}</dd></div>
      </dl>
      <p class="exit"><b>撤退判断</b>　${exit}</p>
      <p class="roles">${roles}</p>
      <details class="method proof"><summary>查看依据与时间${key==='CN'?'、价格走势':''}</summary>
        ${changeLine}
        <p class="why">${esc(s.why)} ${link(s.link,'依据')}</p>
        <div class="current-curve"></div>
        <p>${link(s.record,time(s.first)+' 首次人工记录')}，与本轮爆发相比${lag}。首次候选、回放发现待核，未核实实际送达。</p>
        <p>${link(r.source,r.context)}</p>
        <p class="issued muted">判断生成于 ${time(r.issuedAt)} ${clocks[key][1]} · 人工核对</p>
        ${v?`<p>${link(v.source,v.method+' · '+time(v.at))}。${past?'历史复核窗口已结束。':'主观判断为“'+esc(v.outlook)+'”。复核窗口仅表示下次观察时段，剩余时间尚未验证。'}</p>`:''}
      </details>
    </article>`;
  }

  function render(root,key,result,held) {
    const {row:r,previous:prev}=result,stale=Date.now()>=Date.parse(r.validUntil);
    const tag=held?'读取失败，保留上次有效判断':stale?'待更新 · 上次有效判断':'人工观察';
    const change=r.change;
    const sameDay=r.asOf.slice(0,10)===new Intl.DateTimeFormat('sv-SE',{timeZone:clocks[key][0]}).format(new Date());
    const heading=stale||held?'上次变化':sameDay?'今天变化':'当日变化';
    const comparison=change?`<p class="difference"><b>${heading}</b>　${link(change.link,change.type)} · ${esc(change.fact)}</p>`:'';
    const first=r.core.length?leader(r.core[0],r,key,comparison):`<h3>暂无确认主线</h3>${comparison}<p>${link(r.source,r.context)}</p>`;
    const earlier=prev?`<details class="method prior"><summary>上次观察 · ${time(prev.asOf)}</summary>
      <p>${link(prev.source,prev.context)}</p><p class="muted">输出于 ${time(prev.issuedAt)} ${clocks[key][1]}</p></details>`:'';
    root.innerHTML=`<p class="muted stamp">截至 ${time(r.asOf)} ${clocks[key][1]} · ${tag}</p>
      ${first}${r.core.slice(1).map(s=>leader(s,r,key)).join('')}
      ${r.watch.length?`<details class="watch method"><summary>早期观察</summary>${r.watch.map(s=>`<p>${link(s.link,s.name)}　${esc(s.why)}</p>`).join('')}</details>`:''}
      ${earlier}`;
    root.dataset.state=held?'held':stale?'stale':'verified';
    root.dispatchEvent(new CustomEvent('radar-judgment',{bubbles:true,detail:r}));
  }

  async function load(root) {
    const key=root.dataset.current,storageKey='radar.current/1/'+key;
    let previous;
    try {previous=await trusted(JSON.parse(localStorage.getItem(storageKey)),key,true)} catch {}
    try {
      const res=await fetch('./assets/data/radar-current-'+key.toLowerCase()+'.json',{cache:'no-cache',signal:AbortSignal.timeout(12000)});
      if(!res.ok)throw Error('unavailable');
      const doc=await res.json(),current=await trusted(doc,key);
      if(previous&&(Date.parse(current.row.asOf)<Date.parse(previous.row.asOf)||
         Date.parse(current.row.issuedAt)<Date.parse(previous.row.issuedAt)))throw Error('older than saved record');
      render(root,key,current,false);
      try {localStorage.setItem(storageKey,JSON.stringify(doc))} catch {}
      return;
    } catch {
      if(previous)render(root,key,previous,true);
      else root.innerHTML='<p class="muted">当前判断暂时无法核对。</p>';
      const retry=document.createElement('button');
      retry.type='button';
      retry.textContent='重新读取';
      retry.onclick=()=>{retry.disabled=true;load(root)};
      root.append(retry);
    }
  }
  document.querySelectorAll('#radar [data-current]').forEach(load);
})();
