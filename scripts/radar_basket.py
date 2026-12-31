"""L7 P1. Build a normalized, dated reference basket without exporting raw quotes."""
import argparse
from datetime import datetime
import json
import math
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

from radar_contract import close, stamp
from radar_core import sessions
from radar_current import require
from radar_history import bp, drawdown
from radar_reconcile import private

MEMBERS = {'sz002212':'天融信','sz002912':'中新赛克','sz003029':'吉大正元'}
INDEX = 'sh000300'
START = '2026-11-23'
END = '2026-12-31'
FIRST = '2026-12-31T11:42:07+08:00'
DAYS = [d for d in sessions('CN',END) if d>=START]


def series(payload, ticker, check):
    require(payload['code']==0)
    group = payload['data'][ticker]
    rows = group['day']
    require(rows and [x[0] for x in rows]==sorted({x[0] for x in rows}))
    known = {}
    for day,op,price,hi,lo,vol,*_ in rows:
        op,price,hi,lo,vol = map(float,(op,price,hi,lo,vol))
        require(all(0<x<math.inf for x in (op,price,hi,lo,vol)))
        require(lo<=min(price,op)<=max(price,op)<=hi)
        known[day] = price
    # Same-day endpoint can lag the quote. Two separately read post-close records
    # must agree with the previous daily close. No filling of gaps or intraday marks.
    for record in (group['qt'][ticker],check[ticker]):
        t = datetime.strptime(record[30],'%Y%m%d%H%M%S').replace(tzinfo=ZoneInfo('Asia/Shanghai'))
        require(t.date().isoformat()==END and close('CN',END)<=t)
        require(record[2]==ticker[2:] and record[1]==MEMBERS.get(ticker,'沪深300'))
        require(float(record[4])==known[DAYS[-2]] and 0<float(record[3])<math.inf)
        require(known.setdefault(END,float(record[3]))==float(record[3]),'quote conflict')
    require([d for d in known if d>=START]==DAYS,'incomplete sessions')
    return [known[d] for d in DAYS]


def interval(level,benchmark,at,end):
    if at>=end:
        return None
    part=level[at:end+1]
    ret=part[-1]/part[0]-1
    ref=benchmark[end]/benchmark[at]-1
    return dict(change=bp(ret), benchmark=bp(ref), excess=bp(ret-ref), dd=drawdown(part))


def summarize(level,benchmark,days,burst,record):
    # First measurable base is the first local close at or following the actual record.
    start=days.index(burst)
    anchor=next((i for i,d in enumerate(days) if close('CN',d)>=stamp(record)),len(days))
    require(len(level)==len(benchmark)==len(days) and len(days)>=2)
    require(np.isfinite(level).all() and np.isfinite(benchmark).all() and min(level)>0 and min(benchmark)>0)
    move=level/level[0]-1
    return dict(dates=days,move=list(map(bp,move)),rel=list(map(bp,move-(benchmark/benchmark[0]-1))),
                burst=burst,record=record,base=days[anchor] if anchor<len(days) else None,
                sinceBurst=interval(level,benchmark,start,len(days)-1),
                sinceRecord=interval(level,benchmark,anchor,len(days)-1))


def build(folder):
    rows=(folder/'cn-quotes').read_text(encoding='gb18030').splitlines()
    check={line.split('=')[0][2:]:line.split('~') for line in rows}
    data=[]
    for ticker in [*MEMBERS,INDEX]:
        payload=json.loads((folder/('bar-'+ticker+'.json')).read_text())
        data.append(series(payload,ticker,check))
    values=np.array(data).T
    # Equal capital at each prior close. This is an illustrative, non-executable index.
    level=np.r_[1,np.cumprod((values[1:,:-1]/values[:-1,:-1]).mean(axis=1))]
    out=summarize(level,values[:,-1],DAYS,'2026-12-17',FIRST)
    return dict(schema='radar.basket/1',market='CN',id='cn-security',members=list(MEMBERS.values()),
                benchmark='沪深 300',split='2026-12-30',**out)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--inputs',required=True,type=Path)
    parser.add_argument('--output',required=True,type=Path)
    args=parser.parse_args()
    result=build(private(args.inputs))
    with private(args.output).open('x',encoding='utf-8') as f:
        json.dump(result,f,ensure_ascii=False,indent=2,allow_nan=False)
        f.write('\n')
