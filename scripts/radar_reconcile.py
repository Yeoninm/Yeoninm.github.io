"""Independently reconstruct the pinned TDX study before calculating any FWD-01 labels."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path

import numpy as np
import pandas as pd

from radar_core import sessions

ROOT = Path(__file__).resolve().parents[1]
FROZEN = '91d7dd63fc6efe0e92a4cc3b0609df4c34109d10'
ENGINE = 'b3f34131b97aa5a0470d1f5de7005f4e8e6569d6142f8ee90aec5c20bd0e49d9'
TDX = '2b3d1a437182747480b09fca50702394d8a2b350f3ad92603c0125f77443353e'


def private(path):
    path = path.expanduser().resolve()
    if ROOT in path.parents or path == ROOT:
        raise ValueError('keep study files outside the checkout')
    return path


def check(file, expected):
    if hashlib.sha256(file.read_bytes()).hexdigest() != expected:
        raise ValueError('unexpected vintage: '+file.name)


def tdx(path):
    check(path, TDX)
    df = pd.read_csv(path,dtype={'code':str})
    df['date'] = pd.to_datetime(df.date,format='%Y%m%d')
    df = df.loc[df.date >= '2025-10-10']
    table = df.pivot(index='date',columns='code',values=['close','high','low']).sort_index().sort_index(axis=1)
    dates = [s for s in sessions('CN','2026-12-30') if s >= '2025-10-10']
    price = table['close']
    if (price.index.strftime('%Y-%m-%d').tolist()!=dates or price.shape!=(300,401)
            or price.count(axis=1).min()<399 or (price<=0).any().any()):
        raise ValueError('calendar or coverage')
    return table, dict(zip(df.code,df.name))


def percentile(a):
    return a.rank(axis=1,method='average',pct=True)


def excess(a):
    return a.subtract(a.median(axis=1),axis=0)


def pick(ranks, mask, cap, extra=None):
    """Selection sees only scores/masks, never future outcomes. Columns sorted by code."""
    streams = [(np.asarray(ranks),np.asarray(mask),cap)]
    if extra is not None:
        streams.append((np.asarray(extra[0]),np.asarray(extra[1]),1))
    chosen = np.zeros(mask.shape,dtype=bool)
    free = np.zeros(mask.shape[1],int)
    for t in range(len(mask)):
        for values, allowed, k in streams:
            pool = np.flatnonzero(allowed[t] & (free<=t) & np.isfinite(values[t]))
            winners = pool[np.argsort(-values[t,pool],kind='stable')[:k]]
            chosen[t,winners] = True
            free[winners] = t+6
    return chosen


def reconstruct(table):
    close = table['close']
    daily = close/close.shift()-1
    log = np.log1p(daily)
    ret = {n:np.expm1(log.rolling(n).sum()) for n in [1,3,5,10,11,12,13,14,15,20]}
    x = excess(ret[10])
    valid = ret[20].notna()
    breakout = (x>=.08)&(ret[10]>=.04)&(percentile(ret[10])>.90)&valid
    keep = sum((excess(ret[n]).shift(10-n)>=.04).astype(int) for n in range(11,16))
    raw = (breakout & (keep>=3)).values.copy()
    events = np.zeros_like(raw)
    for t in range(len(raw)-5):
        events[t] = raw[t] & ~events[max(0,t-20):t].any(axis=0)
    early = valid & (x<.04) & (ret[20]<.16)
    quiet = early & (ret[5]<.04) & (ret[10]<.08) & (ret[20]<.08)
    wins = (excess(ret[1])>0).where(daily.notna()).rolling(5).mean()
    pulse = .5*percentile(ret[3])+.3*percentile(ret[5])+.2*percentile(wins)
    location = (close-table['low'])/(table['high']-table['low']).replace(0,np.nan)
    rules = {'R'+str(n):ret[n] for n in (1,3,5,20)}
    rules.update(pulse=pulse,closepos=.7*pulse+.3*percentile(location.rolling(3).mean()))
    masks = dict(raw=valid,early=early,quiet=quiet)
    alarms = {name+'_'+mode:pick(values,mask,3) for name,values in rules.items() for mode,mask in masks.items()}
    alarms['mix_raw'] = pick(ret[5],valid,2,(ret[3],quiet))
    return events,alarms


def compare(root, engine_path):
    table, _ = tdx(root/'tdx.csv')
    events, our = reconstruct(table)
    # Explicit local copy of the reviewed frozen reference only. No network retrieval.
    check(engine_path,ENGINE)
    spec = importlib.util.spec_from_file_location('pinned_tdx',engine_path)
    ref = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ref)
    r,names,aux = ref.inputs(root,'tdx')
    f = ref.features(r,aux,.08)
    truth = ref.labels(r,f,.08)
    ev,stats,_,flags = ref.evaluate(r,names,f,truth,'2026-01-05',3,.08,'tdx')
    if not r.index.equals(table.index) or not r.columns.equals(table['close'].columns):
        raise ValueError('index alignment')
    dates = r.index.strftime('%Y-%m-%d').to_numpy()
    a,b = r.index.get_loc('2026-01-05'),len(dates)-15
    ii,jj = np.where(events)
    use = (ii>=a+10)&(ii<len(dates)-5)
    ii,jj = ii[use],jj[use]
    problems = []
    if not np.array_equal(events,truth):
        problems.append('events')
    if list(zip(dates[ii],r.columns[jj])) != list(zip(ev.date,ev.code)):
        problems.append('scored_events')
    if set(our)!=set(flags):
        problems.append('rule_set')
    audit = {}
    for name,ours in our.items():
        theirs = flags[name]
        for label,sl in [('warmup',slice(0,a)),('candidates',slice(a,b)),('unsettled',slice(b,None))]:
            if not np.array_equal(ours[sl],theirs[sl]):
                problems.append(name+':'+label)
        first = [next((dates[t] for t in range(i-10,i) if ours[t,j]),'') for i,j in zip(ii,jj)]
        if first!=ev[name].tolist():
            problems.append(name+':first_date')
        settled = np.argwhere(ours[a:b])
        confirmed = sum(events[t+a+1:t+a+11,j].any() for t,j in settled)
        report = stats[stats.rule==name].iloc[0]
        if confirmed!=report.true_alerts or len(settled)!=report.alarms:
            problems.append(name+':maturity')
        audit[name] = dict(events=len(ii),hits=sum(bool(d) for d in first),lead=report.lead,
                           early=int(report.early_hits),early_n=int(report.early_n),mature=len(settled),
                           false=len(settled)-int(confirmed),pending=int(ours[b:].sum()))
    return dict(frozen=FROZEN,input=TDX,mismatch=problems,rules=audit)


if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('--inputs',type=Path,required=True)
    cli.add_argument('--engine',type=Path,required=True)
    cli.add_argument('--output',type=Path,required=True)
    args = cli.parse_args()
    results = compare(private(args.inputs),args.engine)
    with private(args.output).open('x') as dest:
        json.dump(results,dest,allow_nan=False,indent=2)
    print('mismatches:',results['mismatch'])
    if results['mismatch']:
        raise SystemExit(1)
