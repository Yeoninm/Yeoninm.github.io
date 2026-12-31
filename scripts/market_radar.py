#!/usr/bin/env python3
"""Daily A-share market radar. Read public pages, validate dates and coverage, publish derived summaries only."""
import argparse
from collections import Counter
import json
import math
import re
import time
from datetime import datetime, date
from pathlib import Path
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo
from lxml import html

TETE = 'https://www.tetegu.cn/concept/'
CFI = 'https://quotedx.cfi.cn/data_ndkA0A1934A1935A36.html'
TZ = ZoneInfo('Asia/Shanghai')
WEIGHTS = {'r1': 0.15, 'r5': 0.40, 'r20': 0.25, 'breadth': 0.10, 'flow_per_member': 0.10}
DAY = re.compile(r'(20\d{2})年(\d{1,2})月(\d{1,2})日')
STYLE = re.compile(r'重仓|持股|昨日|今日|连板|低市盈率|低市净率|高股息|价值股|大盘股|小盘股|权重股|白马股|茅指数|^HS300|^沪深300|^上证\d|^中证\d|^科创\d|^深证\d|^创业板\d|行业龙头|融资融券|股通|次新股|ST板块')
def num(s):
    try:
        x=float(s.replace('%','').replace('亿','').replace(',','').strip())
        return x if math.isfinite(x) else None
    except (ValueError, AttributeError):
        return None
def txt(el):
    return ' '.join(el.text_content().split())
def fetch(url):
    if urlparse(url).scheme!='https' or urlparse(url).hostname not in ('www.tetegu.cn','quotedx.cfi.cn'):
        raise ValueError('unapproved public data URL')
    # No login, cookies, challenge solving, high-frequency requests, or retries on access denial.
    req=Request(url,headers={'User-Agent':'LiminMarketRadar/1.0 (daily public research; limited derived rankings)'})
    with urlopen(req,timeout=22) as r:
        if urlparse(r.geturl()).hostname != urlparse(url).hostname:
            raise ValueError('unexpected redirect')
        raw=r.read(3_000_001)
    if len(raw)>3_000_000: raise ValueError('response too large')
    time.sleep(0.5)
    return html.fromstring(raw.decode('utf-8','strict'))
def concept_page(doc):
    ds=doc.xpath('//*[normalize-space(text())="数据日期"]/following-sibling::*[1]/text()')
    if len(ds)!=1 or not re.fullmatch(r'20\d\d-\d\d-\d\d',ds[0].strip()): raise ValueError('missing concept data date')
    ds=ds[0].strip()
    p= re.search(r'共\s*(\d+)\s*个板块\s*·\s*第\s*(\d+)\s*/\s*(\d+)\s*页',txt(doc))
    if not p: raise ValueError('missing page coverage')
    total,page,pages=map(int,p.groups())
    table=doc.xpath('//table[.//th[contains(.,"近5日")] and .//th[contains(.,"近20日")]]')
    if len(table)!=1:raise ValueError('unexpected concept table')
    heads=[txt(e) for e in table[0].xpath('.//tr[1]/th')]
    required=['排名 / 板块','成分股','今日涨幅','近5日','近20日','5日净流入','涨/跌']
    if not all(a in heads for a in required): raise ValueError(f'concept schema changed: {heads}')
    out=[]
    for tr in table[0].xpath('.//tr[td]'):
        cells=tr.xpath('./td')
        if len(cells)!=len(heads):raise ValueError('bad theme row')
        v=dict(zip(heads,map(txt,cells)))
        links=cells[0].xpath('./a[@href]')
        if len(links)!=1:raise ValueError('theme link missing')
        link=links[0].get('href')
        if not link.startswith('/concept/') or len(link)>300:raise ValueError('bad theme link')
        name=txt(links[0])
        n=num(v['成分股'])
        counts=re.fullmatch(r'(\d+)\s*/\s*(\d+)',v['涨/跌'])
        up,down=map(int,counts.groups()) if counts else (None,None)
        breadth=(up/(up+down)*100 if n and up is not None and 0<up+down<=n else None)
        flow=num(v['5日净流入'])
        rank_nodes=cells[0].xpath('./span[contains(@class,"rk")]')
        if len(rank_nodes)!=1 or not txt(rank_nodes[0]).isdigit(): raise ValueError('missing source row rank')
        out.append({'source_rank':int(txt(rank_nodes[0])),'id':link,'name':name,'n':int(n) if n is not None else None,'r1':num(v['今日涨幅']),'r5':num(v['近5日']),'r20':num(v['近20日']),'breadth':breadth,'up':up,'down':down,'flow5':flow,'flow_per_member':flow/n if flow is not None and n and n>0 else None,'style':bool(STYLE.search(name))})
    return ds,total,page,pages,out

def percentile(rows,key):
    """Midrank percentile; ties share identical rank; axis values increase with strength."""
    a=sorted((r[key],r['id']) for r in rows)
    result={}
    i=0
    while i<len(a):
        j=i+1
        while j<len(a) and a[j][0]==a[i][0]:j+=1
        value=100*((i+j-1)/2)/(len(a)-1) if len(a)>1 else 50
        for _,k in a[i:j]:result[k]=value
        i=j
    return result
