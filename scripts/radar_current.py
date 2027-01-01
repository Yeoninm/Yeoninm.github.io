"""Validate and append one public manual assessment. Never writes the V1 snapshot."""
import argparse
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from urllib.parse import unquote, urlsplit
from unicodedata import normalize
from zoneinfo import ZoneInfo

from radar_contract import CLOSE, close, stamp
from radar_core import sessions
from radar_observations import us_close

SCHEMA = 'radar.current/1'
STAGES = {'启动','增强','延续','高位延续','分化','接力','退潮','结束'}
ROLES = {'产业核心','资金龙头'}
# Mirror the audited public host list and rejected markers in assets/radar-current.js.
PUBLIC_HOSTS=frozenset("""github.com finance.eastmoney.com www.cls.cn www.stcn.com www.yicai.com
web.ifzq.gtimg.cn qt.gtimg.cn disc.static.szse.cn static.cninfo.com.cn www.cninfo.com.cn
star.sse.com.cn www.sse.com.cn www.szse.cn www.csindex.com.cn www.ssga.com
www.whitehouse.gov www.sec.gov www.nyse.com www.nasdaq.com stockanalysis.com www.reuters.com
data-api.binance.vision api.binance.com api.gateio.ws www.coindesk.com starknet.io forum.zcashcommunity.com""".split())
INTERNAL=re.compile(r'合成分组|测试分组|模拟时钟|模拟分组|随机价格|虚构主题|内部回归|测试数据|测试主题|测试主线|模拟行情|'
                    r'(?<![a-z])(?:fixture|synthetic|simulation|simulated|mock|test|demo|dummy|debug|fake|sandbox|example|replay|shadow|asset\d+)(?![a-z])',re.I)


def public_text(value):
    clean=normalize('NFKC',value)
    return not INTERNAL.search(clean) and not re.search(r'[\x00-\x1f\u200b-\u200f\u202a-\u202e\ufeff]',clean)


def require(ok, message='invalid observation'):
    if not ok:
        raise ValueError(message)


def fields(obj, names):
    require(type(obj) is dict and obj.keys()==set(names.split()), 'unexpected fields')


def text(value):
    require(isinstance(value,str) and value.strip()==value and 0<len(value)<=180 and public_text(value))


def url(value):
    require(isinstance(value,str) and public_text(unquote(value)) and not re.search(r'[\\\s]',value))
    link=urlsplit(value)
    require(link.scheme=='https' and link.hostname in PUBLIC_HOSTS and link.netloc==link.hostname
            and len(link.path)>1,'expected approved public evidence')
    if link.hostname=='github.com':
        require(re.fullmatch(r'https://github\.com/Yeoninm/Yeoninm\.github\.io/(?:commit/[a-f0-9]{40}|issues/[1-5]#issuecomment-\d+)',value),
                'unscoped provenance')


def local(value, market):
    t = stamp(value)
    require(t.astimezone(ZoneInfo(CLOSE[market][0])).isoformat()==value, 'wrong local offset')
    return t


def lifespan(market, burst, first, day):
    for value in (burst,first,day):
        require(isinstance(value,str) and re.fullmatch(r'20[0-9]{2}-[0-9]{2}-[0-9]{2}',value),'invalid date')
    require(max(first,burst)<=day)
    if market=='CRYPTO':
        def idx(d):
            return datetime.strptime(d,'%Y-%m-%d').date().toordinal()
    else:
        idx = sessions(market,day).index
    return idx(day)-idx(burst)+1, idx(first)-idx(burst)


def session_close(market,day):
    return us_close(day) if market=='US' else close(market,day)


def expires(market, observed):
    # The next scheduled close, never the device calendar or another market's cutoff.
    if market=='CRYPTO':
        return close(market,observed.date().isoformat()).isoformat()
    for offset in range(15):
        day = (observed.date()+timedelta(days=offset)).isoformat()
        if day in sessions(market,day) and session_close(market,day)>observed:
            return session_close(market,day).isoformat()
    raise ValueError('no next close')


def validate_expiry(market,observed,issued,value):
    expiry=local(value,market)
    end=stamp(expires(market,observed))
    # Dot's rolling snapshots may expire early. A US close can carry a one-hour publication grace.
    limit=end+timedelta(hours=1) if market=='US' else end
    require(issued<expiry<=limit,'invalid validity window')


