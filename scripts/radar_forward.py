"""FWD-01. Private, no network or execution hook. Historical proxy, not a live signal."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from radar_reconcile import TDX, check, excess, percentile, pick, private, tdx

VERSION = 'FWD-01'
# Minimum 10-day excess in fractions, daily slots, first eligible score date, input hash.
POOLS = {
    'tdx': (.08,3,'2026-01-05',TDX),
    'us': (.06,2,'2015-01-02','e1b1db25732872ba1443950517e2aadef11a1306a5a358026264b94c85575fd6'),
    'crypto': (.15,1,'2022-02-01','5283b1d0fd1d22e3a90841da3c03cefbad3e1ed2857b0f3d77a76a1c2ea0f44a'),
}


def matrix(root,market):
    path = root/(market+'.csv')
    check(path, POOLS[market][3])
    if market=='tdx':
        panel,_ = tdx(path)
        price = panel['close']
    else:
        daily = pd.read_csv(path,index_col='date',parse_dates=True).sort_index(axis=1)
        if not np.isfinite(daily).all().all() or (daily<=-1).any().any():
            raise ValueError('invalid input returns')
        if market=='us':
            daily = daily.loc['2014-01-01':]
        elif not daily.index.equals(pd.date_range('2022-01-01','2026-05-23')):
            raise ValueError('not UTC daily')
        price = (1+daily).cumprod()
    if not price.index.is_monotonic_increasing or not price.index.is_unique or not price.columns.is_unique:
        raise ValueError('duplicate or unordered')
    if market=='tdx' and price.index[-17]!=pd.Timestamp('2026-12-08'):
        raise ValueError('cutoff')
    return price


def change(price,n):
    valid = price.rolling(n+1).count()==n+1
    return (price/price.shift(n)-1).where(valid)


def strong(r,h):
    return (r>=h/2) & (excess(r)>=h) & (percentile(r)>.90)


def candidates(price,h):
    """An inclusive trailing history, independent of the later label and choice of method."""
    r1,r3,r5,r10,r20 = [change(price,n) for n in (1,3,5,10,20)]
    prior = strong(r10,h).where(r10.notna()).rolling(20,min_periods=20).sum()
    known = r20.notna() & prior.notna()
    low = (r5<h/2)&(excess(r10)<h/2)&(r10<h)&(r20<h)
    wins = (excess(r1)>0).where(r1.notna()).rolling(5).mean()
    pulse = .50*percentile(r3)+.30*percentile(r5)+.20*percentile(wins)
    scores = dict(R3=r3,R5=r5,R20=r20,pulse=pulse)
    return scores,dict(new=known&low&(prior==0),restart=known&low&(prior>0),
                       extended=known&~low,insufficient=~known)


def outcomes(price,h):
    """At t, the first included return starts at the t+1 close. Complete through t+16."""
    fwd = change(price,10).shift(-11)
    held = np.zeros(price.shape,dtype=int)
    complete = fwd.notna()
    for span in range(11,16):
        z = change(price,span).shift(-span-1)
        complete &= z.notna()
        held += (excess(z)>=h/2).to_numpy()
    qualifies = strong(fwd,h)&(held>=3)&complete
    return qualifies.values, complete.values, fwd.values, excess(fwd).values


def group_windows(success):
    """The first qualifying day anchors an event. Joining a group never extends its end."""
    groups = np.full(success.shape,-1,int)
    anchors = []
    last = {}
    for day,code in np.argwhere(success):
        if code not in last or day-anchors[last[code]][0]>20:
            last[code] = len(anchors)
            anchors.append((day,code))
        groups[day,code] = last[code]
    return groups,anchors


def similar(anchors,price):
    # Sensitivity only. Backward-looking daily correlation is not proof of common identity.
    ret = change(price,1).values
    heads,group = [],[]
    for day,code in anchors:
        target = None
        for i in range(len(heads)-1,-1,-1):
            when,other = heads[i]
            if day-when>3:
                break
            pair = ret[max(0,day-60):day][:,[code,other]]
            pair = pair[np.isfinite(pair).all(axis=1)]
            if len(pair)>=30 and pair.std(axis=0).min()>0 and np.corrcoef(pair.T)[0,1]>=.8:
                target = i
                break
        if target is None:
            target = len(heads)
            heads.append((day,code))
        group.append(target)
    return np.asarray(group,dtype=int),len(heads)


def distribution(values):
    values = np.asarray(values)
    values = values[np.isfinite(values)]
    if not len(values):
        return {'n':0}
    p10,mid,p90 = np.percentile(values,[10,50,90])
    return dict(n=len(values),mean=float(values.mean()),p10=p10,median=mid,p90=p90,
                min=float(values.min()),positive=float((values>0).mean()))


def follow(price,t,c,n):
    # t+1 close to t+1+n close. Include entry in the running peak, never forward fill.
    usable = t+1+n<len(price)
    path = price.values[t[usable,None]+1+np.arange(n+1),c[usable,None]]
    use = np.isfinite(path).all(axis=1)
    path = path[use]
    total = path[:,-1]/path[:,0]-1
    rel = excess(change(price,n)).values[t[usable][use]+1+n,c[usable][use]]
    dd = (path/np.maximum.accumulate(path,axis=1)-1).min(axis=1)
    return dict(raw=distribution(total),relative=distribution(rel),drawdown=distribution(dd),
                pending=int((~usable).sum()),lost=int((~use).sum()))


def count_hits(groups,selected):
    hits = groups[selected]
    qualifying = np.flatnonzero(hits>=0)
    ids,offsets = np.unique(hits[qualifying],return_index=True)
    # Offsets are relative to successful rows. Re-map to the full chronological ledger.
    return len(qualifying),(ids,qualifying[offsets])


def paired(months,slots,counts,base):
    diff = counts-base
    names,bucket = np.unique(months,return_inverse=True)
    num = np.bincount(bucket,weights=diff)
    den = np.bincount(bucket)*slots
    rows = np.random.default_rng(728).integers(len(names),size=(3000,len(names)))
    bootstrap = 100*num[rows].sum(axis=1)/den[rows].sum(axis=1)
    worst = int(np.argmin(num/den))
    return dict(delta=float(100*num.sum()/den.sum()),interval=np.percentile(bootstrap,[2.5,97.5]).tolist(),
                worst_month=names[worst],worst_difference=100*num[worst]/den[worst],
                monthly={d:[int(x),int(n)] for d,x,n in zip(names,num,den)})


def run(price,market,state='new',random_runs=100):
    h,k,start,_ = POOLS[market]
    if state not in ('new','restart') or not price.columns.is_monotonic_increasing:
        raise ValueError('unexpected group or order')
    start_at = price.index.get_loc(pd.Timestamp(start))
    end_at = len(price)-16
    if start_at>=end_at:
        raise ValueError('too short')
    scored = slice(start_at,end_at)
    budget = k*(end_at-start_at)
    scores,pools = candidates(price,h)
    mask = pools[state].to_numpy()
    # Selection is locked before computing outcomes. Warm up cooldown on the full prehistory.
    picks = {rule:pick(score,mask,k) for rule,score in scores.items()}
    valid,complete,raw,x = outcomes(price,h)
    windows = mask & valid
    windows[:start_at] = False
    windows[end_at:] = False
    groups,anchors = group_windows(windows)
    clusters,nclusters = similar(anchors,price)
    days = price.index.strftime('%Y-%m-%d').to_numpy()
    months = price.index.strftime('%Y-%m').to_numpy()[scored]
    codes = price.columns.to_numpy()
    methods,credits,ledgers = {},{},[]
    event_rows = []
    for i,(day,c) in enumerate(anchors):
        event_rows.append(dict(id=i,first=days[day],code=str(codes[c]),cluster=int(clusters[i])))
    for rule,full in picks.items():
        selected = full.copy()
        selected[:start_at] = False
        selected[end_at:] = False
        t,c = selected.nonzero()
        ok = complete[t,c]
        raw_hits,(hit_ids,first) = count_hits(groups,selected)
        credits[rule] = np.bincount(t[first]-start_at,minlength=end_at-start_at)
        settled = int(ok.sum())
        gap = price.values[t+1,c]/price.values[t,c]-1
        report = dict(budget=budget,alerts=len(t),empty=budget-len(t),settled=settled,
                      lost=len(t)-settled,windows=raw_hits,events=len(hit_ids),missed=len(anchors)-len(hit_ids),
                      hits_per100=100*len(hit_ids)/budget,duplicates=raw_hits-len(hit_ids),
                      clustered_hits=len(np.unique(clusters[hit_ids])),
                      failed=settled-raw_hits,hit_rate=raw_hits/settled if settled else None,
                      pending_outside_score=int(full[end_at:].sum()),
                      gap=distribution(gap),excess=distribution(x[t[ok],c[ok]]),
                      forward={n:follow(price,t,c,n) for n in (5,10,20)})
        methods[rule] = report
        ledgers.append(pd.DataFrame(dict(rule=rule,session=days[t],code=codes[c],settled=ok,
                                         event=groups[t,c],gap=gap,r10=raw[t,c],x10=x[t,c],
                                         entry=days[t+1],settles=days[t+16])))
    for rule in methods:
        methods[rule]['vs_R5'] = paired(months,k,credits[rule],credits['R5'])
    # Identical ex-ante pool and budget for each independent draw, with separate cooldown.
    rng = np.random.default_rng(20261231)
    controls = []
    for _ in range(random_runs):
        sample = pick(rng.random(mask.shape),mask,k)
        sample[:start_at] = False
        sample[end_at:] = False
        hits,(ids,_) = count_hits(groups,sample)
        mature = int((sample&complete).sum())
        controls.append([100*len(ids)/budget,int(sample.sum()),mature,hits,len(ids),len(anchors)-len(ids)])
    summary = dict(version=VERSION,market=market,group=state,benchmark='full-pool-median',
                   start=days[start_at],last=days[end_at-1],through=days[-1],k=k,h=h,
                   days=end_at-start_at,assets=price.shape[1],budget=budget,
                   rows={s:int(v.to_numpy()[scored].sum()) for s,v in pools.items()},
                   missing_outcomes=int((mask&~complete)[scored].sum()),
                   windows=int(windows.sum()),events=len(anchors),clusters=nclusters,methods=methods,
                   random={name:distribution(v) for name,v in zip(
                       ['hits_per100','alerts','settled','windows','events','missed'],zip(*controls))})
    return summary,pd.concat(ledgers,ignore_index=True),pd.DataFrame(event_rows,columns=['id','first','code','cluster'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--inputs',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--market',choices=POOLS,required=True)
    parser.add_argument('--group',choices=['new','restart'],default='new')
    args = parser.parse_args()
    inputs = private(args.inputs)
    output = private(args.output)
    price = matrix(inputs,args.market)
    report,ledger,events = run(price,args.market,args.group)
    report['input_sha256'] = POOLS[args.market][3]
    report['program_sha256'] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    output.mkdir(parents=True,exist_ok=False)
    (output/'summary.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    ledger.to_csv(output/'alerts.csv',index=False)
    events.to_csv(output/'events.csv',index=False)
    print(VERSION,args.market,args.group,'complete')
