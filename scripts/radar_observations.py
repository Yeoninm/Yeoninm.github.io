"""L8 shadow observations. Separate market/evidence clocks. No opinions or publishing."""
import argparse
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
from statistics import median
from tempfile import NamedTemporaryFile
import time
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from radar_core import ETFS, sessions
from radar_contract import stamp

UTC=timezone.utc
NY=ZoneInfo('America/New_York')
DAY=86400000
KINDS=('us-close','crypto-day','crypto-rolling')
EARLY={'2025-07-03','2025-11-28','2025-12-24','2026-11-27','2026-12-24','2027-11-26'}
BIN='https://data-api.binance.vision/api/v3/'
GATE='https://api.gateio.ws/api/v4/spot/candlesticks?currency_pair=BTC_USDT&interval='
FUND='https://www.ssga.com/library-content/products/fund-data/etfs/us/holdings-daily-us-en-'
# Explicit, disjoint research baskets. Never infer membership from a private watchlist.
GROUPS={
    '智能合约平台': 'ETH SOL BNB ADA TRX AVAX NEAR SUI APT ICP ALGO HBAR'.split(),
    '二层扩容': 'ARB OP STRK'.split(),
    '支付与转账': 'XRP XLM BCH LTC'.split(),
    '隐私增强': 'DASH ZEC'.split(),
    '去中心化金融': 'UNI AAVE CRV LDO JUP INJ CAKE PENDLE COMP ENA'.split(),
    'AI 与计算': 'FET RENDER TAO VIRTUAL'.split(),
    '跨链通信': 'DOT ATOM ZRO'.split(),
    '存储': 'FIL AR'.split(),
    '游戏': 'IMX AXS GALA SAND MANA ENJ'.split(),
    '社区代币': 'DOGE SHIB PEPE BONK FLOKI TURBO TRUMP'.split(),
}
SYMBOLS=['BTC']+[x for group in GROUPS.values() for x in group]
REVISION='observation/1'
ROOT=Path(__file__).resolve().parents[1]


def require(condition):
    if not condition:
        raise ValueError('invalid coverage, identity, or timestamp')


def pos(x):
    v=float(x)
    require(0<v<math.inf)
    return v


def us_close(day):
    require(day in sessions('US',day))
    return datetime.fromisoformat(day).replace(tzinfo=NY,hour=13 if day in EARLY else 16)


def last_us(at):
    days=sessions('US',at.astimezone(NY).date().isoformat())
    return next(d for d in reversed(days) if us_close(d)<=at)


def ms(t):
    return datetime.fromtimestamp(t/1000,UTC)


def holdings(path,symbol):
    import openpyxl
    book=openpyxl.load_workbook(path,read_only=True,data_only=True)
    try:
        lines=list(book.worksheets[0].values)
        require(lines[1][1]==symbol and lines[4][1]=='Ticker' and lines[4][4]=='Weight')
        asof=datetime.strptime(lines[2][1],'As of %d-%b-%Y').date().isoformat()
        names=[row[1] for row in lines[5:] if isinstance(row[4],(int,float)) and row[4]>0 and
               re.fullmatch('[A-Z]{1,5}(?:[.][AB])?',str(row[1] or ''))]
        require(len(names)==len(set(names)) and len(names)>=5)
        return asof,names
    finally:
        book.close()


def us_universe(folder,end):
    day,all_names=holdings(folder/'spy.xlsx','SPY')
    allowed=sessions('US',end)[-3:]
    require(day in allowed)
    groups={}
    for symbol,sector in ETFS.items():
        current,group=holdings(folder/(symbol.lower()+'.xlsx'),symbol)
        require(day==current)
        groups[sector]=group
    require(len(all_names)>=450 and sorted(sum(groups.values(),[]))==sorted(all_names))
    return day,all_names,groups


