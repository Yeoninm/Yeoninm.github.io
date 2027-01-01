"""Read only pinned TDX ranges. Each member must match directory, length and CRC."""
from pathlib import Path
from hashlib import sha256
import argparse
import json
import re
import struct
import zlib
import os

import pandas as pd
import numpy as np
from radar_core import sessions
from radar_l10_panel import require
from radar_reconcile import private, tdx, check
from radar_forward import run

PIN='6b375cb8-2151a96b'
CD='06af5a99eeffc258a4723c48b53ddd1321c5e4e676beffc290b2d285d6d925ab'


def part(source,key):
    header=(source/(key+'.hdr')).read_text()
    require(re.search('etag: "'+PIN+'"',header,re.I),'unexpected release')
    start,end=map(int,re.search(r'content-range: bytes (\d+)-(\d+)/558999915',header,re.I).groups())
    blob=(source/(key+'.bin')).read_bytes()
    require(len(blob)==end-start+1,'range mismatch')
    return start,blob


def index(source):
    check(source/'central.bin',CD)
    start,blob=part(source,'central')
    e=struct.unpack_from('<4s4H2IH',blob,blob.rfind(b'PK\x05\x06'))
    i=e[6]-start
    items={}
    for _ in range(e[4]):
        a=struct.unpack_from('<4s6H3I5H2I',blob,i)
        require(a[0]==b'PK\x01\x02','directory record')
        name=blob[i+46:i+46+a[10]].decode('ascii').replace(chr(92),'/')
        require(name not in items,'duplicate')
        items[name]=(a[-1],a[8],a[9],a[7],a[4])
        i+=46+sum(a[10:13])
    return items


def bars(name,items,parts):
    off,n,u,crc,method=items[name]
    require(method==8 and 0<u<1000000 and u%32==0,'shape')
    start,blob=next((s,b) for s,b in parts if s<=off<s+len(b))
    i=off-start
    require(blob[i:i+4]==b'PK\x03\x04','header')
    k,t=struct.unpack_from('<HH',blob,i+26)
    require(blob[i+30:i+30+k].decode('ascii').replace(chr(92),'/')==name,'identity')
    i+=30+k+t
    data=zlib.decompress(blob[i:i+n],-15)
    require(len(data)==u and zlib.crc32(data)==crc,'checksum')
    a=pd.DataFrame(struct.iter_unpack('<IIIIIfII',data),columns='day open high low close value vol extra'.split())
    a.index=pd.to_datetime(a.pop('day').astype(str),format='%Y%m%d')
    require(a.index.is_unique and a.index.is_monotonic_increasing,'time axis')
    a=a.loc['2025-01-01':'2026-12-31'].copy()
    a[['open','high','low','close']]=a[['open','high','low','close']]/100
    a.attrs['sha']=sha256(data).hexdigest()
    return a


def board(inputs,source):
    old,names=tdx(inputs/'tdx.csv')
    original=old['close']
    items=index(source)
    a,b=part(source,'boards1'),part(source,'boards2')
    require(a[0]+len(a[1])==b[0],'gap between ranges')
    parts=[(a[0],a[1]+b[1])]
    allbars={c:bars('sh/lday/sh'+c+'.day',items,parts) for c in original}
    px=pd.DataFrame({c:v.close for c,v in allbars.items()})
    require(px.index.equals(pd.to_datetime(sessions('CN','2026-12-31'))),'unapproved sessions')
    # Keep the original score history and append one close only if the raw overlap matches.
    result=px.loc[original.index[0]:]
    previous=result.loc[original.index]
    diff=(previous-original).abs()
    return result,dict(overlap=int(original.notna().sum().sum()),revised=int((diff>1e-8).sum().sum()),
                       available_delta=int((original.notna()!=previous.notna()).sum().sum()),
                       max_delta=float(diff.max().max()),missing=int(result.isna().sum().sum()),
                       size=int(result.size),row_count=len(result),version=PIN,
                       end=str(result.index[-1].date()))


