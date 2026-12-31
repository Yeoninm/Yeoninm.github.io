"""Rebuild the Eastmoney-membership A-share proxy panels with Python 3.10+, pandas and numpy.

python fetch_cn_theme.py --out .             # downloads pinned public GitHub data
python fetch_cn_theme.py --out . --cache concept_tmp  # reuses extracted snapshots
"""
import argparse, csv, io, json, re, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
import pandas as pd

CONCEPT = "https://raw.githubusercontent.com/nononoworker/a-share-boards/6f56b6eabbf5a3523cf7f44c5e54d85d8c5a23cb/data/concepts/concepts_full.json"
QUOTES = "https://raw.githubusercontent.com/yuquan2/stock-tracker/77633beabfee3382f5e805e9ba42db736d50020e/data/{}.csv"
HOLIDAYS = {'20260925', '20261001','20261002','20261005','20261006','20261007'}
DATES = [d for d in pd.bdate_range('2026-06-29','2026-12-30').strftime('%Y%m%d') if d not in HOLIDAYS]
# Freeze these exclusions at the universe formation date. Short-lived rankings,
# style portfolios, ownership, index membership and accounting outcomes cannot
# be interpreted as stable commercial themes when frozen for six months.
DROP = re.compile('昨日|新高|最近多板|东方财富热股|题材股|风格|趋势股|基金重仓|宁组合|百元股|大盘成长|创业成份|一季报|上证|大盘股|央视50|三季报|中盘成长|权重股|MSCI|周期股|HS300|茅指数|深证100|B股|中盘股|中证500|行业龙头|证金持股|深成500|AH股|科创板做市|小盘成长|社保重仓|中盘价值|大盘价值|富时罗素|沪股通|养老金|标准普尔|年报|红利破净|股权激励|红利股|小盘股|深股通|融资融券|破净|转债标的|价值股|机构重仓|微利股|AB股|QFII|创业板综|小盘价值|破增发|破发股|微盘股|微盘精选|低价股|次新股|超跌股|ST股|反转股|举牌|GDR')

def fetch(url):
    for attempt in range(4):
        try:
            with urllib.request.urlopen(url, timeout=45) as fp:
                return fp.read().decode('utf-8-sig')
        except OSError:
            if attempt == 3: raise
            time.sleep(2**attempt)

def prepare(cache):
    cache.mkdir(exist_ok=True, parents=True)
    cp = cache/'cn_concepts.txt'
    if not cp.exists():
        board = json.loads(fetch(CONCEPT))
        cp.write_text('\n'.join(','.join([b['code'],b['name'],'|'.join(s['code'] for s in b['stocks'])]) for b in board), encoding='utf-8')
    def quote(d):
        path = cache/(d+'.txt')
        if path.exists(): return
        rows = csv.reader(io.StringIO(fetch(QUOTES.format(d))))
        next(rows)
        good = [(r[1], r[4], int(float(r[7]))) for r in rows if r[0]==d and re.fullmatch('[0-9]{6}',r[1]) and
                re.fullmatch('[0-9.]+',r[4]) and re.fullmatch('[0-9.]+',r[7]) and float(r[4])>0 and float(r[7])>0]
        if len(good)<4000: raise ValueError('incomplete snapshot '+d)
        with path.open('w',encoding='utf-8',newline='') as f: csv.writer(f).writerows(good)
    with ThreadPoolExecutor(max_workers=4) as ex: list(ex.map(quote,DATES))

def generate(cache,out):
    panel={}
    for d in DATES:
        with (cache/(d+'.txt')).open(encoding='utf-8') as f:
            rows=list(csv.reader(f))
        assert len(rows)>4000 and len(rows)==len(set(r[0] for r in rows)),d
        panel[d]={s:(float(p),float(v)) for s,p,v in rows}
    dates=pd.to_datetime(DATES,format='%Y%m%d')
    codes=sorted(set().union(*(day.keys() for day in panel.values())))
    arr=np.asarray([[day.get(s,(np.nan,np.nan)) for s in codes] for day in panel.values()])
    prices=arr[:,:,0]
    amounts=arr[1:,:,1]*prices[1:]
    returns=prices[1:]/prices[:-1]-1
    # Reject mechanically implausible ordinary price moves on either side,
    # e.g. large splits. This cannot remove dividends or reconstruct total return.
    limits=np.array([0.205 if x.startswith('30') else 0.105 for x in codes])
    gap=np.abs(returns)>limits[None,:]
    returns[gap]=np.nan
    valid=np.isfinite(returns)
    rel=returns>np.nanmedian(returns,axis=1)[:,None]
    members={}
    meta=[]
    initial=set(panel[DATES[0]])
    for line in (cache/'cn_concepts.txt').read_text(encoding='utf8').splitlines():
        bk,name,stocks=line.split(',')
        pool=set(stocks.split('|'))-{''}
        n0=len(pool&initial)
        reason=('style_or_temporary' if DROP.search(name) else
                'under_10' if n0<10 else 'under_50pct' if n0<len(pool)/2 else '')
        meta.append((bk,name,len(pool),n0,reason))
        if not reason: members[name]=pool
    assert len(meta)==494
    names=sorted(members)
    mask=np.array([[s in members[name] for s in codes] for name in names],dtype=float).T
    count=valid.astype(float)@mask
    if count.min()<5: raise ValueError('thin theme, review data before publishing')
    raw={'':(np.nan_to_num(returns)@mask)/count,
         '_breadth':(rel.astype(float)@mask)/count,
         '_volume':(np.nan_to_num(amounts)@mask)/np.nansum(amounts,axis=1)[:,None],
         '_n':count.astype(int)}
    out.mkdir(parents=True,exist_ok=True)
    for suffix,x in raw.items():
        frame=pd.DataFrame(x,index=dates[1:],columns=names)
        assert np.isfinite(frame.values).all()
        frame.to_csv(out/('cn_theme'+suffix+'.csv'),index_label='date',float_format='%.12g')
    pd.DataFrame(meta,columns=['id','name','n_members','n_available_start','excluded']).to_csv(out/'cn_theme_meta.csv',index=False)
    pd.DataFrame(dict(covered=np.isfinite(prices[1:]).sum(axis=1),invalid_move=gap.sum(axis=1),
                      valid_return=valid.sum(axis=1)),index=dates[1:]).to_csv(out/'cn_theme_quality.csv',index_label='date')
    print(len(dates)-1, 'days,',len(names),'themes. Gaps screened:',int(gap.sum()),
          'minimum valid names:',int(count.min()),'median:',float(np.median(count)))
if __name__=='__main__':
    arg=argparse.ArgumentParser()
    arg.add_argument('--out',type=Path,default=Path('.'))
    arg.add_argument('--cache',type=Path,default=Path('concept_tmp'))
    ns=arg.parse_args()
    prepare(ns.cache)
    generate(ns.cache,ns.out)
