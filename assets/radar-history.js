// Public derived summaries only. All dates are observed sessions, including on the x-axis.
(() => {
  'use strict';
  const sources = {
    CN: {name:'通达信板块',span:'个交易日',source:'通达信历史归档',
      url:'https://github.com/imfang77/market-review/tree/7e59ae1abe4a2e506a513ba89353b888112f8852'},
    US: {name:'美股行业组合',span:'个交易日',source:'Fama / French 49 行业',
      url:'https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/Data_Library/det_49_ind_port.html'},
    CRYPTO: {name:'加密现货',span:'个 UTC 日',source:'Coin Metrics · CC BY-NC 4.0',
      url:'https://github.com/coinmetrics/data/tree/f1a36afb962731c387bb03982758ab0103063da5'}
  };
  const phases = {start:'启动',rise:'增强',split:'分化',end:'结束',carry:'期初已在跟踪'};
  const status = {ended:'已结束',open:'未结束',gap:'数据中断'};
  const pct = (x,unit='%') => (x>0?'+':'')+(x/100).toFixed(2)+unit;
  const last = e => e.at+e.rel.length-1;
  const validDate = d => /^20\d\d-\d\d-\d\d$/.test(d) && new Date(d).toISOString().startsWith(d);
  const integer = n => Number.isSafeInteger(n) && Math.abs(n)<10000000;
  const checkPath = a => Array.isArray(a) && a[0]===0 && a.every(integer);

  function validate(d,key) {
    const dates=d.dates;
    if(d.schema!=='r5-raw/life-1'||d.market!==key||!Number.isInteger(d.k)||!Number.isInteger(d.size)||
       !Array.isArray(dates)||!dates.length||!dates.every((v,i)=>validDate(v)&&(!i||dates[i-1]<v))||
       !Array.isArray(d.events)||!d.events.length)throw Error('Series mismatch');
    for(const e of d.events) {
      if(typeof d.names[e.code]!=='string'||!/^[a-zA-Z0-9]+$/.test(e.code)||
         !Number.isInteger(e.at)||e.at<0||!checkPath(e.rel)||!checkPath(e.move)||
         e.move.length!==e.rel.length||last(e)>=dates.length||!integer(e.dd)||e.dd>0||
         !Object.hasOwn(status,e.reason)||!e.steps.length||e.steps[0][0]!==0||
         !e.steps.every(([i,s,g,dd],j)=>Object.hasOwn(phases,s)&&
           ((g===null&&dd===null)||(integer(g)&&integer(dd)&&dd<=0))&&Number.isInteger(i)&&i>=0&&i<e.rel.length&&
           (!j||i>=e.steps[j-1][0])) ||
         (e.reason==='ended' && (!Number.isInteger(e.high)||e.high<0||e.high>=e.rel.length||
           e.steps.at(-1)[1]!=='end'||e.post.length!==3||
           !e.post.every(a=>a===null||a==='gap'||(Array.isArray(a)&&a.length===3&&a.every(integer))))) ||
         (e.reason!=='ended' && (e.high!==null||e.post.length)))throw Error('Invalid interval');
    }
  }

  function drawChart(root,e,day,stage,pins=[],active) {
    const get = s => root.querySelector(':scope > '+s);
    const graph=get('.curve'),slider=get('.cursor'),endIndex=e.move.length-1;
    slider.max=endIndex;
    const width=Math.max(230,Math.round(graph.getBoundingClientRect().width)),height=206;
    const max=Math.max(15,...e.move,...e.rel),min=Math.min(-15,...e.move,...e.rel);
    const bound=(max-min)*.08;
    const y=v=>12+(max+bound-v)/(max-min+bound*2)*(height-42);
    const x=i=>48+i*(width-59)/endIndex;
    const line=(values,cls)=>'<polyline class="'+cls+'" points="'+values.map((v,i)=>x(i)+','+y(v)).join(' ')+'"/>';
    const guide=v=>`<line x1="48" y1="${y(v)}" x2="${width-11}" y2="${y(v)}"/>
      <text x="42" y="${y(v)+4}" text-anchor="end">${(v/100).toFixed(1)}</text>`;
    const axis=[min,0,max].filter(v=>v===0||Math.abs(y(v)-y(0))>=17).map(guide).join('');
    const high=e.high==null?'':`<circle cx="${x(e.high)}" cy="${y(e.move[e.high])}" r="5" class="peak"/>`;
    let edge=0;
    const annotations=pins.filter(([i,label])=>{
      const half=label.length*6;
      if(x(i)-half<edge)return false;
      edge=x(i)+half+5;
      return true;
    }).map(([i,label])=>`<line class="pin" x1="${x(i)}" x2="${x(i)}" y1="20" y2="${height-27}"/>
      <text x="${Math.min(width-16,x(i))}" y="12" text-anchor="middle">${esc(label)}</text>`).join('');
    graph.innerHTML=`<svg width="100%" height="${height}" viewBox="0 0 ${width} ${height}" role="img" aria-label="区间累计涨跌与相对基准的强弱曲线">
      ${axis}${annotations}${line(e.move,'total')}${line(e.rel,'relative')}${high}
      <line class="marker" y1="6" y2="${height-27}"/>
      <text x="48" y="${height-5}">${day(0).slice(5)}</text>
      <text x="${width-11}" y="${height-5}" text-anchor="end">${day(endIndex).slice(5)}</text>
    </svg>`;
    graph.onpointerdown=ev=>{
      const i=Math.round((ev.clientX-graph.getBoundingClientRect().left-48)/(width-59)*endIndex);
      inspect(Math.max(0,Math.min(i,endIndex)));
    };
    function inspect(i) {
      slider.value=i;
      const marker=graph.querySelector('.marker');
      if(marker)for(const attr of ['x1','x2'])marker.setAttribute(attr,x(i));
      get('.readout').innerHTML='<span>'+day(i)+' · '+esc(stage(i))+'</span>　<span>'+(pins.length?'自预热起累计 ':'涨跌 ')+pct(e.move[i])+
        '</span>　<span>相对 '+pct(e.rel[i],' 个百分点')+'</span>';
      slider.setAttribute('aria-valuetext',get('.readout').textContent);
    }
    slider.oninput=()=>inspect(+slider.value);
    inspect(active ?? endIndex);
    return inspect;
  }

  function timeline(root,d,key) {
    const dates=d.dates, events=d.events, source=sources[key];
    const get = s => root.querySelector(s);
    const name = e => d.names[e.code];
    const months=[...new Set(dates.map(x=>x.slice(0,7)))].reverse();
    root.innerHTML=`
      <p class="note">${dates[0]} 至 ${dates.at(-1)} · ${d.size} 个${source.name} · ${events.length} 段<br>
      按历史收盘推算，不代表当时已提醒。同一方向可以多次入选。</p>
      <div class="browse">
        <select class="month" aria-label="选择月份"><option value="">全部月份</option></select>
        <input type="search" aria-label="搜索历史方向或代码" placeholder="搜索方向或代码">
        <select class="episode" aria-label="选择跟踪区间"></select>
      </div>
      <p class="count muted" role="status"></p>
      <div class="focus">
        <div class="headline"><h3></h3><span class="muted interval"></span></div>
        <div class="series"></div>
        <div class="numbers"></div>
        <div class="curve"></div>
        <div class="legend"><span>累计涨跌</span><span>相对强弱</span><span>事后高点</span></div>
        <input class="cursor" type="range" min="0" step="1" aria-label="逐日查看">
        <div class="readout"></div>
        <h4>阶段变化</h4><ol class="stages"></ol>
        <div class="review"></div>
      </div>
      <details class="method"><summary>回放方法与来源</summary>
        <p>采用冻结的 5 期涨幅跟踪规则，连续 20 期有完整收益才参选。每日按近 5 期涨幅取前 ${d.k} 名，跳过前 5 期已选对象并依次补位。样本内未在跟踪的代码首次入选即标记启动，弱市也保留负收益记录。已在跟踪的代码再次入选不另开一段。</p>
        <p>按同池有效标的的 5 期涨幅排名计算百分位。当前和 5 期前分别达到第 90 和第 80 百分位，且近 3 期不跌，记为增强。近 3 期下跌或低于第 80 百分位记为分化。连续两期低于第 60 百分位，在第二期收盘记为结束。其余日期延续原阶段。</p>
        <p>时间带标记该方向在全区间的每次入选，蓝色为当前选段。点击时间带切换区间。阶段涨跌和回撤从阶段当天收盘算到下一次变动或截止日。</p>
        <p>相对强弱为区间起点以来累计涨跌幅减去同池同期有效涨跌幅的中位数，单位为百分点。最大回撤按区间内收盘高点至其后低点计算。期初存续段仅从图示起点计量。事后高点只在已结束区间标记，不参与信号计算。结束后表现从结束日收盘重新起算。</p>
        <p>固定归档可能受分类调整、存续选择及事后修订影响。历史区间按可用${key==='CRYPTO'?' UTC 自然日':'交易日'}计算。该规则跟踪价格变化，不能据此确认共同业务或事件驱动。</p>
        <div class="links"><a href="${source.url}">${source.source}</a>
          <a href="https://github.com/Yeoninm/Yeoninm.github.io/tree/91d7dd63fc6efe0e92a4cc3b0609df4c34109d10/_research/radar-v2">归档与规则</a>
          <a href="https://github.com/Yeoninm/Yeoninm.github.io/blob/codex/radar-trading-sessions/scripts/radar_history.py">回放计算</a></div>
      </details>`;
    const month=get('.month'), search=get('input[type=search]'), choice=get('.episode');
    for (const m of months) month.add(new Option(m,m));
    const byIndex = new Map(events.map((e,i)=>[e,i]));
    const redraw = () => {
      const e=events[Number(choice.value)];
      if(!e||get('.focus').hidden)return;
      const n=e.move.length, endIndex=n-1, finish=last(e);
      get('.headline h3').textContent=name(e)+(name(e)===e.code?'':' · '+e.code);
      for(const el of get('.focus').children) el.hidden=n===1&&!el.classList.contains('headline');
      const info=get('.interval');
      if(n===1) {
        info.textContent=dates[e.at]+' · 数据未满';
        // Clear stale results and pointer handlers after a switch from a measured interval.
        for(const sel of ['.series','.numbers','.curve','.readout','.stages','.review'])get(sel).replaceChildren();
        get('.curve').onpointerdown=get('.cursor').oninput=null;
        get('.cursor').removeAttribute('aria-valuetext');
        return;
      }
      info.textContent=dates[e.at]+' — '+dates[finish]+' · '+status[e.reason];
      const series=get('.series');
      series.replaceChildren();
      const rail=document.createElement('div');
      rail.className='rail';
      const occurrences=events.filter(other=>other.code===e.code);
      for (const other of occurrences) {
        const bar=document.createElement('button');
        bar.type='button';
        bar.title=name(other)+' '+dates[other.at]+' 至 '+dates[last(other)];
        bar.setAttribute('aria-label',bar.title);
        bar.setAttribute('aria-pressed',String(other===e));
        bar.style.left=(other.at/dates.length*100)+'%';
        bar.style.width=(other.rel.length/dates.length*100)+'%';
        bar.onclick=()=>{
          month.value='';
          filter();
          choice.value=byIndex.get(other);
          choice.onchange();
        };
        rail.append(bar);
      }
      const hint=document.createElement('div');
      hint.className='rail-info';
      for(const text of [dates[0].slice(0,7),'本方向共 '+occurrences.length+' 段',dates.at(-1).slice(0,7)]) {
        const a=document.createElement('span');a.textContent=text;hint.append(a);
      }
      series.append(rail,hint);
      get('.numbers').innerHTML=[['区间涨跌',pct(e.move.at(-1))],['相对强弱（百分点）',pct(e.rel.at(-1),'')],['最大回撤',pct(e.dd)]]
        .map(([label,v])=>'<span><small>'+label+'</small><strong>'+v+'</strong></span>').join('');
      const stages=get('.stages'),review=get('.review');
      const day=i=>dates[e.at+i];
      get('.legend span:last-child').hidden=e.high===null;
      const inspect=drawChart(get('.focus'),e,day,i=>phases[e.steps.filter(([t])=>t<=i).at(-1)[1]]);
      stages.replaceChildren();
      e.steps.forEach(([i,stage,gain,loss],s)=>{
        const li=document.createElement('li');
        const b=document.createElement('button');
        b.type='button';
        b.textContent=day(i)+'　'+phases[stage];
        b.onclick=()=>inspect(i);
        let stats='';
        if(gain!==null) stats='涨跌 '+pct(gain)+' · 回撤 '+pct(loss);
        else if(stage==='end') stats='收盘确认';
        else if(s===e.steps.length-1) stats=status[e.reason];
        const label=document.createElement('span');
        label.textContent=stats;
        li.append(b,label);
        stages.append(li);
      });
      review.replaceChildren();
      if(e.reason==='ended'){
        const peak=day(e.high);
        const follow=e.post.map((v,i)=>{
          const cells=Array.isArray(v)?[pct(v[0]),pct(v[1],''),pct(v[2])]:[v==='gap'?'缺数据':'待结算','—','—'];
          return '<tr><td>'+[5,10,20][i]+' 期</td>'+cells.map(value=>'<td>'+value+'</td>').join('')+'</tr>';
        }).join('');
        review.innerHTML=`<p class="note">区间收盘高点在 ${peak}，结束信号${endIndex===e.high?'与高点同日':'晚 '+(endIndex-e.high)+' '+source.span}。高点仅供事后对照。</p>
          <h4>结束后表现</h4><div class="scroll"><table><thead><tr><th>结束后</th><th>涨跌</th><th>相对（百分点）</th><th>最大回撤</th></tr></thead>
          <tbody>${follow}</tbody></table></div>`;
      } else review.innerHTML='<p class="note">'+(e.reason==='gap'?'此后数据中断，未判定结束。':'截至 '+day(endIndex)+' 尚未结束。')+'</p>';
    };
    function filter() {
      const q=search.value.trim().toLowerCase();
      const subset=events.filter(e=>(!month.value||(dates[e.at].slice(0,7)<=month.value&&dates[last(e)].slice(0,7)>=month.value))
        && (name(e)+' '+e.code).toLowerCase().includes(q));
      choice.replaceChildren();
      const choices=document.createDocumentFragment();
      for(const e of subset) {
        const from=dates[e.at].slice(5),until=dates[last(e)].slice(5);
        choices.append(new Option(e.move.length===1 ? from+'　'+name(e)+' · 数据未满' :
          from+' – '+until+'　'+name(e)+' · '+status[e.reason],byIndex.get(e)));
      }
      choice.append(choices);
      choice.hidden=!subset.length;
      const measured=subset.find(e=>e.move.length>1);
      if(measured)choice.value=byIndex.get(measured);
      else if(subset.length) {
        const option=new Option('请选择日期查看单点记录','');
        option.disabled=true;
        choice.prepend(option);
        choice.value='';
      }
      get('.focus').hidden=!measured;
      get('.count').textContent=subset.length?('共 '+subset.length+' 段 · 按起始日倒序'):'没有匹配区间';
      redraw();
    }
    month.onchange=search.oninput=()=>filter();
    choice.onchange=()=>{get('.focus').hidden=choice.value==='';get('.count').textContent='共 '+choice.options.length+' 段 · 按起始日倒序';redraw()};
    filter();
    let oldWidth=root.clientWidth;
    new ResizeObserver(()=>{
      if(root.clientWidth && root.clientWidth!==oldWidth){oldWidth=root.clientWidth;redraw()}
    }).observe(root);
  }

  // Annual evidence is kept separate from automatic selection and notification logs.
  const labels={early:'初步走强',burst:'爆发',rise:'延续',again:'再扩散',split:'分化',
    pullback:'回落',notice:'公告',end:'本波结束',selected:'回放入选',exit:'回放退出',sample:'观察',peak:'区间高点'};
  const md=day=>day.slice(5).replace('-','/');
  const interval=w=>md(w.start)+' – '+md(w.last);
  const timing=w=>w.lag===null?'雷达未上线':(w.lag===0?'同日记录':(w.lag>0?'晚 ':'早 ')+Math.abs(w.lag)+' 个交易日');
  const https=u=>typeof u==='string'&&/^https:\/\//.test(u);
  const dated=days=>Array.isArray(days)&&days.length&&days.every((d,i)=>validDate(d)&&(!i||d>days[i-1]));
  function checkYear(d,key) {
    if(d.schema!==(key==='CN'?'observations/2':'observations/1')||d.market!==key||d.year!==2026||!validDate(d.through)||
       !Array.isArray(d.stories)||!d.stories.length)throw Error('Observation mismatch');
    if(key==='CN'){
      const core=d.core,review=core.review,c=d.coverage;
      if(!c||c.pool!==401||c.monthly.length!==12||!c.monthly.every(n=>integer(n)&&n>=0)||
         c.monthly.reduce((a,b)=>a+b,0)!==635||!dated(c.missingSW)||!validDate(c.firstMLCC))throw Error('Invalid coverage');
      if(!validDate(d.asOf.slice(0,10))||!Number.isFinite(Date.parse(d.asOf))||!Number.isFinite(Date.parse(review.at))||
         !dated(review.window)||review.window.length!==5||review.window[0]<=d.asOf.slice(0,10)||
         !https(review.source)||!https(core.record)||core.name!==d.stories[0].name||
         d.stories[0].waves[0].state!=='live')throw Error('Invalid historical record');
    }
    for(const s of d.stories){
      if(!s.name||!s.proxy||!s.waves.length)throw Error('Missing story');
      for(const w of s.waves){
        const facts=w.facts,basis=w.basis??'burst',stat=w.basis?w.result:w.sinceBurst;
        const anchor={r5:'selected',evidence:'sample',burst:'burst'}[basis];
        if(!anchor||facts.filter(f=>f.kind===anchor).length!==1||
           (w.basis&&(key!=='CN'||w.first!==null||w.state!=='unknown'||'sinceBurst' in w||
            w.start!==facts[0].day||!stat||(basis==='r5')!==(facts.at(-1).kind==='exit')))||
           (w.code&&!/^\d{6}$/.test(w.code))||s.source&&!https(s.source))throw Error('Invalid anchor');
        if(!dated(facts.map(f=>f.day))||facts.some(f=>!Object.hasOwn(labels,f.kind)||
            typeof f.detail!=='string'||!f.links.length||!f.links.every(https)||!f.day.startsWith(d.year+'-'))||
           w.start!==facts.find(f=>f.kind===anchor)?.day||w.last!==facts.at(-1).day||w.last>(key==='CN'?d.asOf.slice(0,10):d.through)||
           !integer(w.days)||w.days<1||
           w.days!==w.dates.filter(x=>x>=w.start&&x<=w.last).length+(w.last>d.through?1:0)||!['live','ended','unknown'].includes(w.state)||
           (w.state==='ended')!==(facts.at(-1).kind==='end')||
           (w.state==='live' ? key!=='CN'||!integer(w.lag)||!validDate(w.first)||w.first!==d.core.first||
             w.last!==d.asOf.slice(0,10)||(w.first===w.last&&w.lag!==w.days-1) : w.first!==null||w.lag!==null)||
           (stat!==null&&(!validResult(stat)||stat.until!==w.dates.filter(day=>day<=w.last).at(-1)))||
           !dated(w.dates)||w.dates.length<2||w.dates.at(-1)>d.through||
           !w.dates.includes(w.start)||!checkPath(w.rel)||!checkPath(w.move)||
           w.move.length!==w.dates.length||w.rel.length!==w.dates.length)throw Error('Invalid wave');
      }
    }
  }

  function evidence(w) {
    return '<ol class="facts">'+w.facts.map(f=>`<li><a href="${esc(f.links[0])}" aria-label="${f.day} ${labels[f.kind]}，查看依据">${md(f.day)}</a>
      <span><b>${labels[f.kind]}</b>　${esc(f.detail)}${f.links[1]?' <a href="'+esc(f.links[1])+'">另见来源</a>':''}</span></li>`).join('')+'</ol>';
  }

  function validResult(stat){
    return stat&&integer(stat.change)&&integer(stat.dd)&&stat.dd<=0&&integer(stat.excess);
  }
  function results(label,stat){
    return '<span>'+label+'　'+(validResult(stat)?'<b>'+pct(stat.change)+'</b> · 最大回撤 '+pct(stat.dd):'数据未满')+'</span>';
  }

  // The three names were already public in the noon observation. No look-back is a trade.
  let basketPromise;
  function loadBasket() {
    if(!basketPromise)basketPromise=fetch('./assets/data/radar-basket-cn.json?v=1',{cache:'no-cache'})
      .then(res=>{if(!res.ok)throw Error('Missing basket');return res.json()})
      .catch(error=>{basketPromise=null;throw error});
    return basketPromise;
  }

  function checkBasket(b,id,burst,record,until,names) {
    const n=b.dates.length;
    if(b.market!=='CN'||b.schema!=='radar.basket/1'||b.id!==id||b.burst!==burst||
       b.record.slice(0,record.length)!==record||!dated(b.dates)||n<2||b.dates.at(-1)!==until||
       !b.dates.includes(b.split)||!b.dates.includes(b.burst)||!b.dates.includes(b.base)||
       b.base<b.record.slice(0,10)||b.members.join('|')!==names.join('|')||b.benchmark!=='沪深 300'||
       !checkPath(b.move)||!checkPath(b.rel)||b.move.length!==n||b.rel.length!==n)throw Error('Basket mismatch');
    for(const [day,stat] of [[b.burst,b.sinceBurst],[b.base,b.sinceRecord]]) {
      const start=b.dates.indexOf(day);
      if(start===n-1){if(stat!==null)throw Error('No follow-up');continue}
      const path=b.move.slice(start).map(v=>v+10000);
      let dd=0,peak=path[0];
      for(const v of path){peak=Math.max(v,peak);dd=Math.min(dd,10000*(v/peak-1))}
      if(!validResult(stat)||!integer(stat.benchmark)||Math.abs(stat.dd-dd)>3||
         Math.abs(stat.change-10000*(path.at(-1)/path[0]-1))>3||
         Math.abs(stat.change-stat.benchmark-stat.excess)>1)throw Error('Inconsistent result');
    }
  }

  function miniChart(root,b) {
    const line=root.querySelector('.mini'),slider=root.querySelector('.cursor'),last=b.move.length-1;
    const index=day=>b.dates.indexOf(day);
    const market=b.move.map((v,i)=>v-b.rel[i]);
    const mx=Math.max(1,...b.move,...market),mn=Math.min(-1,...b.move,...market);
    const x=i=>10+i*280/last,y=v=>28+67*(mx-v)/(mx-mn);
    const path=(values,cls)=>'<polyline class="'+cls+'" points="'+values.map((v,i)=>x(i)+','+y(v)).join(' ')+'"/>';
    const at=index(b.base),split=index(b.split);
    const marks=[[0,'预热',10,13,'start'],[index(b.burst),'爆发',x(index(b.burst)),13,'middle'],
      [split,'分化',x(split),111,'end'],[at,at===last?'首次记录 · 当前':'首记',x(at),13,'end']];
    if(at!==last)marks.push([last,'当前',290,111,'end']);
    const labels=marks.map(([i,text,tx,ty,align])=>`<line class="pin" x1="${x(i)}" x2="${x(i)}" y1="${ty===13?18:98}" y2="${y(b.move[i])}"/>
      <circle cx="${x(i)}" cy="${y(b.move[i])}" r="2.8"><title>${b.dates[i]} ${text}</title></circle>
      <text x="${tx}" y="${ty}" text-anchor="${align}">${text}</text>`).join('');
    line.innerHTML=`<svg viewBox="0 0 300 116" role="img" aria-label="代表股每日等权与沪深 300 从预热首日开始的累计走势">
      <line x1="10" x2="290" y1="${y(0)}" y2="${y(0)}"/>
      ${path(market,'relative')}${path(b.move,'total')}${labels}
      <line class="marker" y1="21" y2="96"/>
    </svg>`;
    const inspect=i=>{
      slider.value=i;
      for(const attr of ['x1','x2'])line.querySelector('.marker').setAttribute(attr,x(i));
      const value=b.dates[i]+' · 自预热首日累计　等权 '+pct(b.move[i])+' · 沪深 300 '+pct(market[i]);
      root.querySelector('.basket-day').textContent=value;
      slider.setAttribute('aria-valuetext',value);
    };
    slider.max=last;
    slider.oninput=()=>inspect(+slider.value);
    line.onpointerdown=ev=>{
      const box=line.getBoundingClientRect();
      const i=Math.round(((ev.clientX-box.left)*300/box.width-10)/280*last);
      root.querySelector('details').open=true;
      inspect(Math.max(0,Math.min(last,i)));
    };
    inspect(at);
  }

  async function reference(root,id,burst,record,until,names) {
    try {
      const b=await loadBasket();
      checkBasket(b,id,burst,record,until,names);
      const base=b.base, since=b.sinceBurst;
      root.innerHTML=`<div class="basket">
        <div class="legend"><span>代表股事后等权</span><span>沪深 300</span><small>从 ${md(b.dates[0])} 预热</small></div>
        <div class="curve mini"></div>
        <div class="window-results">${results('爆发后 · '+md(b.burst)+' 起',since)}
          ${results('发现后 · '+md(base)+' 起',b.sinceRecord)}</div>
        <details class="method"><summary>价格位置与计算口径</summary>
          <p class="basket-day"></p>
          <input class="cursor" type="range" min="0" step="1" aria-label="查看代表股等权走势的日期">
          <p>${md(b.burst)} 至 ${md(until)}，沪深 300 涨跌 ${pct(since.benchmark)}，代表股相对 ${pct(since.excess,' 个百分点')}。
          ${md(base)} 为首次人工记录后的首个收盘。至少有两个收盘点才显示区间收益与回撤。</p>
          <p>${esc(b.members.join('、'))}取自<a href="https://www.cls.cn/detail/2578201">当日午报</a>。
          用<a href="https://gu.qq.com/sh000300">腾讯行情</a>未复权收盘价，每日等权，按各区间起点收盘重新计算收益和峰值。历史成分为事后选取，涨停时可能无法买入。仅供行情对照。</p>
        </details>
      </div>`;
      miniChart(root,b);
    } catch {
      root.innerHTML='<p class="note">该时点的代表股曲线待核对。</p>';
    }
  }

  document.addEventListener('radar-judgment',event=>{
    if(event.target.dataset.current!=='CN')return;
    for(const s of event.detail.core){
      if(s.id!=='cn-security')continue;
      const root=event.target.querySelector('[data-story="'+s.id+'"] .current-curve');
      if(root)reference(root,s.id,s.burst,s.first,event.detail.asOf.slice(0,10),s.representatives.map(x=>x.name));
    }
  });

  // Month cells are equal. The position within each month follows its actual length.
  function position(date,count) {
    const [y,m,day]=date.split('-').map(Number);
    return Math.max(0,(m-1+(day-.5)/new Date(Date.UTC(y,m,0)).getUTCDate()-(12-count))*100/count);
  }
  function months(count) {
    return '<span class="months" style="grid-template-columns:repeat('+count+',1fr)" aria-label="'+(13-count)+' 月至 12 月">'+
      Array.from({length:count},(_,i)=>'<span>'+(13-count+i)+'</span>').join('')+'</span>';
  }
  function strip(w,i,count) {
    const point=(date,type,title)=>`<i class="dot ${type}" style="left:${position(date,count)}%" title="${md(date)} ${title}" data-wave="${i}"></i>`;
    const start=position(w.start,count),end=position(w.last,count);
    let html=`<i class="run ${w.basis||w.state}" style="left:${start}%;width:${end-start}%" data-wave="${i}" title="${interval(w)}"></i>`;
    for(const f of w.facts) {
      if(['burst','split','end','peak'].includes(f.kind))html+=point(f.day,f.kind,labels[f.kind]);
    }
    if(w.first)html+=point(w.first,'record','雷达首次人工记录');
    if(w.state==='live')html+=point(w.last,'arrow','进行中');
    return html;
  }
  function caption(w) {
    if(w.basis==='r5')return '回放入选至退出';
    if(w.basis==='evidence')return '同期观察 · 起止待核';
    if(w.state==='live')return md(w.first)+' 记录 · '+timing(w);
    return (w.state==='ended'?'本波结束':'结束待核')+' · '+timing(w);
  }
  function storyRow(s,count,key) {
    const custom=s.benchmark==='SPY',sw=s.code==='850818',example=s.code==='000636';
    const source=sw?{source:'申万指数归档',url:s.source}:example?{source:'腾讯行情',url:'https://gu.qq.com/sz000636'}:
      custom?{source:'腾讯行情',url:'https://gu.qq.com/usSPY'}:sources[key];
    const ref=esc(s.benchmark||'同池中位数');
    const focus=s.waves.reduce((a,b)=>a.days>=b.days?a:b);
    const primary=s.waves.indexOf(focus);
    const row=document.createElement('details');
    row.className='story';
    const phase=focus.facts.at(-1);
    const summary=focus.state==='live'?labels[phase.kind]+' · 进行中':
      md(phase.day)+' '+(phase.kind==='end'?'集中退潮':labels[phase.kind]);
    const statPreview=focus.result||focus.sinceBurst;
    const short=['880734','880626','880548'].includes(s.code)?'同期报道片段':example?'风华高科 · 单股对照':s.waves.length>1?s.waves.length+' 段 · '+
      (s.paired?'PCB / 铜箔':s.code==='880689'&&focus.code==='880491'?'半导体对照':'最近至 '+md(s.waves[0].last)):
      focus.basis==='evidence'?'同期观察':focus.basis==='r5'?'历史回放':summary;
    const band=s.waves.map((w,i)=>{
      const html=strip(w,i,count);
      return s.paired?'<span class="lane '+(w.code===s.code?'upper':'lower')+'">'+html+'</span>':html;
    }).join('');
    row.innerHTML=`<summary class="year-grid">
      <span class="story-name"><strong>${esc(s.name)}</strong>
        <small>${short}</small></span>
      <span class="band" aria-hidden="true">${band}</span>
      <span class="ranges"><span data-wave="${primary}">${interval(focus)} · ${focus.days} 日</span>
        <small>${focus.state==='live'?caption(focus):statPreview?(example?'单股':focus.basis==='r5'?'回放':'观察')+' '+pct(statPreview.change)+' · 回撤 '+pct(statPreview.dd):caption(focus)}</small></span>
    </summary>
    <div class="story-body"></div>`;
    const body=row.querySelector('.story-body');
    let selected=primary,resizeChart;
    function show(i) {
      selected=i;
      const w=s.waves[i],end=w.dates.at(-1);
      const stat=w.basis?w.result:w.sinceBurst;
      const basis=['880734','880626','880548'].includes(s.code)?'报道区间':w.basis==='r5'?'回放区间':w.basis==='evidence'?'观察区间':key==='CN'?'板块爆发后':'爆发后';
      const choices=s.waves.length<2?'':'<div class="tools">'+s.waves.map((v,j)=>
        '<button type="button" aria-pressed="'+(i===j)+'">'+(s.paired?esc(v.proxy)+' ':'')+interval(v)+'</button>').join('')+'</div>';
      body.innerHTML=`${s.logic?'<p>'+esc(s.logic)+'</p>':''}${choices}
        <p class="note">${interval(w)} · ${w.days} ${source.span||'个交易日'} · ${caption(w)}</p>
        ${evidence(w)}
        ${w.first?'<div class="history-basket"></div>':''}
        <h4>${esc(w.proxy||s.proxy)} <small>价格代理 · ${esc(w.code||s.code)}</small></h4>
        <div class="window-results">${results(basis+' · '+md(w.start)+' 至 '+md(stat?.until||w.last),stat)}
          <span>相对${ref}　${stat?pct(stat.excess,' 个百分点'):'数据未满'}</span>
          ${w.first?'<span>首次实际发现后　板块归档早于首次记录</span>':''}</div>
        <div class="legend"><span>预热起累计（%）</span><span>相对${ref}（百分点）</span></div>
        <div class="curve"></div>
        <input class="cursor" type="range" min="0" step="1" aria-label="逐日查看${esc(s.name)}价格代理">
        <div class="readout"></div>
        <p class="note"><a href="${source.url}">${source.source}</a> · ${w.dates[0]} 至 ${end}。曲线自预热首日起算。${sw?'申万三级设备指数对照二级半导体指数 801081，使用指数收盘点位。设备与材料分开。':example?'仅为单只代表股的未复权收盘价，对照沪深 300，不能代表整个行业。':custom?'四股等权按未复权收盘价逐日计算，对照 SPY。':key==='CRYPTO'?'按 UTC 日线计算，对照同池 11 种现货的中位数。':key==='US'?'以行业组合为代理，对照 49 个行业的中位数。':'以板块为代理，对照同期数据完整的板块中位数。'}${end<w.last?'该板块归档尚无下一日收盘价。':''}</p>`;
      if(w.first&&s.code==='880901'){
        reference(body.querySelector('.history-basket'),'cn-security',w.start,w.first,w.last,['天融信','中新赛克','吉大正元']);
      }
      body.querySelectorAll('.tools button').forEach((b,j)=>b.onclick=()=>{show(j);body.querySelectorAll('.tools button')[j].focus()});
      const stage=index=>{
        const day=w.dates[index],fact=w.facts.find(f=>f.day===day);
        if(fact)return labels[fact.kind];
        if(day<w.start)return '预热';
        if(day>w.last)return w.state==='ended'?'结束后':'观察区间后';
        return '区间内';
      };
      const pins=w.facts.filter(f=>['burst','split','pullback','end','peak','selected','exit','sample'].includes(f.kind)&&f.day<=end)
        .map(f=>[w.dates.indexOf(f.day),({end:'结束',selected:'入选',exit:'退出',peak:'高点'})[f.kind]||labels[f.kind]]);
      pins.unshift([0,'预热']);
      const render=()=>drawChart(body,w,index=>w.dates[index],stage,pins,
        w.dates.findLastIndex(day=>day<=w.last));
      render();
      let width=body.clientWidth;
      resizeChart=()=>{
        if(row.open&&body.clientWidth&&body.clientWidth!==width) {width=body.clientWidth;render()}
      };
    }
    row.querySelector('summary').addEventListener('click',event=>{
      const index=event.target.dataset.wave;
      if(index===undefined)return;
      selected=Number(index);
      if(row.open&&s.waves.length>1) {event.preventDefault();show(selected)}
    });
    row.ontoggle=()=>{if(row.open)show(selected)};
    new ResizeObserver(()=>resizeChart?.()).observe(body);
    return row;
  }
  async function annual(key) {
    const root=document.querySelector('#replay-'+key.toLowerCase()+' .year-body');
    try {
      const res=await fetch('./assets/data/radar-narratives-'+key.toLowerCase()+'.json?v=3',{cache:'no-cache'});
      if(!res.ok)throw Error('Missing observations');
      const d=await res.json();
      checkYear(d,key);
      root.innerHTML=`<div class="year-filter"><span>部分历史观察 · ${key==='CRYPTO'?'UTC 日':'交易日'}</span>
        <button type="button" data-count="3" title="2026 年 10 月至 12 月">近 3 月</button><button type="button" data-count="12">全年</button></div>
        <div class="key">${key==='CN'?'<span><i class="sample-line"></i>同期观察</span><span><i class="replay-line"></i>规则回放</span>':''}<span><i class="dot burst"></i>爆发</span><span><i class="dot split"></i>分化</span><span><i class="dot end"></i>结束</span><span><i class="dot record"></i>首次记录</span><span><i class="dot arrow"></i>进行中</span></div>
        <div class="bands"></div>`;
      const bands=root.querySelector('.bands');
      function range(count) {
        const min=d.year+'-'+String(13-count).padStart(2,'0')+'-01';
        const sliced=d.stories.map(s=>({...s,waves:s.waves.filter(w=>w.last>=min)})).filter(s=>s.waves.length);
        for(const b of root.querySelectorAll('[data-count]'))b.setAttribute('aria-pressed',String(Number(b.dataset.count)===count));
        if(key==='CN'){
          const n=sliced.reduce((t,s)=>t+s.waves.length,0);
          root.querySelector('.year-filter span').textContent=sliced.length+' 个主题 · '+n+' 段历史对照';
        }
        bands.innerHTML=`<div class="axis year-grid"><span>主线</span>${months(count)}<span>最长一段 · ${key==='CRYPTO'?'UTC 日':'交易日'}</span></div>`;
        bands.style.setProperty('--month-width',100/count+'%');
        if(sliced.length)bands.append(...sliced.map(s=>storyRow(s,count,key)));
        else bands.insertAdjacentHTML('beforeend','<p class="note">所选月份尚未覆盖。</p>');
      }
      for(const b of root.querySelectorAll('[data-count]'))b.onclick=()=>range(Number(b.dataset.count));
      range(12);
      if(key==='CN'){
        root.insertAdjacentHTML('beforeend',`<details class="method coverage">
          <summary>历史覆盖与缺口</summary>
          <p>按月核对 ${d.coverage.pool} 个通达信板块，历史回放共 635 段。以下按图中起点所在月份计数，1 月包括期初延续段。</p>
          <div class="month-counts">${d.coverage.monthly.map((n,i)=>'<span>'+(i+1)+'月<br>'+n+'</span>').join('')}</div>
          <p>蓝色短线从规则入选画到退出，灰线仅连接有当时报道的观察日期。二者都不能证明当时发过提醒。多段主题右侧显示最长一段，可点时间带查看其余区间。</p>
          <p>板块截至 ${d.through}。申万归档缺 ${d.coverage.missingSW.map(md).join('、')}，仅展示连续区间。MLCC 年内数据从 ${md(d.coverage.firstMLCC)} 起，此前用单股作旁证。</p>
          <p><a href="https://finance.eastmoney.com/a/202612293966295067.html">月度热门概念</a>和<a href="https://finance.eastmoney.com/a/202612243963445796.html">年末行业回顾</a>仅用于事后查漏。这里选取的部分主题无法衡量雷达命中率。</p>
        </details>`);
      }else root.insertAdjacentHTML('beforeend','<p class="note">历史价格归档截至 '+d.through+'。结束待核的仅计至末次观察。空白月份代表资料未覆盖，不能用于计算命中率。</p>');
    } catch {
      root.innerHTML='<p class="note">年度观察暂时无法核对。<button type="button">重新读取</button></p>';
      root.querySelector('button').onclick=()=>annual(key);
    }
  }
  Object.keys(sources).forEach(annual);

  let cache;
  function archive(key) {
    async function fetchSeries() {
      const res=await fetch('./assets/data/radar-history-'+key.toLowerCase()+'.json?v=1');
      if(!res.ok)throw Error('Missing replay');
      const doc=await res.json();
      validate(doc,key);
      return doc;
    }
    if(key!=='CN')return fetchSeries();
    if(!cache)cache=fetchSeries().catch(e=>{cache=null;throw e});
    return cache;
  }
  async function audit(){
    const root=document.querySelector('#audit-cn');
    if(!root)return;
    try{
      const d=await archive('CN');
      window.radarAudit.render(root,d,(body,e,start,last,name)=>{
        body.innerHTML='<div class="legend"><span>板块涨幅（%）</span><span>相对同池中位数（百分点）</span></div>'+
          '<div class="curve"></div><input type="range" class="cursor" min="0" aria-label="查看规则区间行情"><div class="readout"></div>';
        drawChart(body,e,i=>d.dates[e.at+i],i=>name+' · '+(i===0?'入选':i===e.move.length-1?'退出':'跟踪'));
      });
    } catch {
      root.innerHTML='<p class="note">历史规则区间暂时无法核对。<button type="button">重试</button></p>';
      root.querySelector('button').onclick=audit;
    }
  }
  audit();

  for(const section of document.querySelectorAll('#radar details.replay[data-pool]')){
    const key=section.dataset.pool,root=section.querySelector('.history-body');
    let loaded=false;
    async function loadPanel(){
      if(!section.open||loaded)return;
      loaded=true;
      root.textContent='正在读取历史回放…';
      try {
        const doc=await archive(key);
        timeline(root,doc,key);
      } catch {
        root.innerHTML='<p>历史数据暂时无法核对。<button type="button">重新读取</button></p>';
        root.querySelector('button').onclick=()=>{loaded=false;loadPanel()};
      }
    }
    section.addEventListener('toggle',loadPanel);
    loadPanel();
  }
})();