def score_themes(rows, old_ranks, previous_count=None):
    eligible=[r for r in rows if r['n'] is not None and r['n']>=5 and all(r[k] is not None for k in WEIGHTS)]
    if len(eligible)<max(100,len(rows)*0.6):
        raise ValueError(f'insufficient complete concepts {len(eligible)}/{len(rows)}')
    # Separate style flags from score; no preferences or manual theme selection enter the ranking.
    p={k:percentile(eligible,k) for k in WEIGHTS}
    for r in eligible:
        r['p5']=round(p['r5'][r['id']],2);r['p20']=round(p['r20'][r['id']],2)
        r['score']=round(sum(w*p[k][r['id']] for k,w in WEIGHTS.items()),2)
    eligible.sort(key=lambda r:(-r['score'],-r['r5'],r['id']))
    for i,r in enumerate(eligible,1):
        r['rank']=i
        old=old_ranks.get(r['id'])
        # Do not compare raw rank when universe size changes by >10%.
        r['rank_delta']=old-i if isinstance(old,int) and previous_count and abs(len(eligible)/previous_count-1)<=0.1 else None
        if r['p5']>=90 and r['r5']>=2 and r['r1']>=0.5 and r['breadth']>=60 and (r['p20']<90 or (r['rank_delta'] is not None and r['rank_delta']>=50)):
            r['stage']='新启动观察'
        elif r['p5']>=80 and r['p20']>=80 and r['r5']>0: r['stage']='持续强势'
        elif r['p20']>=80 and (r['p5']<60 or r['breadth']<40):r['stage']='高位分化'
        else:r['stage']='观察'
    return eligible

def stock_page(doc,period):
    table=doc.xpath('//table[@id="tabData"]')
    if len(table)!=1:raise ValueError('stock table missing')
    headline=[txt(e) for e in doc.xpath('//*[contains(text(),"涨跌榜 - 复权计算(")]')]
    prefix={'day':'日','5day':'5日','month':'月'}[period]
    dayheadline=[s for s in headline if prefix+'涨跌榜 - 复权计算(' in s]
    if len(dayheadline)!=1:raise ValueError(f'wrong stock window {period}')
    matches=DAY.findall(dayheadline[0])
    ds=[date(int(y),int(m),int(d)).isoformat() for y,m,d in matches]
    if len(ds)!=(1 if period=='day' else 2):raise ValueError('missing dated stock window')
    if period=='day' and '15:00' not in dayheadline[0]:
        raise ValueError('not confirmed closing stock data')
    headers=[txt(e) for e in table[0].xpath('.//tr[1]/th|.//tr[1]/td')]
    if len(headers)!=7 or not headers[2].startswith(prefix+'涨幅'):raise ValueError(f'wrong stock columns {headers}')
    rows=[]
    for tr in table[0].xpath('.//tr[td]')[1:]:
        cells=tr.xpath('./td')
        if len(cells)!=7:raise ValueError('bad stock row')
        code,name,ret,start,end,_,industry=map(txt,cells)
        if not re.fullmatch(r'\d{6}',code):raise ValueError('bad stock code')
        value=num(ret)
        if value is None:continue
        rows.append({'code':code,'name':name,'ret':value,'start':num(start),'end':num(end),'industry':industry,'risk':bool(re.search(r'ST|退市|^N\s|^C\s',name,re.I))})
    if len(rows)<50 or len({r['code'] for r in rows})!=len(rows) or any(a['ret']<b['ret'] for a,b in zip(rows,rows[1:])):raise ValueError('stock sort/coverage validation failed')
    return ds,rows

def leaders(doc,ds):
    if not doc.xpath(f'//*[contains(text(),"板块涨跌幅（{ds}）")]'):raise ValueError('theme detail date mismatch')
    tables=doc.xpath('//table[.//th[contains(.,"股票")] and .//th[contains(.,"涨跌幅")]]')
    if len(tables)!=1:raise ValueError('invalid theme constituent table')
    rows=[]
    for tr in tables[0].xpath('.//tr[td]'):
        cells=tr.xpath('./td')
        if len(cells)!=8:continue
        namecode=txt(cells[1]); mat=re.fullmatch(r'(.+?)\s+(\d{6})',namecode)
        if mat and num(txt(cells[3])) is not None:
            name,code=mat.groups()
            rows.append({'name':name,'code':code,'r1':num(txt(cells[3])),'flow':num(txt(cells[5]))})
    if len(rows)<3:return []
    if any(a['r1']<b['r1'] for a,b in zip(rows,rows[1:])):raise ValueError('theme constituent sort changed')
    return rows[:3]

def summarize(r):
    return {k:r.get(k) for k in ('id','name','n','r1','r5','r20','breadth','up','down','flow5','score','rank','rank_delta','stage','style')}
