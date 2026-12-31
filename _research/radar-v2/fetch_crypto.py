"""Rebuild 11 daily USD series from pinned Coin Metrics CC BY-NC 4.0 data.

python fetch_crypto.py --out .
Source: https://github.com/coinmetrics/data/blob/f1a36afb962731c387bb03982758ab0103063da5/README.md
Universe: https://coinmarketcap.com/historical/20211231/
"""
import argparse, csv, datetime as dt, io, time, urllib.request
from decimal import Decimal
from pathlib import Path

REF='f1a36afb962731c387bb03982758ab0103063da5'
URL='https://raw.githubusercontent.com/coinmetrics/data/'+REF+'/csv/{}.csv'
# 2021-12-31 top 20 minus USDT, USDC, BUSD, WBTC. Five other candidates
# (SOL, LUNA, AVAX, SHIB and MATIC) lack PriceUSD in this archive.
COINS='btc eth bnb ada xrp dot doge cro uni algo ltc'.split()
START=dt.date(2021,12,31)
END=dt.date(2026,5,23)
DAYS=[(START+dt.timedelta(days=i)).isoformat() for i in range((END-START).days+1)]

def get(s):
    for attempt in range(4):
        try:
            with urllib.request.urlopen(URL.format(s),timeout=60) as fp:
                return fp.read().decode('utf-8-sig')
        except OSError:
            if attempt==3: raise
            time.sleep(2**attempt)

def series(s,cache):
    path=cache/(s+'.csv')
    if not path.exists(): path.write_text(get(s),encoding='utf8')
    out={}
    for row in csv.DictReader(io.StringIO(path.read_text(encoding='utf8'))):
        d=row['time']
        if DAYS[0]<=d<=DAYS[-1]:
            p=float(row['PriceUSD'])
            v=row['volume_reported_spot_usd_1d']
            if not (p>0 and float(v)>0 and d not in out): raise ValueError((s,d))
            out[d]=(p,v)
    if sorted(out)!=DAYS: raise ValueError('missing dates for '+s)
    return [out[d] for d in DAYS]

def formatted(r):
    x=Decimal(format(r,'.13e'))
    if -6 <= x.adjusted() < 14 or not x: return format(x,'f')
    return format(x,'e')

def build(out,cache):
    cache.mkdir(exist_ok=True,parents=True)
    out.mkdir(exist_ok=True,parents=True)
    data=[series(s,cache) for s in COINS]
    for filename,volume in [('crypto.csv',False), ('crypto_volume.csv',True)]:
        with (out/filename).open('w',newline='',encoding='utf8') as f:
            w=csv.writer(f,lineterminator='\n')
            w.writerow(['date']+[s.upper() for s in COINS])
            for i,d in enumerate(DAYS[1:],1):
                w.writerow([d]+[a[i][1] if volume else formatted(a[i][0]/a[i-1][0]-1) for a in data])
    print(len(DAYS)-1,'days x',len(COINS),'coins')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',type=Path,default=Path('.'))
    parser.add_argument('--cache',type=Path,default=Path('crypto_raw'))
    opt=parser.parse_args()
    build(opt.out,opt.cache)
