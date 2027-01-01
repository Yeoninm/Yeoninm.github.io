// Compare archive boundaries without changing the source events, thresholds or seat counts.
(() => {
  'use strict';
  const links={
    disclosure:'https://dataclouds.cninfo.com.cn/shgonggao/investor/2026/20260423/e49327a7ae3b4b1fab617334827c404e.PDF',
    may:'https://static.cninfo.com.cn/finalpage/2026-05-15/1225307166.PDF',
    june:'https://static.cninfo.com.cn/finalpage/2026-06-26/1225388710.PDF',
    second:'https://static.cninfo.com.cn/finalpage/2026-06-09/1225358583.PDF',
    two:'https://static.cninfo.com.cn/finalpage/2026-06-12/1225366132.PDF',
    meeting:'https://roadshow.sseinfo.com/activityDetails/41642',
    comment:'https://www.stcn.com/article/detail/4195152.html',
    grain:'https://fund.10jqka.com.cn/20260818/c679038023.shtml',
    crop:'https://news.10jqka.com.cn/20260817/c679016891.shtml',
    space:'https://www.cls.cn/detail/2267486',
    pv:'https://www.stcn.com/article/detail/3627695.html',
    plan:'https://www.shanghai.gov.cn/gwk/search/content/96dc7fe4e44e4dcf90b6fcc411bef863',
    oct:'https://finance.eastmoney.com/news/11139%2C202610293913662696.html',
    index:'https://oss-ch.csindex.com.cn/static/html/csindex/public/uploads/indices/detail/files/zh_CN/932720factsheet.pdf'
  };
  const notes=[
    ['六氟化钨 · 产业进展','工业气体覆盖多种产品。六氟化钨（WF₆）仅核到中船特气与中巨芯两家，六氟化硫（SF₆）单列。两家公司不足五个独立主体，不能据此确认主线。',[
      ['4/23','中船特气披露六氟化钨业务。','disclosure'],
      ['5/15','公司提示 4/3 至 5/14 的股价波动风险，客户洽谈仍待订单落实。','may'],
      ['6/9、6/12','中巨芯披露产品与产能，提示长期或大额订单尚待签署。','second','two'],
      ['6/26','中船特气复牌。公告的 5/11 至 6/25 前复权涨幅属于单股，6/23 至 6/25 停牌。','june'],
      ['9/22','业绩说明会仍在讨论供需。该日仅作产业证据节点，股价退出日期须另算。','meeting','comment']
    ]],
    ['粮食与种业 · 两种结束日期','粮食概念从 8/18 入选，9/15 退出。9/1 至 9/10 是集中报道的 8 个交易日，9/10 标记新闻退潮。',[
      ['8/17、8/18','粮食与种业已有集中上涨报道。','crop','grain']
    ]],
    ['商业航天与太空光伏 · 分开追踪','通达信商业航天（880548）在原始板块池内，本期 635 段规则回放中未入选。1/8 至 1/13 仅是一段报道，1/23 和 10/29 还有扩散记录。中证商业航天 932720 从发布日 10/26 起单列，1 月无该指数的实时历史。',[
      ['1/23','商业航天和太空光伏同时活跃。同一催化不重复占席。','space'],
      ['2/3','光伏产业另有扩散报道。BC 电池的规则波次只描述该板块。','pv'],
      ['10/26','上海发布行动方案。中证商业航天指数同日发布。','plan','index'],
      ['10/29','商业航天再次活跃，缺乏独立确认时保留观察。','oct']
    ]]
  ];
  const fmt=n=>(n>0?'+':'')+(n/100).toFixed(1);
  function add(root,tag,value,cls) {
    const el=document.createElement(tag);
    if(value!=null)el.textContent=value;
    if(cls)el.className=cls;
    root.append(el);
    return el;
  }
  function screen(d) {
    if(d.market!=='CN'||d.schema!=='r5-raw/life-1'||d.events.length!==635||d.size!==401)throw Error('archive version');
    return d.events.map(e=>{
      const n=e.move.length;
      return {e,n,name:d.names[e.code],start:d.dates[e.at],last:d.dates[e.at+n-1],
              selected:n>=20&&e.move.at(-1)>=1000&&e.rel.at(-1)>=1000};
    }).filter(r=>r.selected||['880734','880626'].includes(r.e.code));
  }
  function render(root,d,chart) {
    const rows=screen(d);
    const selected=rows.filter(r=>r.selected);
    if(selected.length!==12||rows.some(r=>!r.last||r.e.reason!=='ended'))throw Error('unverified periods');
    root.replaceChildren();
    add(root,'h4','2026 年板块回放');
    add(root,'p','从 635 段旧规则记录中筛出 12 段，另列工业气体的其他波次和粮食概念。日期从入选算到退出，只反映价格规则。','note');
    const filter=add(root,'details',null,'method');
    add(filter,'summary','如何选取这 12 段');
    add(filter,'p','通达信 401 个板块。至少 20 个交易日、累计涨幅至少 10%、超额至少 10 个百分点。只用于事后查漏，不参与当时判断或估算全市场命中率。','note');
    const heading=add(root,'div',null,'axis year-grid');
    add(heading,'span','板块');
    const months=add(heading,'div',null,'months');
    for(let i=1;i<=12;i++)add(months,'span',i);
    add(heading,'span','规则区间');
    const ordered=selected.concat(rows.filter(r=>!r.selected));
    const offset=s=>(Date.parse(s)-Date.parse('2026-01-01'))/86400000;
    for(const {e,name,n,start,last,selected} of ordered){
      if(e===ordered[12]?.e)add(root,'p','其他相关波次','note');
      const row=add(root,'details',null,'story');
      row.dataset.period=e.code+'-'+start;
      row.dataset.screened=String(selected);
      const summary=add(row,'summary',null,'year-grid');
      const title=add(summary,'span',null,'story-name');
      add(title,'strong',name);
      add(title,'small',e.code+' · '+n+' 日');
      const band=add(summary,'span',null,'band');
      band.setAttribute('aria-hidden','true');
      const bar=add(band,'i',null,'run');
      bar.style.left=(offset(start)*100/365)+'%';
      bar.style.width=((offset(last)-offset(start)+1)*100/365)+'%';
      const end=add(summary,'span',null,'ranges');
      add(end,'span',start.slice(5).replace('-','/')+' – '+last.slice(5).replace('-','/'));
      add(end,'small','入选至退出');
      const box=add(row,'div',null,'story-body');
      const detail=e.code==='880734'?'工业气体为宽板块。电子特气的 6/4 至 6/12 共 7 日仅为同期观察。':
        e.code==='880626'?'9/10 新闻退潮，9/15 规则退出。':e.code==='880684'?'只跟踪 BC 电池，无法代表全部太空光伏。':'';
      if(detail)add(box,'p',detail,'note');
      add(box,'p','涨幅 '+fmt(e.move.at(-1))+'%　超额 '+fmt(e.rel.at(-1))+' 个百分点　最大回撤 '+fmt(e.dd)+'%','note');
      const body=add(box,'div',null,'history-body');
      row.ontoggle=()=>{if(row.open){body.replaceChildren();chart(body,e,start,last,name);}};
    }
    add(root,'h4','产业证据与价格边界');
    for(const [name,note,facts] of notes){
      const section=add(root,'details',null,'replay');
      add(section,'summary',name);
      add(section,'p',note,'note');
      for(const [day,text,...ids] of facts){
        const p=add(section,'p',day+'　'+text,'note');
        ids.forEach((id,i)=>{add(p,'a',' 来源'+(ids.length>1?i+1:'')).href=links[id];});
      }
    }
  }
  window.radarAudit={render,screen};
})();
