#!/usr/bin/env python3
"""Daily A-share market radar. Read public pages, validate dates and coverage, publish derived summaries only."""
import argparse
from collections import Counter
import json
import math
import re
import time
from datetime import datetime, date, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urljoin, urlparse, quote
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo
from lxml import html

from radar_core import VERSION, current, load_panel, read_public, sessions
from radar_crypto import public_scan, public_table

TETE = 'https://www.tetegu.cn/concept/'
CFI = 'https://quotedx.cfi.cn/data_ndkA0A1934A1935A36.html'
TZ = ZoneInfo('Asia/Shanghai')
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
    time.sleep(1)
    return html.fromstring(raw.decode('utf-8','strict'))
def concept_page(doc):
    ds=doc.xpath('//*[normalize-space(text())="数据日期"]/following-sibling::*[1]/text()')
    if len(ds)!=1 or not re.fullmatch(r'20\d\d-\d\d-\d\d',ds[0].strip()): raise ValueError('missing concept data date')
    ds=ds[0].strip()
    p= re.search(r'共\s*(\d+)\s*个板块\s*·\s*第\s*(\d+)\s*/\s*(\d+)\s*页',txt(doc))
    if not p: raise ValueError('missing page coverage')
    total,page,pages=map(int,p.groups())
    table=doc.xpath('//table[.//th[contains(.,"今日涨幅")] and .//th[contains(.,"涨/跌")]]')
    if len(table)!=1:raise ValueError('unexpected concept table')
    heads=[txt(e) for e in table[0].xpath('.//tr[1]/th')]
    required=['排名 / 板块','成分股','今日涨幅','涨/跌']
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
        rank_nodes=cells[0].xpath('./span[contains(@class,"rk")]')
        if len(rank_nodes)!=1 or not txt(rank_nodes[0]).isdigit(): raise ValueError('missing source row rank')
        out.append({'source_rank':int(txt(rank_nodes[0])),'id':link,'name':name,'n':int(n) if n is not None else None,'r1':num(v['今日涨幅']),'breadth':breadth,'up':up,'down':down,'style':bool(STYLE.search(name))})
    return ds,total,page,pages,out

def stock_page(doc,period):
    table=doc.xpath('//table[@id="tabData"]')
    if len(table)!=1:raise ValueError('stock table missing')
    headline=[txt(e) for e in doc.xpath('//*[contains(text(),"涨跌榜 - 复权计算(")]')]
    prefix={'day':'日','5day':'5日','month':'月'}[period]
    dayheadline=[s for s in headline if re.search(r'(?<!\d)'+prefix+r'涨跌榜 - 复权计算\(',s)]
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

def constituents(doc, ds, sid, members, stocks):
    """Intersect two public membership lists with the independently dated CFI 5-session leaders."""
    if not doc.xpath(f'//*[contains(text(),"板块涨跌幅（{ds}）")]'):
        raise ValueError('theme detail date mismatch')
    badge = doc.xpath('//div[@class="badge"]')
    if len(badge)!=1 or re.findall(r'BK\d+', txt(badge[0])) != [sid.split('.')[1]]:
        raise ValueError('board ID mismatch')
    tables = doc.xpath('//table[.//th[contains(.,"股票")] and .//th[contains(.,"涨跌幅")]]')
    if len(tables)!=1:
        raise ValueError('invalid constituent table')
    visible = {}
    for tr in tables[0].xpath('.//tr[td]'):
        cells = tr.xpath('./td')
        if len(cells) != 8:
            raise ValueError('invalid constituent columns')
        mat = re.fullmatch(r'(.+?)\s+(\d{6})', txt(cells[1]))
        if mat:
            visible[mat[2]] = num(txt(cells[4]))
    other = {r['f12'] for r in members['data']['diff']}
    common = visible.keys() & other
    if len(common)<3:
        raise ValueError('inadequate constituent overlap')
    # Membership only. Never import prices or forward ranks from an undated live list.
    selected = [r for r in stocks if r['code'] in common and visible[r['code']] and r['end']
                and abs(visible[r['code']] - r['end']) < .011]
    return {'id': sid, 'overlap': len(common), 'stocks': selected[:3]}


def verify_candidates(rows, ds, stocks):
    verified = []
    for row in rows[:3]:
        code = row['id'].split('.')[1]
        try:
            detail = fetch(urljoin(TETE, quote(row['name'])+'/'))
            url = ('https://push2.eastmoney.com/api/qt/clist/get?pn=1&pz=100&po=1&np=1'
                   f'&fltt=2&invt=2&fid=f12&fs=b:{code}&fields=f12,f13,f14,f2,f3,f104,f105')
            members = json.loads(read_public(url))
            result = constituents(detail, ds, row['id'], members, stocks)
            verified.append(dict(result, name=row['name']))
        except (OSError, KeyError, TypeError, IndexError, ValueError) as exc:
            print('Optional member check unavailable:', code, str(exc)[:120])
            verified.append({'id': row['id'], 'name': row['name'], 'stocks': [], 'overlap': None})
    return verified


