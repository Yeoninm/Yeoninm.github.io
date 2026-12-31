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
    const get = s => root.querySelector(s);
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
    const annotations=pins.map(([i,label])=>`<line class="pin" x1="${x(i)}" x2="${x(i)}" y1="20" y2="${height-27}"/>
      <text x="${Math.min(width-16,x(i))}" y="12" text-anchor="middle">${esc(label)}</text>`).join('');
    graph.innerHTML=`<svg width="100%" height="${height}" viewBox="0 0 ${width} ${height}" role="img" aria-label="区间累计涨跌和相对同池中位数的强弱曲线">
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
      const marker=get('.marker');
      if(marker)for(const attr of ['x1','x2'])marker.setAttribute(attr,x(i));
      get('.readout').innerHTML='<span>'+day(i)+' · '+esc(stage(i))+'</span>　<span>涨跌 '+pct(e.move[i])+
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
    pullback:'回落',notice:'公告',end:'本波结束'};
  const md=day=>day.slice(5).replace('-','/');
  const interval=w=>md(w.start)+' – '+md(w.last);
  const timing=w=>w.lag===null?'雷达未上线':(w.lag===0?'同日记录':(w.lag>0?'晚 ':'早 ')+Math.abs(w.lag)+' 个交易日');
  const https=u=>typeof u==='string'&&/^https:\/\//.test(u);
  const dated=days=>Array.isArray(days)&&days.length&&days.every((d,i)=>validDate(d)&&(!i||d>days[i-1]));
  function checkYear(d) {
    const core=d.core,review=core.review;
    if(d.schema!=='observations/1'||d.market!=='CN'||d.year!==2026||!validDate(d.through)||
       !validDate(d.asOf.slice(0,10))||!Number.isFinite(Date.parse(d.asOf))||!Number.isFinite(Date.parse(review.at))||
       !dated(review.window)||review.window.length!==5||review.window[0]<=d.asOf.slice(0,10)||
       !https(review.source)||!https(core.record)||core.name!==d.stories[0].name||
       d.stories[0].waves[0].state!=='live')throw Error('Observation mismatch');
    for(const s of d.stories){
      if(!s.name||!s.proxy||!s.waves.length)throw Error('Missing story');
      for(const w of s.waves){
        const facts=w.facts;
        if(!dated(facts.map(f=>f.day))||facts.some(f=>!Object.hasOwn(labels,f.kind)||
            typeof f.detail!=='string'||!f.links.length||!f.links.every(https)||!f.day.startsWith(d.year+'-'))||
           w.start!==facts.find(f=>f.kind==='burst')?.day||w.last!==facts.at(-1).day||w.last>d.asOf.slice(0,10)||
           !integer(w.days)||w.days<1||
           w.days!==w.dates.filter(x=>x>=w.start&&x<=w.last).length+(w.last>d.through?1:0)||!['live','ended','unknown'].includes(w.state)||
           (w.state==='ended')!==(facts.at(-1).kind==='end')||
           (w.state==='live' ? !integer(w.lag)||!validDate(w.first)||w.first!==core.first||
             w.last!==d.asOf.slice(0,10)||(w.first===w.last&&w.lag!==w.days-1) : w.first!==null||w.lag!==null)||
           !dated(w.dates)||w.dates.length<2||w.dates.at(-1)>d.through||
           !w.dates.includes(w.start)||!checkPath(w.rel)||!checkPath(w.move)||
           w.move.length!==w.dates.length||w.rel.length!==w.dates.length)throw Error('Invalid wave');
      }
    }
  }

  function evidence(w) {
    return '<ol class="facts">'+w.facts.map(f=>`<li><a href="${esc(f.links[0])}" aria-label="${f.day} ${labels[f.kind]}，查看报道">${md(f.day)}</a>
      <span><b>${labels[f.kind]}</b>　${esc(f.detail)}${f.links[1]?' <a href="'+esc(f.links[1])+'">另见报道</a>':''}</span></li>`).join('')+'</ol>';
  }

  function current(d) {
    const a=document.querySelector('#cn .outlook'),core=d.core,r=core.review,w=d.stories[0].waves[0];
    const last=w.facts.at(-1), time=a.querySelector('time');
    time.dateTime=d.asOf;
    time.textContent=d.asOf.slice(0,16).replace('T',' ');
    a.querySelector('h3').textContent=core.name;
    a.querySelector('.phase').textContent=core.stage;
    a.querySelector('.life').innerHTML=`
      <div><dt>雷达首次记录</dt><dd>${md(w.first)} <small>人工</small></dd></div>
      <div><dt>本轮已核实爆发</dt><dd>${md(w.start)}</dd></div>
      <div><dt>已持续 <small>含盘中</small></dt><dd>第 ${w.days} 个交易日</dd></div>
      <div><dt>预计剩余<small>（主观）</small></dt><dd>${esc(r.outlook)}</dd></div>`;
    const lead=last.detail.split('，')[0];
    a.querySelector('.lead-fact').innerHTML=`<a href="${esc(last.links[0])}">${esc(lead)}</a>${esc(last.detail.slice(lead.length))}`;
    a.querySelector('.basis').innerHTML=`
      <p><a href="${esc(core.record)}">${md(w.first)} 首次人工记录为主线</a>，比本轮爆发${timing(w)}。历时从爆发当天算起，包含调整日。首次候选与回放发现待核，暂无实际提醒送达记录。</p>
      ${evidence(w)}
      <p><a href="${esc(r.source)}">${esc(r.method)} · ${esc(r.at.slice(0,16).replace('T',' '))} 北京时间</a><br>
      节后观察前 3–5 个交易日，从 ${md(r.window[0])} 开始，${md(r.window[2])} 至 ${md(r.window[4])} 复核。剩余天数暂无模型估计。结果${esc(r.result||'待复核')}。</p>`;
  }

  // Month cells are equal. The position within each month follows its actual length.
  function position(date) {
    const [y,m,day]=date.split('-').map(Number);
    return (m-1+(day-.5)/new Date(Date.UTC(y,m,0)).getUTCDate())*100/12;
  }
  const months='<span class="months" aria-label="1 月至 12 月">'+
    Array.from({length:12},(_,i)=>'<span>'+(i+1)+'</span>').join('')+'</span>';
  function strip(w,i) {
    const point=(date,type,title)=>`<i class="dot ${type}" style="left:${position(date)}%" title="${md(date)} ${title}" data-wave="${i}"></i>`;
    const start=position(w.start),end=position(w.last);
    let html=`<i class="run ${w.state}" style="left:${start}%;width:${end-start}%" data-wave="${i}" title="${interval(w)}"></i>`;
    for(const f of w.facts) {
      if(['burst','split','end'].includes(f.kind))html+=point(f.day,f.kind,labels[f.kind]);
    }
    if(w.first)html+=point(w.first,'record','雷达首次人工记录');
    if(w.state==='live')html+=point(w.last,'arrow','进行中');
    return html;
  }
  function caption(w) {
    if(w.state==='live')return md(w.first)+' 记录 · '+timing(w);
    return (w.state==='ended'?'本波结束':'结束待核')+' · '+timing(w);
  }
  function storyRow(s) {
    const recent=s.waves[0];
    const row=document.createElement('details');
    row.className='story';
    const phase=recent.facts.at(-1);
    const summary=recent.state==='live'?labels[phase.kind]+' · 进行中':
      md(phase.day)+' '+(phase.kind==='end'?'集中退潮':labels[phase.kind]);
    row.innerHTML=`<summary class="year-grid">
      <span class="story-name"><strong>${esc(s.name)}</strong>
        <small>${s.waves.length>1?s.waves.length+' 波观察':summary}</small></span>
      <span class="band" aria-hidden="true">${s.waves.map(strip).join('')}</span>
      <span class="ranges">${s.waves.map((w,i)=>`<span data-wave="${i}">${interval(w)} · ${w.days} 日</span>`).join('')}
        <small>${caption(recent)}</small></span>
    </summary>
    <div class="story-body"></div>`;
    const body=row.querySelector('.story-body');
    let selected=0,resizeChart;
    function show(i) {
      selected=i;
      const w=s.waves[i],end=w.dates.at(-1);
      const choices=s.waves.length<2?'':'<div class="tools">'+s.waves.map((v,j)=>
        '<button type="button" aria-pressed="'+(i===j)+'">'+interval(v)+'</button>').join('')+'</div>';
      body.innerHTML=`${choices}
        <p class="note">${interval(w)} · ${w.days} 个交易日 · ${caption(w)}</p>
        ${evidence(w)}
        <h4>${esc(s.proxy)} <small>价格代理 · ${esc(s.code)}</small></h4>
        <div class="legend"><span>累计涨跌（%）</span><span>相对同池中位数（百分点）</span></div>
        <div class="curve"></div>
        <input class="cursor" type="range" min="0" step="1" aria-label="逐日查看${esc(s.name)}价格代理">
        <div class="readout"></div>
        <p class="note"><a href="${sources.CN.url}">通达信收盘归档</a> · ${w.dates[0]} 至 ${end}。从图首日收盘起算，与同期数据完整的板块比较。曲线仅作板块参照。${end<w.last?'盘中观察尚无对应收盘价。':''}</p>`;
      body.querySelectorAll('.tools button').forEach((b,j)=>b.onclick=()=>{show(j);body.querySelectorAll('.tools button')[j].focus()});
      const stage=index=>{
        const day=w.dates[index],fact=w.facts.find(f=>f.day===day);
        if(fact)return labels[fact.kind];
        if(day<w.start)return '预热';
        if(day>w.last)return w.state==='ended'?'结束后':'观察区间后';
        return '区间内';
      };
      const pins=w.facts.filter(f=>['burst','split','pullback','end'].includes(f.kind)&&f.day<=end)
        .map(f=>[w.dates.indexOf(f.day),f.kind==='end'?'结束':labels[f.kind]]);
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
  async function annual() {
    const root=document.querySelector('#replay-cn .year-body');
    try {
      const res=await fetch('./assets/data/radar-narratives-cn.json?v=1');
      if(!res.ok)throw Error('Missing observations');
      const d=await res.json();
      checkYear(d);
      const rows=d.stories.map(storyRow);
      root.innerHTML=`<p class="note">历史市场观察 · 按交易日计，点开看走势</p>
        <div class="key"><span><i class="dot burst"></i>爆发</span><span><i class="dot split"></i>分化</span><span><i class="dot end"></i>结束</span><span><i class="dot record"></i>首次记录</span><span><i class="dot arrow"></i>进行中</span></div>
        <div class="axis year-grid"><span>主线</span>${months}<span>观察区间 · 交易日</span></div>`;
      root.append(...rows);
      root.insertAdjacentHTML('beforeend','<p class="note">据同期报道，从本轮爆发计至集中退潮，结束待核的计至末次观察。仅展示部分行情，不用于计算命中率。</p>');
      current(d);
    } catch {
      root.innerHTML='<p class="note">年度观察暂时无法核对。<button type="button">重新读取</button></p>';
      root.querySelector('button').onclick=annual;
    }
  }
  annual();
  for(const stub of document.querySelectorAll('#replay-us .year-body,#replay-crypto .year-body')) {
    stub.insertAdjacentHTML('afterbegin','<div class="axis">'+months+'</div>');
  }

  for(const section of document.querySelectorAll('#radar details.replay')){
    const key=section.dataset.pool,root=section.querySelector('.history-body');
    let loaded=false;
    async function loadPanel(){
      if(!section.open||loaded)return;
      loaded=true;
      root.textContent='正在读取历史回放…';
      try {
        const res=await fetch('./assets/data/radar-history-'+key.toLowerCase()+'.json?v=1');
        if(!res.ok)throw Error('Missing replay');
        const doc=await res.json();
        validate(doc,key);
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
