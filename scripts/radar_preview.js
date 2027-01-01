// Runs in the private offline viewer only. No HTML interpolation of data or network requests.
(() => {
  'use strict';
  const archive = JSON.parse(document.querySelector('#archive').textContent);
  const screen = document.querySelector('#screen');
  const phase = {first_watch:'首次观察',early_alert:'早提醒',confirmed:'确认',tracking:'跟踪中',
    strengthening:'增强',diverging:'分化',exit_warning:'撤退预警',warning_cleared:'预警解除',
    exit:'退出',normal_exit:'持续破坏，退出',fast_exit:'快速退出',restart:'重启',watch:'观察中',
    baseline_exit:'旧规则退出'};
  const votes = {drawdown:'高点回撤',relative:'相对走弱',breadth:'广度下降',
    leaders:'领先组失效',selling:'放量走弱',reversal:'催化反转'};
  const pool = {CN:'A 股板块',US:'美股行业组合',CRYPTO:'加密资产'};
  const label = {early:'提前',same:'同期',late:'迟报',miss:'未命中',unknown:'尚不可评'};
  const pct = (n,unit='%') => n==null?'缺资料':(n>0?'+':'')+n.toFixed(1)+unit;
  function add(parent,tag,text,cls) {
    const el=document.createElement(tag);
    if (text!=null) el.textContent=text;
    if (cls) el.className=cls;
    parent.append(el);
    return el;
  }
  function fold(parent,title) {
    const box=add(parent,'details',null,'replay');
    add(box,'summary',title);
    return box;
  }
  function choose(parent,title,options,initial,draw) {
    const select=add(parent,'select');
    select.setAttribute('aria-label',title);
    for (const [value,text] of options) add(select,'option',text).value=value;
    select.value=initial;
    select.onchange=()=>draw(select.value);
    draw(select.value);
    return select;
  }
  function snapshot(root,s) {
    root.replaceChildren();
    const core=s.records.filter(r=>r.seat).sort((a,b)=>a.seat-b.seat);
    const early=s.records.filter(r=>r.flags.includes('early_alert'));
    const exit=s.records.filter(r=>r.warning||r.exit);
    add(root,'h3',core.length?core[0].name+(core.length>1?' 等 '+core.length+' 组':''):'本期没有可列出的核心');
    if(s.tied) add(root,'p','前两名接近，暂不区分主次。','muted');
    for(const r of core) {
      const m=r.via;
      add(root,'p',phase[r.phase]+'　'+r.name+'　'+r.first_watch+' 起观察','phase');
      add(root,'p',m+' 期超额 '+pct(r['x'+m],' 个百分点')+'，'+Math.round(r['b'+m]*100)+'% 成员跑赢基准。','note');
    }
    const list=add(root,'ul',null,'facts');
    function line(name,value) {
      const li=add(list,'li');
      add(li,'b',name);
      add(li,'span',value);
    }
    line('早提醒',early.map(r=>r.name+' 价格加速、扩散，量能为常态的 '+r.V.toFixed(1)+' 倍').join('。')||
         (s.incomplete?'量价证据不全，未触发提醒':'本期未触发'));
    line('撤退',exit.map(r=>r.name+' '+phase[r.flags.includes('fast_exit')?'fast_exit':r.phase]+
         (r.votes.length?' · '+r.votes.map(v=>votes[v]).join('、'):' · 缺测，保留上期预警')).join('。')||
         (s.unknown?'有 '+s.unknown+' 组资料不足，暂不能判断':'本期未触发'));
    const info=fold(root,'判断依据与覆盖');
    add(info,'p','覆盖 '+s.available+' / '+s.pool_size+' 个样本。'+s.total+' 个分组中有 '+s.incomplete+
      ' 组历史窗口或成交额不足。回放判定时刻 '+s.decided_at+'。','note');
    add(info,'p','连续两期达标确认。回撤、相对走弱、广度下降、领先组失效、放量走弱或催化反转中两项成立即预警，连续两期预警则退出。严重回撤叠加广度及领先组或催化破坏时直接退出。','note');
  }
  function chart(root,w,dates) {
    const n=w.move.length, start=dates.indexOf(w.start);
    const legend=add(root,'div',null,'legend');
    ['等权篮子','相对基准','阶段变化'].forEach(t=>add(legend,'span',t));
    const graph=add(root,'div',null,'curve');
    const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
    graph.append(svg);
    const width=Math.max(260,graph.clientWidth), height=162;
    svg.setAttribute('viewBox','0 0 '+width+' '+height);
    svg.setAttribute('aria-label',w.name+' 累计涨幅与相对走势');
    svg.setAttribute('role','img');
    const values=w.move.concat(w.relative).filter(Number.isFinite);
    const top=Math.max(...values,1),bottom=Math.min(...values,-1);
    const x=i=>42+i*(width-52)/Math.max(n-1,1);
    const y=v=>13+(top-v)/(top-bottom)*(height-28);
    function draw(tag,attrs) {
      const el=document.createElementNS(svg.namespaceURI,tag);
      for(const [k,v] of Object.entries(attrs)) el.setAttribute(k,v);
      svg.append(el);
      return el;
    }
    for(const v of [top,0,bottom]) {
      draw('line',{x1:42,x2:width-10,y1:y(v),y2:y(v)});
      if(v===0||Math.abs(y(v)-y(0))>15) draw('text',{x:36,y:y(v)+4,'text-anchor':'end'}).textContent=v.toFixed(1);
    }
    for (const [arr,cls] of [[w.move,'total'],[w.relative,'relative']]) {
      let points=[];
      [...arr,null].forEach((v,i)=>{
        if(v!=null) points.push(x(i)+','+y(v));
        else if(points.length) { draw('polyline',{class:cls,points:points.join(' ')}); points=[]; }
      });
    }
    for(const item of w.marks) {
      const i=dates.indexOf(item.day)-start;
      if(w.move[i]!=null) draw('circle',{cx:x(i),cy:y(w.move[i]),r:2.8,class:'peak'});
    }
    const marker=draw('line',{class:'marker',y1:6,y2:height-7});
    const slider=add(root,'input',null,'cursor');
    Object.assign(slider,{type:'range',min:0,max:n-1,value:n-1,disabled:n===1});
    slider.setAttribute('aria-label','沿时间查看行情');
    const out=add(root,'output',null,'readout');
    function seek(i) {
      slider.value=i;
      marker.setAttribute('x1',x(i)); marker.setAttribute('x2',x(i));
      const day=dates[start+i], marks=w.marks.filter(r=>r.day===day).map(r=>phase[r.phase]);
      out.textContent=day+'　涨幅 '+pct(w.move[i])+'　相对 '+pct(w.relative[i],' 个百分点')+'　'+marks.join(' / ');
    }
    slider.oninput=()=>seek(+slider.value);
    svg.onclick=e=>seek(Math.max(0,Math.min(n-1,Math.round(((e.clientX-svg.getBoundingClientRect().left)-42)/(width-52)*(n-1)))));
    seek(n-1);
    return seek;
  }
  function wave(root,w,d) {
    root.replaceChildren();
    const seek=chart(root,w,d.days);
    const ol=add(root,'ol',null,'stages');
    for(const m of w.marks) {
      if(m.phase==='exit') continue;
      const li=add(ol,'li');
      add(li,'button',m.day+'　'+phase[m.phase]).onclick=()=>seek(d.days.indexOf(m.day)-d.days.indexOf(w.start));
    }
    for(const r of d.outcomes.filter(r=>r.wave===w.id)) {
      const title=(r.early?'提醒':'确认')+' '+r.signal+'　'+(r.entry?'模拟入场 '+r.entry:'尚未成交');
      const detail=fold(root,title);
      if(r.X1) add(detail,'p','新规则模拟退出 '+(r.X1.sold||'未成交')+' · 旧规则 '+(r.FFF.sold||'未成交'));
      for(const n of [5,10,20]) {
        const p=r.forward[n];
        add(detail,'p',n+' 期　'+(p?'涨幅 '+pct(p.change)+'　超额 '+pct(p.excess,' 个百分点')+'　最大回撤 '+pct(p.drawdown):'资料不足'),'note');
      }
      add(detail,'p','按信号后首个可得且可交易的收盘价模拟。缺停牌或封板资料时仅作价格代理，区间收益未扣费用。','note');
    }
  }
  function render(key) {
    const d=archive[key];
    document.querySelectorAll('nav button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.market===key));
    screen.replaceChildren();
    const diagnostic=d.scope==='diagnostic-synthetic-members-and-clocks';
    add(screen,'p',diagnostic?'冻结日线 · 合成分组与模拟时钟 · 仅验证程序，不能判断实际命中率':'影子研究 · 历史回放 · 未送达','note');
    const diagnostics=fold(screen,'查看内部输入和状态日志');
    const tools=add(diagnostics,'div',null,'tools');
    add(tools,'span',pool[key]+'观察日');
    const current=add(diagnostics,'section',null,'outlook');
    choose(tools,'观察日',d.days.map((day,i)=>[i,day]).reverse(),d.days.length-1,i=>snapshot(current,d.screens[i]));
    const panel=add(diagnostics,'section',null,'annual');
    add(panel,'h3','回归样本日志');
    add(panel,'p',d.days[0]+' 至 '+d.days.at(-1)+'　'+d.days.length+' 期　'+d.waves.length+' 段观察','note');
    add(screen,'p',d.days.length+' 期输入 · '+d.waves.length+' 条观察日志 · 仅供程序排错','note');
    const picker=add(panel,'div',null,'tools');
    const history=add(panel,'div',null,'history-body');
    const waves=[...d.waves].sort((a,b)=>b.last.localeCompare(a.last)||b.start.localeCompare(a.start));
    if(waves.length) choose(picker,'选择波次',waves.map((w,i)=>[i,w.name+'　'+w.start+' 至 '+w.last+'　'+phase[w.phase]]),0,i=>wave(history,waves[i],d));
    else add(history,'p','尚无波次。','muted');
    const review=fold(panel,'提醒、误报与漏报');
    const r=d.review;
    add(review,'p','共 '+r.alerts+' 次提醒，'+r.unconfirmed+' 次未确认，'+r.false+' 次未提前命中，'+r.unknown+' 次待评估。未确认与未命中可重叠。','note');
    add(review,'p','已知漏报 '+r.missed.length+' 次，另有 '+r.unknown_anchors+' 个爆发点缺少完整评估窗口。','note');
    const names=new Map(d.waves.map(w=>[w.id.split('/')[1],w.name]));
    const list=add(review,'ol',null,'stages');
    [...r.signals,...r.missed].sort((a,b)=>b.session.localeCompare(a.session)).forEach(item=>{
      add(list,'li',item.session+'　'+(names.get(item.id)||item.id)+'　'+(label[item.result]||'漏报')+
        (item.lead?' '+item.lead+' 期':'')+(item.confirmed===false?' · 未确认':''));
    });
    if(key==='CN') {
      const wafer=fold(panel,'2027 观察池 · 半导体硅片涨价');
      add(wafer,'p','1 月 1 日人工列入，独立于历史回放。仅观察 '+d.wafer.issuers.join('、')+'，未达到五个独立主体。');
      add(wafer,'p','长协价格、产能利用率、季度扣非利润按产品和期间分别取证。缺少同口径数据时不判断涨价兑现。','note');
      if(d.wafer.proof) {
        for(const [kind,caption] of [['contracts','长协与售价'],['operations','产能与出货'],['earnings','季度扣非与分部利润']]){
          const rows=d.wafer.proof[kind];
          add(wafer,'h4',caption+(rows.length?'':' · 待核实'));
          for(const r of rows){
            const text=r.issuer+' · '+r.period_start+' 至 '+r.period_end+' · '+r.basis+' · '+
              r.value.toLocaleString('zh-CN')+' '+r.unit+' · '+(r.disclosed_on||r.disclosed_at)+' 披露';
            const detail=add(wafer,'p',text,'note');
            add(detail,'a',' 查看原文').href=r.url;
          }
        }
        add(wafer,'p','本地取证 '+d.wafer.received+'，与历史回放分开。','note');
      }
      add(wafer,'a','查看候选定义').href=d.wafer.source;
      const a=add(panel,'section',null,'review');
      const h=d.archive;
      window.radarAudit.render(a,h,(body,e,start,last,name)=>{
        chart(body,{name,start,last,move:e.move.map(v=>v/100),relative:e.rel.map(v=>v/100),marks:[]},h.dates);
      });
      for(const c of d.comparisons) {
        const row=fold(panel,c.name+'　'+c.start+' 至 '+c.last);
        const body=add(row,'div',null,'history-body');
        row.ontoggle=()=>{
          if(!row.open)return;
          body.replaceChildren();
          add(body,'p','与沪深 300 对照。'+(c.name.includes('中证')?'中证指数发布日起计算。':
            '腾讯前复权，双股每日等权，停牌前后分开计算。')+'此区间用于查证，起止日不代表自动发现或退出。','note');
          chart(body,c,c.dates);
        };
      }
    }
    const manual=fold(panel,'同期人工观察 · '+d.manual.length+' 个主题');
    add(manual,'p','已知案例仅作对照，不参与自动识别和计分。','note');
    for(const story of d.manual) {
      const item=fold(manual,story.name);
      for(const w of story.waves) for(const f of w.facts) {
        const p=add(item,'p',f.day+'　'+f.detail+' ','note');
        for(const url of f.links) if(/^https:\/\//.test(url)) {
          const a=add(p,'a',' 来源 ');
          a.href=url; a.rel='noreferrer noopener'; a.target='_blank';
        }
      }
    }
  }
  document.querySelectorAll('nav button').forEach(b=>b.onclick=()=>{location.hash=b.dataset.market;});
  const change=()=>render(Object.hasOwn(archive,location.hash.slice(1))?location.hash.slice(1):'CN');
  window.addEventListener('hashchange',change);
  change();
})();