def broad_market(ds):
    # Preserve the broad daily discovery screen. No vendor multi-day fields enter a score.
    stamp, total, page, pages, rows = concept_page(fetch(TETE))
    if stamp!=ds or page!=1 or not 1<=pages<=25 or total<300:
        raise ValueError(f'unexpected concept coverage or date {stamp}, expected {ds}')
    for i in range(2, pages+1):
        data = concept_page(fetch(TETE+f'?page={i}'))
        if data[:4]!=(ds,total,i,pages):
            raise ValueError(f'mixed dates/page coverage at page {i}')
        rows.extend(data[4])
    if sorted(r['source_rank'] for r in rows)!=list(range(1,total+1)):
        raise ValueError('incomplete or duplicated page row coverage')
    counts = Counter(r['id'] for r in rows)
    clean = [r for r in rows if counts[r['id']]==1]
    if total-len(clean)>max(2,total*.01):
        raise ValueError('excess ambiguous concept IDs')
    usable = [r for r in clean if (r['n'] or 0)>=5 and r['r1'] is not None and r['breadth'] is not None]
    if len(usable)<total*.6:
        raise ValueError('inadequate coverage')
    leaders = sorted((r for r in usable if not r['style']), key=lambda r: (-r['r1'],r['id']))
    return {'total': total, 'count': len(usable), 'rows': leaders[:20]}


def stock_ranks(ds, starts):
    stock = {}
    for period in ('day','5day','month'):
        url = CFI if period=='day' else CFI+'?ctype='+period
        windows, rr = stock_page(fetch(url),period)
        if windows[-1]!=ds or (period=='5day' and windows[0]!=starts['5']):
            raise ValueError(f'wrong stock dates for {period}: {windows}')
        stock[period] = {'from': windows[0] if len(windows)>1 else None, 'to': ds, 'url': url,
                         'ranked_page_size': len(rr),
                         'rows': [dict(r,provider_rank=i) for i,r in enumerate(rr,1) if not r['risk']][:20]}
    return stock


def closed_day(market, now):
    local = now.astimezone(TZ if market=='CN' else ZoneInfo('America/New_York'))
    # Early closes are treated conservatively. The CN stock source must confirm 15:00.
    d = local.date()
    if local.hour < (15 if market=='CN' else 16):
        d -= timedelta(days=1)
    return sessions(market, d.isoformat())[-1]


def refresh(old, ds, now, crypto_scan=None):
    if old and old.get('schema') not in (1, 2):
        raise ValueError('unsupported snapshot schema')
    if ds != closed_day('CN', now):
        raise ValueError(f'{ds} is not the most recent completed CN session')
    if old.get('date', '') >= ds:
        return None
    markets = {}
    for key in ('CN','US'):
        end = ds if key=='CN' else closed_day('US', now)
        days, panel = load_panel(key, end)
        markets[key] = current(key, days, panel)
        prev = old.get('markets', {}).get(key, {})
        if end < prev.get('date', ''):
            raise ValueError(f'{key} snapshot would regress')
        if old.get('version') == VERSION and prev.get('date') == days[-2]:
            ranks = {x['id']:x['rank'] for x in prev['rows']}
            if ranks.keys() == {x['id'] for x in markets[key]['rows']}:
                for r in markets[key]['rows']:
                    r['delta'] = ranks[r['id']] - r['rank']
    broad = broad_market(ds)
    stock = stock_ranks(ds, markets['CN']['from'])
    leaders = verify_candidates(markets['CN']['rows'], ds, stock['5day']['rows'])
    if crypto_scan:
        scan = public_scan(json.loads(Path(crypto_scan).read_text(encoding='utf-8')))
        if not scan or not 0 <= now.timestamp()*1000-scan[0] <= 24*3600000:
            raise ValueError('missing or stale public crypto scan')
        markets['crypto'] = public_table(scan)
        if markets['crypto']['date'] < old.get('markets',{}).get('crypto',{}).get('date',''):
            raise ValueError('crypto scan would regress')
    elif 'crypto' in old.get('markets', {}):
        markets['crypto'] = old['markets']['crypto']
    history = list(old.get('history', []))
    history.append({'date': ds, 'version': VERSION, 'markets': {
        k: {'date': markets[k]['date'], 'rank': [r['id'] for r in markets[k]['rows']],
            'alerts': [r['id'] for r in markets[k]['rows'] if r['age']==0]} for k in ('CN','US')}})
    return {'schema': 2, 'version': VERSION, 'date': ds, 'checked_at': now.isoformat(timespec='seconds'),
            'markets': markets, 'broad': broad, 'stock': stock, 'leaders': leaders, 'history': history[-250:]}


def main(args):
    output = Path(args.output)
    if Path(__file__).resolve().parents[1] in output.resolve().parents or output.name == 'market-radar.json':
        raise ValueError('research output must be outside the repository and separate from V1')
    original = output.read_bytes() if output.exists() else None
    old = json.loads(original) if original is not None else {}
    now = datetime.now(TZ)
    data = refresh(old, args.expected_date or closed_day('CN', now), now, args.crypto_scan)
    if data is None:
        print('No new session, retained', old['date'])
        return
    content = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(',',':'))+'\n'
    output.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile('w', dir=output.parent, encoding='utf-8', delete=False) as handle:
        tmp = Path(handle.name)
        handle.write(content)
    try:
        if (output.read_bytes() if output.exists() else None) != original:
            raise ValueError('snapshot changed during refresh, reload before retrying')
        tmp.replace(output)
    finally:
        tmp.unlink(missing_ok=True)
    print('Validated', data['date'], 'CN and US, discovery universe', data['broad']['count'])


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--output', required=True, help='private shadow file outside checkout')
    parser.add_argument('--expected-date', help='most recently completed Shanghai trading date')
    parser.add_argument('--crypto-scan', help='optional local v4 scan, only its public market subset is exported')
    main(parser.parse_args())