def grouped(groups,quotes,benchmark,detail=None):
    # Diagnostic filter only. No confirmation or conversion to a live judgment.
    rows=[]
    for name,pool in groups.items():
        active={x:quotes[x] for x in pool if x in quotes}
        n=len(active)
        if detail is not None:
            detail[name] = dict(total=len(pool),valid=n,above=sum(x>benchmark for x in active.values()),
                                median=round(median(active.values()),4) if n else None)
        if n<2 or n<.8*len(pool):
            continue
        move=median(active.values())
        above=sum(x>benchmark for x in active.values())
        row=dict(name=name,count=n,total=len(pool),change=round(move,4),
                 relative=round(move-benchmark,4),above=above,
                 examples=sorted(active,key=lambda x:(-active[x],x))[:3])
        if move>0 and move-benchmark>=1 and above*3>=2*n:
            rows.append(row)
    return sorted(rows,key=lambda r:(-r['relative'],r['name']))


def evidence(groups,quotes,benchmark):
    detail = {}
    candidates=grouped(groups,quotes,benchmark,detail)
    identifiers=json.dumps([groups,quotes,benchmark],sort_keys=True,allow_nan=False)
    return dict(candidates=candidates,coverage=detail,
                evidence_digest=sha256(identifiers.encode()).hexdigest())


def us(folder,at,read):
    ds=last_us(at)
    begin,end=map(us_close,sessions('US',ds)[-2:])
    roster,names,groups=us_universe(folder,ds)
    quotes={}
    for i in range(0,len(names),80):
        batch={}
        for line in read('quotes-'+str(i)+'.txt').decode('gb18030').splitlines():
            fields=line.split('~')
            require(len(fields)>35 and fields[35]=='USD')
            ticker,exchange=fields[2].rsplit('.',1)
            require(exchange in ('N','OQ','AM') and fields[0].startswith('v_us'+ticker+'='))
            ts=datetime.fromisoformat(fields[30]).replace(tzinfo=NY)
            require(end<=ts<=min(at,end+timedelta(minutes=30)))
            price,prev=pos(fields[3]),pos(fields[4])
            change=100*(price/prev-1)
            # Reported percent may have been computed before cent rounding on both closes.
            require(prev>.01)
            low=100*((price-.005)/(prev+.005)-1)-.005
            high=100*((price+.005)/(prev-.005)-1)+.005
            require(ticker not in batch and pos(fields[34])<=price<=pos(fields[33]) and
                    pos(fields[6])>0 and low<=float(fields[32])<=high)
            batch[ticker]=change
        require(set(batch)==set(names[i:i+80])|{'SPY'})
        if i:
            require(quotes['SPY']==batch['SPY'])
        quotes.update(batch)
    index=quotes.pop('SPY')
    spy=json.loads(read('us-spy.json'))['data']['usSPY.AM']['day']
    require([r[0] for r in spy[-2:]]==[begin.date().isoformat(),ds])
    require(abs(100*(pos(spy[-1][2])/pos(spy[-2][2])-1)-index)<.01)
    return begin,end,dict(market='US',holdings_asof=roster,universe=len(names),covered=len(quotes),
                          benchmark='SPY',benchmark_change=round(index,4),baskets=len(groups),
                          **evidence(groups,quotes,index))


def confirm(raw,dt,price):
    values=[pos(row[2]) for row in json.loads(raw) if int(row[0])==dt and row[-1]=='true']
    require(len(values)==1 and abs(values[0]/pos(price)-1)<.01)


def rolling_quality(row,btc,available,decision):
    # A +/-60 s neighbourhood is a diagnostic only. Exact endpoints are mandatory for evidence.
    if not ms(row['closeTime'])<=available<=decision:
        return 'future'
    if row['closeTime']!=btc['closeTime'] or row['openTime']!=btc['openTime']:
        return 'mismatch'
    return 'aligned'