def tail_probe(inputs,source,p,out):
    """Recheck three named closes. This H/2 path is not a six-vote X1."""
    from radar_forward import matrix
    from radar_l10_panel import us
    from radar_history import signals,tracks
    from radar_forward import POOLS
    markets={'tdx':p,'us':matrix(inputs,'us'),'us-vintage':us(inputs,source)[0]}
    cases=[('tdx','880345','2026-05-12','2026-07-03'),
           ('tdx','880710','2026-08-18','2026-09-15'),
           ('us','Coal','2025-09-05','2025-10-20'),
           ('us-vintage','Coal','2025-09-05','2025-10-20')]
    rows=[]
    for key,code,start,end in cases:
        panel=markets[key].loc['2023-10-01':]
        h,k,_,_=POOLS[key.split('-')[0]]
        i,j=panel.index.get_loc(start),panel.index.get_loc(end)
        daily=panel.pct_change(fill_method=None)
        selected,rank,r3=signals(daily,k)
        pos=panel.columns.get_loc(code)
        starts=[e for e in tracks(selected,rank,r3) if e['col']==pos and e['first']>=i]
        signal=next((e for e in starts if e['first']==i),None)
        prices=panel.iloc[i:j+1]
        ret=prices/prices.iloc[0]-1
        ret=ret.where(prices.notna().cummin())
        ref=ret.median(axis=1)
        rel=ret[code]-ref
        gap=rel.cummax()-rel
        valid=(gap>=h/2)
        votes=valid&valid.shift(1,fill_value=False)
        fires=np.flatnonzero(votes)
        if not len(fires):
            raise ValueError('no trigger')
        t=i+int(fires[0])
        require(t<j,'trigger too late')
        def day(n):
            return panel.index[n].date().isoformat() if n<len(panel) else None
        def value(n):
            return float(panel.iloc[n,pos])
        def gain(a,b):
            return 100*(value(b)/value(a)-1) if b<len(panel) else None
        first_later=next((e['first'] for e in starts if e['first']>i),len(panel))
        row=dict(market=key,code=code,start=start,trigger=day(t),sell=day(t+1),old_end=end,
                 reproduced_start=bool(signal),replayed_exit=day(signal['last']) if signal else None,
                 after=round(gain(t+1,j),5),next_r5=day(first_later),
                 delta_pp=round(gain(i,t+1)-gain(i,j),5),entry_next=day(i+1),base_next=day(j+1),
                 proxy_delta_bp_cost={str(bp):round((gain(i+1,t+1)-gain(i+1,j+1))*(1-bp/10000)**2,5)
                                    for bp in (0,10,30)},
                 recovery_5_10_20=[gain(t+1,t+1+n) for n in [5,10,20]],
                 x1='blocked: no point-in-time constituent, leadership and turnover history for this code')
        pd.DataFrame(dict(raw=ret[code],excess=rel,reference=ref,drawdown=gap,eligible=ret.count(axis=1),
                          two_days=votes)).to_csv(out/(key+'-'+code+'.csv'))
        rows.append(row)
    (out/'tails.json').write_text(json.dumps(rows,indent=2,allow_nan=False))


def main(inputs,source,out):
    p,info=board(private(inputs),private(source))
    out=private(out)
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    (out/'audit.json').write_text(json.dumps(info,indent=2))
    print(info)
    require(info['available_delta']==info['revised']==0,'review revisions separately')
    tail_probe(inputs,source,p,out)
    for group in ('new','restart'):
        r,alerts,events=run(p,'tdx',group)
        (out/(group+'.json')).write_text(json.dumps(r,indent=2,allow_nan=False))
        alerts.to_csv(out/(group+'-alerts.csv'),index=False)
        events.to_csv(out/(group+'-events.csv'),index=False)
        b=r['methods']['R5']
        print(group,r['events'],b['events'],b['windows'],b['settled'],r['last'])


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for arg in ('inputs','source','out'):
        parser.add_argument('--'+arg,required=True,type=Path)
    os.umask(0o077)
    main(**vars(parser.parse_args()))
