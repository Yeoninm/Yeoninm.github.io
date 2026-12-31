"""Sensitivity checks, not a parameter search. Re-run after generating the main ledgers."""
from pathlib import Path
import argparse
import numpy as np
import pandas as pd
from engine.radar import inputs, features, picks, labels, SPECS

def event_indices(e,lo):
    i,j=np.where(e)
    ok=(i>=lo+10)&(i<=len(e)-6)
    return i[ok],j[ok]

def recall(sel,ii,jj,pre=False):
    offsets=np.arange(11,16) if pre else np.arange(1,11)
    return sel[ii[:,None]-offsets,jj[:,None]].any(axis=1)

def study(root,out,m):
    h,k,start=SPECS[m]
    r,_,extra=inputs(root,m)
    r=r.loc['2023-10-01':]
    f=features(r,{},h)
    lo=max(int(r.index.searchsorted(start)),25)
    ev=labels(r,f,h)
    ii,jj=event_indices(ev,lo)
    rows=[]
    # Each replicate uses a fresh random ordering on the same eligible names,
    # the same number of available slots and lockout, including in the 11-coin basket.
    seeds=np.random.default_rng(20261231)
    valid=f.valid.to_numpy()
    for n in range(100):
        last=np.full(valid.shape[1],-100)
        p=np.zeros_like(valid)
        for t in range(20,len(r)):
            a=np.flatnonzero(valid[t]&(last<t-5))
            s=seeds.choice(a,size=min(k,len(a)),replace=False)
            p[t,s]=True
            last[s]=t
        rows.append((m,'random',n,recall(p,ii,jj).mean(),recall(p,ii[ii>=lo+15],jj[ii>=lo+15],True).mean()))
    pd.DataFrame(rows,columns=['market','rule','run','recall','pre']).to_csv(out/(m+'_null.csv'),index=False)
    if m!='tdx':return
    checks=[]
    for cut in [.06,.08,.10,.12]:
        f=features(r,{},cut)
        e=labels(r,f,cut)
        ii,jj=event_indices(e,lo)
        ready=ii>=lo+15
        for slots in [1,3,5,10]:
            for rule,score,elig in [('R5_raw',f.ret[5],f.valid),('R3_raw',f.ret[3],f.valid),('R3_quiet',f.ret[3],f.quiet)]:
                p=picks(score,elig,slots)
                hits=recall(p,ii,jj)
                pre=recall(p,ii[ready],jj[ready],True)
                a,b=np.where(p)
                good=(a>=lo)&(a<=len(e)-16)
                matched=e[a[good,None]+np.arange(1,11),b[good,None]].any(axis=1)
                checks.append(dict(threshold=cut,slots=slots,rule=rule,events=len(ii),hits=hits.sum(),recall=hits.mean(),
                  alarms=good.sum(),fdr=1-matched.mean(),pre=pre.mean(),pre_hits=pre.sum(),pre_events=len(pre)))
    pd.DataFrame(checks).to_csv(out/'sensitivity.csv',index=False)
    # Panel assignment unchanged. Group simultaneous, strongly correlated
    # events for a sensitivity check, never for generating alerts.
    e=pd.read_csv(out/'tdx_events.csv',dtype={'code':str})
    group=[]
    for idx,a in e.iterrows():
        i=r.index.get_loc(a.date)
        candidates=[(gid,g) for gid,g in enumerate(group) if i-g[0]<=3]
        pre=r.iloc[max(i-71,0):i-10]
        parent=None
        for gid,g in candidates[::-1]:
            if pre[a.code].corr(pre[g[1]],min_periods=30)>=.80:
                parent=gid
                break
        if parent is None:parent=len(group);group.append((i,a.code))
        e.loc[idx,'cluster']=int(parent)
    e['cluster']=e['cluster'].astype(int)
    e[['date','code','name','cluster']].to_csv(out/'diagnostic_clusters.csv',index=False)
    groups=e.groupby('cluster')
    audit=[]
    for rule in ['R5_raw','R3_quiet','R3_raw','mix_raw']:
        first=groups.date.transform('min')
        found=(e[rule].notna()&(e[rule]<first)).groupby(e.cluster).max()
        audit.append(dict(rule=rule,clusters=len(found),captured=found.sum(),rate=found.mean()))
    pd.DataFrame(audit).to_csv(out/'cluster_summary.csv',index=False)

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--root',type=Path,default=Path('private'))
    ap.add_argument('--out',type=Path,default=Path('results'))
    args=ap.parse_args()
    for m in ['tdx','cn_theme','sw2','sw3','us','crypto']:study(args.root,args.out,m)