def crypto(kind,at,read,received=None):
    require(len(set(SYMBOLS))==len(SYMBOLS))
    quotes={}
    rejected={}
    if kind=='crypto-day':
        end=at.astimezone(UTC).replace(hour=0,minute=0,second=0,microsecond=0)
        begin=end-timedelta(days=1)
        end_ms=int(end.timestamp()*1000)
        for x in SYMBOLS:
            bars=json.loads(read('utc/'+x+'.json'))
            require([r[0] for r in bars]==[end_ms-i*DAY for i in range(7,0,-1)])
            for r in bars:
                require(r[6]==r[0]+DAY-1 and pos(r[3])<=pos(r[4])<=pos(r[2]))
            if 1e6<=float(bars[-1][7])<math.inf and int(bars[-1][8])>=100:
                quotes[x]=100*(pos(bars[-1][4])/pos(bars[-2][4])-1)
            if x=='BTC':
                for bar in bars[-2:]:
                    confirm(read('btcgate.json'),bar[0]//1000,bar[4])
        scanned=len(SYMBOLS)
    else:
        rows=json.loads(read('roll.json'))
        pairs={r['symbol'][:-4]:r for r in rows if r['symbol'].endswith('USDT')}
        require(len(pairs)==sum(r['symbol'].endswith('USDT') for r in rows) and len(pairs)>=100)
        b=pairs['BTC']
        begin,end=ms(b['openTime']),ms(b['closeTime'])
        require(end-begin==timedelta(days=1) and timedelta(0)<=at-end<=timedelta(hours=1))
        available=received if received is not None else at
        require(rolling_quality(b,b,available,at)=='aligned')
        for key,r in pairs.items():
            quality=rolling_quality(r,b,available,at)
            if quality!='aligned':
                rejected[quality]=rejected.get(quality,0)+1
                continue
            if not 1e6<=float(r['quoteVolume'])<math.inf or r['count']<100:
                continue
            quotes[key]=100*(pos(r['lastPrice'])/pos(r['openPrice'])-1)
        for name,t,value in [('start',b['openTime'],b['openPrice']),('roll',b['closeTime'],b['lastPrice'])]:
            confirm(read('gate-'+name+'.json'),t//60000*60-60,value)
        scanned=len(pairs)
    index=quotes.pop('BTC')
    coverage=sum(x in quotes for x in SYMBOLS[1:])
    # Keep sparse exact matches for diagnostics only. Never rank the near-time population.
    if coverage<10 and kind=='crypto-rolling':
        return begin,end,dict(market='CRYPTO',universe=scanned,covered=len(quotes)+1,mapped=coverage,
                              excluded=rejected,benchmark='BTCUSDT',benchmark_change=round(index,4),
                              status='insufficient-alignment',candidates=[])
    require(coverage>=10)
    return begin,end,dict(market='CRYPTO',universe=scanned,covered=len(quotes)+1,mapped=coverage,
                          excluded=rejected,basket_total=len(SYMBOLS)-1,benchmark='BTCUSDT',benchmark_change=round(index,4),
                          baskets=len(GROUPS),**evidence(GROUPS,quotes,index))


def observe(folder,kind,at):
    require(kind in KINDS and at.tzinfo is not None)
    hashes={}
    def read(name):
        file=folder/name
        require(file.stat().st_mtime<=at.timestamp())
        raw=file.read_bytes()
        digest=sha256(raw).hexdigest()
        require(hashes.setdefault(name,digest)==digest)
        return raw
    if kind=='us-close':
        for ticker in ['SPY',*ETFS]:
            read(ticker.lower()+'.xlsx')
        start,end,data=us(folder,at,read)
        origin=['State Street','Tencent']
    else:
        received=datetime.fromtimestamp((folder/'roll.json').stat().st_mtime,UTC) if kind=='crypto-rolling' else None
        start,end,data=crypto(kind,at,read,received)
        origin=['Binance spot','Gate spot']
    require(start<end<=at)
    digest=sha256(json.dumps(hashes,sort_keys=True).encode()).hexdigest()
    return dict(data,schema=REVISION,kind=kind,sources=origin,period_start=start.isoformat(),
                period_end=end.isoformat(),available_at=at.isoformat(),source_revision=digest,
                review_only=True,core=[])


def decision(previous,obs):
    require(obs['kind'] in KINDS and obs['review_only'] and obs['core']==[] and
            stamp(obs['period_start'])<stamp(obs['period_end'])<=stamp(obs['available_at']))
    if not previous:
        return 'first'
    require(previous['kind']==obs['kind'] and previous['market']==obs['market'])
    prior=stamp(previous['period_end'])
    end=stamp(obs['period_end'])
    require(end>=prior and stamp(obs['available_at'])>=stamp(previous['available_at']))
    if end==prior:
        keys=('period_start','period_end','benchmark_change','universe','covered','candidates','holdings_asof','mapped','evidence_digest')
        return 'unchanged' if all(previous.get(k)==obs.get(k) for k in keys) else 'revision-review'
    if stamp(obs['period_start'])<prior:
        return 'overlap'
    return 'adjacent' if stamp(obs['period_start'])==prior else 'gap'



def capture(folder,kind):
    """Create a new immutable input directory per attempt. Fail without touching previous runs."""
    folder.mkdir(mode=0o700,parents=True,exist_ok=False)
    begin=datetime.now(UTC)
    def pull(name,url):
        req=Request(url,headers={'User-Agent':'MarketRadar/1.0 public evidence check'})
        with urlopen(req,timeout=30) as response:
            require(response.geturl()==url)
            raw=response.read(5000001)
            require(0<len(raw)<=5000000)
        f=folder/name
        f.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        with f.open('xb') as dest:
            dest.write(raw)
        time.sleep(.6)
        return raw
    if kind=='us-close':
        day=last_us(begin)
        for symbol in ['SPY',*ETFS]:
            name=symbol.lower()+'.xlsx'
            pull(name,FUND+name)
        _,tickers,_=us_universe(folder,day)
        for i in range(0,len(tickers),80):
            parts=['us'+t for t in ['SPY',*tickers[i:i+80]]]
            pull('quotes-'+str(i)+'.txt','https://qt.gtimg.cn/q='+','.join(parts))
        until=(date.fromisoformat(day)+timedelta(days=1)).isoformat()
        start=sessions('US',day)[-6]
        pull('us-spy.json','https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param=usSPY.AM,day,'+start+','+until+',12,')
    elif kind=='crypto-day':
        limit=int(begin.replace(hour=0,minute=0,second=0,microsecond=0).timestamp()*1000)-1
        for symbol in SYMBOLS:
            pull('utc/'+symbol+'.json',BIN+'klines?symbol='+symbol+'USDT&interval=1d&limit=7&endTime='+str(limit))
        pull('btcgate.json',GATE+'1d&limit=4')
    elif kind=='crypto-rolling':
        rows=json.loads(pull('roll.json',BIN+'ticker/24hr?type=MINI'))
        btc,=[r for r in rows if r['symbol']=='BTCUSDT']
        for key,name in [('openTime','start'),('closeTime','roll')]:
            minute=btc[key]//60000*60
            pull('gate-'+name+'.json',GATE+f'1m&from={minute-120}&to={minute}')
    else:
        raise ValueError('unknown market clock')


def save(directory,obs):
    """One writer per observation kind. Only the first reading per completed period is accepted."""
    from fcntl import flock, LOCK_EX
    require(obs['kind'] in KINDS)
    if obs.get('status')=='insufficient-alignment':
        return 'hold-alignment'
    base=directory/obs['kind']
    base.mkdir(mode=0o700,parents=True,exist_ok=True)
    with (base/'.lock').open('a') as lock:
        flock(lock,LOCK_EX)
        history=sorted(base.glob('*.json'))
        previous=json.loads(history[-1].read_bytes()) if history else None
        state=decision(previous,obs)
        if state in ('unchanged','revision-review'):
            return state
        key=str(int(stamp(obs['period_end']).timestamp()*1000))
        record=dict(obs,relation=state)
        with NamedTemporaryFile('w',dir=base,encoding='utf8',delete=False) as tmp:
            json.dump(record,tmp,ensure_ascii=False,allow_nan=False,sort_keys=True)
            tmp.flush()
            os.fsync(tmp.fileno())
        Path(tmp.name).replace(base/(key+'.json'))
        return state


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--kind',choices=KINDS,required=True)
    p.add_argument('--inputs',type=Path,required=True)
    p.add_argument('--state',type=Path,required=True)
    p.add_argument('--fetch',action='store_true',help='read public sources into a new private folder')
    opts=p.parse_args()
    os.umask(0o077)
    for f in (opts.inputs,opts.state):
        require(ROOT!=f.resolve() and ROOT not in f.resolve().parents)
    if opts.fetch:
        capture(opts.inputs,opts.kind)
    # Never backdate an acquisition, including a replay of a private cache.
    record=observe(opts.inputs,opts.kind,datetime.now(UTC))
    outcome=save(opts.state,record)
    print(opts.kind,record['period_end'],outcome,record['covered'],'/',record['universe'],
          'for review',len(record['candidates']))
    if outcome in ('revision-review','hold-alignment'):
        raise SystemExit(2)