def main(args):
    output=Path(args.output)
    old=json.loads(output.read_text()) if output.exists() else {}
    if old and old.get('schema')!=1:raise ValueError('unsupported snapshot schema')
    first=concept_page(fetch(TETE));ds,total,page,pages,rows=first
    today=datetime.now(TZ).date()
    if date.fromisoformat(ds)>today:raise ValueError('future source date')
    if args.expected_date and ds!=args.expected_date:raise ValueError(f'data is {ds}, expected {args.expected_date}')
    if old.get('date','')>=ds:
        print(f'No new closed-session theme data: {ds}, retained {old["date"]}');return
    if page!=1 or pages>25 or total<300:raise ValueError('unexpected theme universe')
    for i in range(2,pages+1):
        x=concept_page(fetch(TETE+f'?page={i}'))
        if x[:4]!=(ds,total,i,pages):raise ValueError(f'mixed dates/page coverage at page {i}: {x[:4]}')
        rows.extend(x[4])
    if len(rows)!=total or sorted(r['source_rank'] for r in rows)!=list(range(1,total+1)):raise ValueError('incomplete or duplicated page row coverage')
    counts=Counter(r['id'] for r in rows)
    # Source can contain different concept definitions with the same link/name. Exclude all ambiguous rows; do not merge.
    clean=[r for r in rows if counts[r['id']]==1]
    ambiguity_count=total-len(clean)
    if ambiguity_count>max(2,total*0.01):raise ValueError('excess ambiguous concept IDs')
    rows=clean
    ranked=score_themes(rows,old.get('rank_index',{}),old.get('scored_count'))
    # Store only top summaries and derived rank index for momentum comparisons, not raw provider universe.
    pick=lambda key,include_style=False:[summarize(r) for r in sorted((x for x in ranked if x[key] is not None and (include_style or not x['style'])),key=lambda x:(-x[key],x['id']))[:20]]
    new=[summarize(r) for r in ranked if r['stage']=='新启动观察' and not r['style']][:20]
    top=[summarize(r) for r in ranked if not r['style']][:20]
    leaders_data=[]
    shortlist=[]
    for candidates in (new, pick('r5')):
        group=[]
        for t in candidates:
            alias=re.sub(r'[ⅠⅡⅢⅣ]+$','',t['name'])
            if any(re.sub(r'[ⅠⅡⅢⅣ]+$','',x['name'])==alias for x in shortlist+group):continue
            group.append(t)
            if len(group)==3:break
        shortlist.extend(group)
    for t in shortlist:
        try:
            stocks=leaders(fetch(urljoin(TETE,t['id'])),ds)
            leaders_data.append({'id':t['id'],'name':t['name'],'stocks':stocks,'status':'ok' if stocks else 'unavailable'})
        except Exception as ex:
            print('Constituents unavailable:',t['name'],str(ex)[:180])
            leaders_data.append({'id':t['id'],'name':t['name'],'stocks':[],'status':'unavailable'})
    stock={}
    for period in ('day','5day','month'):
        url=CFI if period=='day' else CFI+'?ctype='+period
        windows,rr=stock_page(fetch(url),period)
        if windows[-1]!=ds:raise ValueError(f'different stock date {period}: {windows[-1]} vs {ds}')
        # Provider page already ranks globally. Retain source order and filter risk-labeled names only after ranking.
        stock[period]={'from':windows[0] if len(windows)>1 else None,'to':ds,'url':url,'ranked_page_size':len(rr),'rows':[dict(r,provider_rank=i) for i,r in enumerate(rr,1) if not r['risk']][:20]}
    hist=old.get('history',[])
    hist.append({'date':ds,'top':[{'name':r['name'],'score':r['score'],'r5':r['r5'],'r20':r['r20']} for r in top[:10]],'emerging':[{'name':r['name'],'score':r['score'],'r5':r['r5']} for r in new[:10]]})
    snapshot={'schema':1,'date':ds,'checked_at':datetime.now(TZ).isoformat(timespec='seconds'),'source':TETE,'total_count':total,'unique_count':len(rows),'ambiguity_count':ambiguity_count,'scored_count':len(ranked),'style_count':sum(r['style'] for r in ranked),'weights':WEIGHTS,'top':top,'top_all':[summarize(r) for r in ranked[:20]],'emerging':new,'emerging_all':[summarize(r) for r in ranked if r['stage']=='新启动观察'][:20],'rank_1':pick('r1'),'rank_1_all':pick('r1',True),'rank_5':pick('r5'),'rank_5_all':pick('r5',True),'rank_20':pick('r20'),'rank_20_all':pick('r20',True),'leaders':leaders_data,'stock':stock,'rank_index':{r['id']:r['rank'] for r in ranked},'history':hist[-60:]}
    output.parent.mkdir(parents=True,exist_ok=True)
    tmp=output.with_suffix('.tmp')
    tmp.write_text(json.dumps(snapshot,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8');tmp.replace(output)
    print(f'Validated {ds}, source rows {total}, ambiguous rows {ambiguity_count}, scored {len(ranked)}, {len(new)} emerging. Top: '+', '.join(f"{r['name']} {r['score']}" for r in top[:5]))
    print('Emerging: '+', '.join(f"{r['name']} {r['r5']}%" for r in new[:5]))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',default='assets/data/market-radar.json')
    parser.add_argument('--expected-date',help='reject data not from this session (YYYY-MM-DD)')
    main(parser.parse_args())
