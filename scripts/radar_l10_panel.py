"""Pinned private L10 development panels. No live path, orders, publication or holdout access."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd

from radar_core import sessions
from radar_forward import matrix, run, POOLS, candidates, outcomes
from radar_reconcile import private, pick, check

FRENCH='40f34cf571d1f6ae4aed9474ef4445adfdd06a34f6bd826b5830853d50d68353'
COIN='9b81ab35aa4e9bb4022a682eeb831a294928998bc41bf058841eedcb841068bf'
VOL='51242d408362aa391c68c46795bebaa38d40dad00a4606aa9475e2fbb1760160'


def require(ok,msg):
    if not ok:
        raise ValueError(msg)


def dates(frame,expected):
    require(frame.index.is_unique and frame.columns.is_unique and frame.index.equals(expected),'calendar / identity')
    require(np.isfinite(frame.to_numpy()).all(),'missing observations')


def us(inputs,source):
    """Use one October vintage for the entire rerun. Compare, never overwrite, the earlier archive."""
    path=source/'french.zip'
    check(path,FRENCH)
    with ZipFile(path) as z:
        lines=z.read('49_Industry_Portfolios_Daily.csv').decode('latin1').splitlines()
    require('202610 CRSP' in lines[0],'US release changed')
    i=next(i for i,line in enumerate(lines) if 'Average Value Weighted Returns -- Daily' in line)+1
    j=next(j for j in range(i+1,len(lines)) if not lines[j].strip())
    daily=pd.read_csv(StringIO('\n'.join(lines[i:j])),index_col=0)
    daily.index=pd.to_datetime(daily.index.astype(str),format='%Y%m%d')
    daily=daily.loc['2014-01-01':].sort_index(axis=1)/100
    old=matrix(inputs,'us')
    prev=pd.read_csv(inputs/'us.csv',index_col=0,parse_dates=True).loc[old.index,old.columns]
    require(daily.columns.equals(prev.columns) and (daily>-.9999).all().all(),'sentinel or wrong industry')
    target=prev.index.append(pd.to_datetime([d for d in sessions('US','2026-10-30') if d>'2026-05-29']))
    dates(daily,target)
    delta=(daily.loc[prev.index]-prev).abs()
    return (1+daily).cumprod(),dict(vintage='CRSP 202610',observations=delta.size,
        revisions=int((delta>1e-10).sum().sum()),max_delta_pp=float(100*delta.max().max()),
        added=len(target)-len(prev),source_sha=FRENCH)


def crypto(inputs,source):
    """Append same-source USD prices and reported volume only after a complete overlap comparison."""
    price=matrix(inputs,'crypto')
    cols=price.columns
    check(inputs/'crypto_volume.csv',VOL)
    vol=pd.read_csv(inputs/'crypto_volume.csv',parse_dates=True,index_col=0)[cols]
    dates(vol,price.index)
    digest=sha256()
    p,v={},{}
    for symbol in cols:
        file=source/(symbol.lower()+'-daily.json')
        digest.update(file.read_bytes())
        response=json.loads(file.read_bytes())
        require(not response.get('next_page_token'),'partial response')
        raw=pd.DataFrame(response['data'])
        require(raw.asset.eq(symbol.lower()).all(),'mixed assets')
        raw.index=pd.to_datetime(raw.time,utc=True).dt.tz_localize(None)
        z=raw[['PriceUSD','volume_reported_spot_usd_1d']].astype(float)
        dates(z,pd.date_range('2026-05-01','2026-12-31'))
        require((z>0).all().all(),'missing price or notional')
        p[symbol],v[symbol]=z.iloc[:,0],z.iloc[:,1]
    require(digest.hexdigest()==COIN,'Coin Metrics response vintage')
    p,v=pd.DataFrame(p),pd.DataFrame(v)
    common=price.index.intersection(p.index)
    require(len(common)==23,'short overlap')
    ret=p.pct_change(fill_method=None)
    error=(price.pct_change(fill_method=None).loc[common[1:]]-ret.loc[common[1:]]).abs()
    verr=(v.loc[common]/vol.loc[common]-1).abs()
    require(error.max().max()<1e-10 and verr.max().max()<1e-9,'inconsistent overlap')
    tail=ret.loc[ret.index>common[-1]]
    joined=pd.concat([price,price.iloc[-1]*(1+tail).cumprod()])
    dates(joined,pd.date_range('2022-01-01','2026-12-31'))
    return joined,dict(vintage='Coin Metrics USD 2026-12-31',added=len(tail),overlap=len(common),
        max_price_return_error=float(error.max().max()),max_notional_error=float(verr.max().max()),
        source_sha=COIN)


def audit_misses(price,market,state,ledger,events):
    """Attribute every R5 miss at the anchor, separately from the eventual alert labels."""
    h,k,start,_=POOLS[market]
    score,masks=candidates(price,h)
    eligible=masks[state].to_numpy()
    ranks=score['R5'].to_numpy()
    chosen=pick(ranks,eligible,k)
    success,complete,raw,x=outcomes(price,h)
    selected=ledger.loc[ledger.rule=='R5'].copy()
    hits=set(selected.event[selected.event>=0].astype(int))
    rows=[]
    for a in events.itertuples():
        i=price.index.get_loc(a.first)
        j=price.columns.get_loc(a.code)
        require(eligible[i,j] and success[i,j],'anchor definition')
        cause=('captured' if a.id in hits else 'cooldown' if chosen[max(0,i-5):i,j].any()
               else 'rank')
        rows.append([a.first,a.code,a.id,cause,float(ranks[i,j])])
    t=price.index.get_indexer(pd.to_datetime(selected.session))
    c=price.columns.get_indexer(selected.code)
    require((chosen[t,c]).all() and min(t)>=0 and min(c)>=0,'ledger mismatch')
    top=pd.DataFrame(raw).rank(axis=1,method='average',pct=True).to_numpy()[t,c]
    selected['reason']=np.select([~complete[t,c],success[t,c],raw[t,c]<h/2,x[t,c]<h,top<=.90],
                                ['missing','hit','absolute','excess','rank'],default='persistence')
    return pd.DataFrame(rows,columns=['anchor','code','event','reason','signal_r5']),selected


def compare(price,market,group,folder):
    report,ledger,anchors=run(price,market,group)
    attr,alerts=audit_misses(price,market,group,ledger,anchors)
    report['anchor_diagnostic']=attr.reason.value_counts().to_dict()
    report['alert_diagnostic']=alerts.reason.value_counts().to_dict()
    out=folder/(market+'-'+group)
    out.mkdir()
    ledger.to_csv(out/'alerts.csv',index=False)
    anchors.to_csv(out/'events.csv',index=False)
    attr.to_csv(out/'misses.csv',index=False)
    alerts.to_csv(out/'attribution.csv',index=False)
    (out/'summary.json').write_text(json.dumps(report,ensure_ascii=False,allow_nan=False,indent=2)+'\n')
    return report


def main(inputs,source,dest):
    inputs,source,dest=map(private,(inputs,source,dest))
    dest.mkdir(mode=0o700,parents=True,exist_ok=False)
    stamp=lambda:datetime.now(timezone.utc).isoformat()
    result={'start':stamp(),'program':sha256(Path(__file__).read_bytes()).hexdigest(),'scope':'development-only'}
    for market,loader in [('tdx',None),('us',us),('crypto',crypto)]:
        price,info=loader(inputs,source) if loader else (matrix(inputs,market),dict(source_sha=POOLS[market][3],added=0))
        info.update(start=str(price.index[0].date()),end=str(price.index[-1].date()),symbols=len(price.columns),
                    sessions=len(price),missing=int(price.isna().sum().sum()),cells=price.size)
        result[market]=info
        for group in ('new','restart'):
            r=compare(price,market,group,dest)
            m=r['methods']['R5']
            print(market,group,r['events'],m['events'],m['windows'],m['settled'],m['failed'],flush=True)
    result['end']=stamp()
    (dest/'coverage.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for name in ('inputs','source','dest'):
        parser.add_argument('--'+name,required=True,type=Path)
    os.umask(0o077)
    main(**vars(parser.parse_args()))