def verify(doc, market, now):
    fields(doc,'schema market zone records')
    require(doc['schema']==SCHEMA and doc['market']==market and doc['zone']==CLOSE[market][0])
    require(isinstance(doc['records'],list) and doc['records'])
    prev = None
    seen = {}
    for row in doc['records']:
        fields(row,'asOf issuedAt validUntil method status context source change core watch')
        observed,issued = (local(row[key],market) for key in ('asOf','issuedAt'))
        day = row['asOf'][:10]
        require(observed<=issued<=now,'invalid clock')
        validate_expiry(market,observed,issued,row['validUntil'])
        require(market=='CRYPTO' or (day in sessions(market,day) and observed<=session_close(market,day)))
        require(row['method'] in ('manual/1','archive/1') and row['status']=='verified')
        if row['method']=='archive/1':
            require(not prev and not row['core'] and not row['watch'] and not row['change'] and
                    row['source'].startswith('https://github.com/Yeoninm/Yeoninm.github.io/commit/'))
        text(row['context'])
        url(row['source'])
        require(isinstance(row['core'],list) and len(row['core'])<=3)
        require(isinstance(row['watch'],list) and len(row['watch'])<=2)
        groups,names = set(),set()
        for story in row['core']+row['watch']:
            core = story in row['core']
            fields(story,'id name why link'+(' stage burst first days lag record alertedAt review representatives' if core else ''))
            require(isinstance(story['id'],str) and public_text(story['id']) and
                    re.fullmatch(market.lower()+r'-[a-z][a-z0-9]*(?:-[a-z0-9]+)*',story['id']) and len(story['id'])<=48)
            text(story['name'])
            text(story['why'])
            url(story['link'])
            require(story['id'] not in groups and story['name'] not in names,'duplicate group')
            groups.add(story['id'])
            names.add(story['name'])
            if not core:
                continue
            first = local(story['first'],market)
            require(first<=observed and story['stage'] in STAGES)
            require(story['alertedAt'] is None,'delivery belongs to Dot')
            require(type(story['days']) is int and type(story['lag']) is int)
            require(lifespan(market,story['burst'],story['first'][:10],day)==(story['days'],story['lag']))
            url(story['record'])
            identity = (story['id'],story['burst'])
            require(seen.setdefault(identity,story['first'])==story['first'],'first record changed')
            r = story['review']
            if r is not None:
                fields(r,'at method outlook window source result')
                require(local(r['at'],market)<=issued and r['result'] is None)
                text(r['method'])
                text(r['outlook'])
                window = r['window']
                require(type(window) is list and len(window)==5 and all(type(d) is str for d in window))
                require(window==sorted(set(window)) and window[0]>r['at'][:10],
                        'review dates must follow the local assessment day')
                for date in window:
                    close(market,date)
                require(session_close(market,window[-1])>issued,'review expired before publication')
                url(r['source'])
            reps = story['representatives']
            require(isinstance(reps,list) and 2<=len(reps)<=3)
            require({v['role'] for v in reps}==ROLES and len(set(v['name'] for v in reps))==len(reps))
            for item in reps:
                fields(item,'role name link')
                text(item['name'])
                url(item['link'])
        change = row['change']
        if prev:
            require(stamp(prev['asOf'])<observed and stamp(prev['issuedAt'])<issued,'duplicate or out of order')
        if change is not None:
            fields(change,'from type fact link')
            require(prev and change['from']==prev['issuedAt'] and change['type'] in STAGES,'no comparison')
            text(change['fact'])
            url(change['link'])
        prev = row
    require(prev['method']=='manual/1','empty current feed')
    return doc


def append(path, market, entry, now=None):
    now = now or datetime.now(timezone.utc)
    zone = CLOSE[market][0]
    require(path.name=='radar-current-'+market.lower()+'.json','wrong output')
    doc = (json.loads(path.read_text(encoding='utf-8')) if path.exists()
           else dict(schema=SCHEMA,market=market,zone=zone,records=[]))
    row = dict(entry)
    require(row['method']=='manual/1')
    row['issuedAt'] = now.astimezone(ZoneInfo(zone)).replace(microsecond=0).isoformat()
    observed = local(row['asOf'],market)
    row['validUntil'] = expires(market,observed)
    require(now<stamp(row['validUntil']),'stale observation')
    doc['records'].append(row)
    verify(doc,market,now)
    with NamedTemporaryFile(mode='w',encoding='utf-8',dir=path.parent,delete=False) as f:
        json.dump(doc,f,ensure_ascii=False,indent=2,allow_nan=False)
        f.write('\n')
    os.replace(f.name,path)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--market',choices=CLOSE,required=True)
    parser.add_argument('--entry',type=Path,required=True)
    parser.add_argument('--directory',type=Path,required=True)
    args=parser.parse_args()
    name='radar-current-'+args.market.lower()+'.json'
    append(args.directory/name,args.market,json.loads(args.entry.read_text(encoding='utf-8')))
