"""Retrospective diagnostic, daily bars. No labels are passed to the selector."""
from pathlib import Path
import json, argparse, csv
import numpy as np
import pandas as pd
from types import SimpleNamespace as NS

# minimum 10-bar excess, shortlist size per session, first scored day
SPECS = dict(tdx=(.08,3,'2026-01-05'),sw2=(.08,3,'2024-01-02'),sw3=(.08,3,'2025-09-01'),
             us=(.06,2,'2024-01-02'),crypto=(.15,1,'2024-01-01'),
             cn_theme=(.08,3,'2026-09-01'),ts=(.08,3,'2025-06-03'))
def read(p):
    with Path(p).open(encoding="utf-8-sig",newline="") as stream:
        cols=next(csv.reader(stream))
        if len(set(cols))!=len(cols):raise ValueError("duplicate headers")
    x=pd.read_csv(p,index_col=0,parse_dates=True)
    if x.index.has_duplicates or not x.index.is_monotonic_increasing or x.columns.has_duplicates:
        raise ValueError('bad panel index')
    return x.astype(float)

def inputs(root,market):
    if market=='tdx':
        df=pd.read_csv(root/'tdx.csv',parse_dates=['date'],dtype={'code':str})
        df=df[df.date>='2025-10-10']
        names=dict(zip(df.code,df.name))
        hi,lo,c=[df.pivot(index='date',columns='code',values=j).sort_index() for j in ('high','low','close')]
        if (c.count(axis=1)<399).any() or len(c)!=300: raise ValueError('TDX calendar')
        return c.pct_change(fill_method=None),names,{'closepos':((c-lo)/(hi-lo).replace(0,np.nan)).rolling(3).mean()}
    if market.startswith('sw'):
        sw=root/'sw'
        meta=json.loads((sw/'meta.json').read_text())
        names={k:v for k,v,l,_ in meta if l=='L'+market[-1]}
        rows={}
        for k in names:
            x=pd.read_csv(sw/(k+'.csv'),index_col=0,header=None)
            x.index=pd.to_datetime(x.index.astype(str))
            rows[k]=x
        start='2023-10-09' if market=='sw2' else '2025-06-17'
        cols=[pd.DataFrame({k:x[j] for k,x in rows.items()}).sort_index().loc[start:'2026-09-29'] for j in (2,3,4)]
        hi,lo,c=cols
        if ((hi<c-.011)|(lo>c+.011)|(lo<=0)).any().any():raise ValueError('bad OHLC')
        if ((c.count(axis=1)<(120 if market=='sw2' else 259))).any(): raise ValueError('archive gap')
        return c.pct_change(fill_method=None), names, {'closepos':((c-lo)/(hi-lo).replace(0,np.nan)).rolling(3).mean()}
    r=read(root/(market+'.csv'))
    if market=='us':return r,{i:i for i in r},{'participation':compound(read(root/'us_equal.csv'),3)}
    names={i:i for i in r}
    if market=='ts':names.update(json.loads((root/'ts_names.json').read_text()))
    vol=read(root/(market+('_amount.csv' if market=='ts' else '_volume.csv'))).reindex_like(r)
    share=vol.div(vol.sum(axis=1).replace(0,np.nan),axis=0)
    factors={'turnover':share.rolling(3).mean()/share.shift(3).rolling(15).median().replace(0,np.nan)}
    if market!='crypto':
        b=read(root/(market+'_breadth.csv')).reindex_like(r)
        factors['breadth']=b.rolling(3).mean()
    return r,names,factors

def compound(r,n):
    return np.expm1(np.log1p(r).rolling(n).sum())

def rank(x):
    return x.rank(axis=1,pct=True,method='average')

def features(r,extra,h):
    if (r<=-1).any().any() or np.isinf(r.to_numpy()).any():raise ValueError('invalid returns')
    ret={i:compound(r,i) for i in (1,3,5,10,20)}
    excess={i:x.sub(x.median(axis=1),axis=0) for i,x in ret.items()}
    win=(excess[1]>0).where(r.notna()).rolling(5).mean()
    base=.50*rank(ret[3])+.30*rank(ret[5])+.20*rank(win)
    scores={'R'+str(i):ret[i] for i in (1,3,5,20)}
    scores['pulse']=base
    for k,f in extra.items():scores[k]=.7*base+.3*rank(f)
    if len(extra)>1:scores['joint']=.6*base+.4*sum(rank(f) for f in extra.values())/len(extra)
    valid=ret[20].notna()
    early=valid & (excess[10]<h/2) & (ret[20]<2*h)
    quiet=early & (ret[5]<h/2) & (ret[10]<h) & (ret[20]<h)
    return NS(quiet=quiet,ret=ret,x=excess,scores=scores,valid=valid,early=early,extra=extra)

def picks(score,mask,k,cool=5):
    # Never let a name selected during the previous 5 sessions take a slot again.
    z=score.where(mask).to_numpy()
    order=np.argsort(-z,axis=1,kind='stable')
    last=np.full(z.shape[1],-100)
    ans=np.zeros(z.shape,bool)
    for i,a in enumerate(order):
        sel=a[(last[a]<i-cool)&np.isfinite(z[i,a])][:k]
        last[sel]=i
        ans[i,sel]=True
    return ans

def mix(f,k):
    """At most k-1 tracking tickets and one low-extension ticket. Never backfill."""
    a=f.ret[5].where(f.valid).to_numpy()
    b=f.ret[3].where(f.quiet).to_numpy()
    last=np.full(a.shape[1],-100)
    ans=np.zeros_like(a,dtype=bool)
    for t in range(len(a)):
        for score,n in ((a,k-1),(b,1)):
            v=score[t]
            order=np.argsort(-v,kind='stable')
            sel=order[(last[order]<t-5)&np.isfinite(v[order])][:n]
            last[sel]=t
            ans[t,sel]=True
    return ans

def labels(r,f,h):
    # Future observations are used only in evaluation.
    strong=(f.x[10]>=h)&(f.ret[10]>=h/2)&(rank(f.ret[10])>.9)&f.valid
    hold=[]
    for n in range(1,6):
        q=compound(r,10+n).shift(-n)
        hold.append(q.sub(q.median(axis=1),axis=0)>=h/2)
    raw=(strong & (sum(a.astype(int) for a in hold)>=3)).to_numpy()
    first=np.zeros_like(raw)
    last=np.full(raw.shape[1],-100)
    for t,j in zip(*np.where(raw)):
        if t-last[j]>20:
            first[t,j]=True
            last[j]=t
    first[-5:]=False
    return first

def pct(a):return round(float(a)*100,3) if pd.notna(a) else None
def median(v):return float(np.median(v)) if len(v) else None

def evaluate(r,names,f,events,start,k,h,mkt):
    dates=r.index.strftime('%Y-%m-%d').to_numpy()
    codes=np.asarray(r.columns)
    low=max(int(r.index.searchsorted(start)),25)
    end=len(dates)-6
    if end-low<20:raise ValueError('too short')
    # Score all events with ten prior forecast sessions from the evaluation period.
    ii,jj=np.where(events)
    ok=(ii>=low+10)&(ii<=end)
    ii,jj=ii[ok],jj[ok]
    ev=pd.DataFrame(dict(date=dates[ii],code=codes[jj],name=[names.get(x,x) for x in codes[jj]],
                   ret10=f.ret[10].to_numpy()[ii,jj],excess10=f.x[10].to_numpy()[ii,jj]))
    perf=[];ledger=[];picks_all={}
    # Fully prospective companion outcome: close t+1 through close t+11.
    prospective=f.x[10].shift(-11).to_numpy()
    futret=f.ret[10].shift(-11).to_numpy()
    good=((rank(f.ret[10])>.9)&(f.x[10]>=h)&(f.ret[10]>=h/2)).shift(-11,fill_value=False).to_numpy()
    future=np.zeros_like(events)
    for i,j in zip(*np.where(events)):future[max(0,i-10):i,j]=True
    for method,score in {**f.scores,'mix':None}.items():
        # Compare raw leaderboards and identical low-extension variants.
        for mode in (['raw','early','quiet'] if method!='mix' else ['raw']):
            key=method+'_'+mode
            mask={'raw':f.valid,'early':f.early,'quiet':f.quiet}[mode]
            pick=mix(f,k) if method=='mix' else picks(score,mask,k)
            picks_all[key]=pick

            lead=np.zeros(len(ii),int);pre=np.zeros(len(ii),int)
            for d in range(1,11):
                hit=pick[ii-d,jj];lead[hit]=d
            for d in range(11,16):
                hit=pick[ii-d,jj];pre[hit]=d
            ev[key]=[dates[t-d] if d else '' for t,d in zip(ii,lead)]
            ev[key+'_lead']=lead
            # Each complete alert window has a binary outcome, even where a repeated
            # alert is for the same event. Event recall receives one credit at most.
            a,b=np.where(pick)
            use=(a>=low)&(a<=end-10)
            a,b=a[use],b[use]
            matched=future[a,b]
            y=prospective[a,b]
            ready=np.isfinite(y)
            hit=lead>0;den=len(hit)
            ppre=(ii>=low+15)
            base=mask.to_numpy()[low:end-9]
            neg=(base&~future[low:end-9]).sum()
            perf.append(dict(market=mkt,rule=key,k=k,start=dates[low],last=dates[-1],
                event_from=dates[low+10],event_through=dates[end],alarms_through=dates[end-10],
                events=den,hits=int(hit.sum()),recall=pct(hit.mean()) if den else None,
                lead=median(lead[hit]),early_hits=int((pre[ppre]>0).sum()),early_n=int(ppre.sum()),
                alarms=len(a),true_alerts=int(matched.sum()),fdr=pct((~matched).mean()) if len(a) else None,
                fpr=pct((~matched).sum()/neg) if neg else None,prospective_n=int(ready.sum()),
                forward_strong=pct(good[a,b][ready].mean()) if ready.any() else None,
                mean_excess=pct(np.mean(y[ready])) if ready.any() else None,
                median_excess=pct(median(y[ready])),positive=pct((y[ready]>0).mean()) if ready.any() else None))
            ledger.append(pd.DataFrame(dict(rule=key,date=dates[a],code=codes[b],name=[names.get(x,x) for x in codes[b]],
                x10=f.x[10].to_numpy()[a,b],r5=f.ret[5].to_numpy()[a,b],r20=f.ret[20].to_numpy()[a,b],event_next10=matched,
                future_x10=y,future_r10=futret[a,b],future_strong=np.where(ready,good[a,b],np.nan))))
    return ev,pd.DataFrame(perf),pd.concat(ledger,ignore_index=True),picks_all

def clusters(ev,against='R5_early'):
    # Paired, month-cluster bootstrap of event recall gaps. Not a forecast interval.
    if len(ev)==0:return {}
    rng=np.random.default_rng(728)
    x=(ev.filter(regex='_lead$')>0).astype(int)
    x.columns=x.columns.str[:-5]
    groups=x.groupby(ev.date.str[:7]).sum()
    cnt=ev.groupby(ev.date.str[:7]).size().to_numpy()
    ids=rng.integers(0,len(cnt),size=(3000,len(cnt)))
    means=groups.to_numpy()[ids].sum(axis=1)/cnt[ids].sum(axis=1)[:,None]
    out={}
    for j,key in enumerate(x.columns):
        d=means[:,j]-means[:,x.columns.get_loc(against)]
        out[key]=[pct(i) for i in np.quantile(d,[.025,.975])]
    return out

def run(root,out,mkt):
    h,k,start=SPECS[mkt]
    r,names,extra=inputs(root,mkt)
    r=r.loc['2023-10-01':]
    extra={n:x.reindex_like(r) for n,x in extra.items()}
    f=features(r,extra,h)
    events=labels(r,f,h)
    ev,perf,ledger,flags=evaluate(r,names,f,events,start,k,h,mkt)
    out.mkdir(parents=True,exist_ok=True)
    ev.to_csv(out/(mkt+'_events.csv'),index=False,float_format='%.7f')
    ledger.to_csv(out/(mkt+'_alerts.csv.gz'),index=False,float_format='%.7f',compression={'method':'gzip','mtime':0})
    ci=clusters(ev)
    perf['vs_R5_early_lo']=perf.rule.map(lambda x:ci.get(x,[None,None])[0])
    perf['vs_R5_early_hi']=perf.rule.map(lambda x:ci.get(x,[None,None])[1])
    ci2=clusters(ev,'R5_raw')
    perf['vs_R5_raw_lo']=perf.rule.map(lambda x:ci2.get(x,[None,None])[0])
    perf['vs_R5_raw_hi']=perf.rule.map(lambda x:ci2.get(x,[None,None])[1])
    perf.to_csv(out/(mkt+'_scores.csv'),index=False)
    print(mkt,len(r),len(r.columns),len(ev),r.index[-1])
    print(perf[['rule','hits','recall','lead','early_hits','alarms','fdr','forward_strong','mean_excess']].round(2).to_string(index=False))
    return r,names,f,ev,perf,flags

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--root',type=Path,default=Path('private'))
    p.add_argument('--out',type=Path,default=Path('results'))
    p.add_argument('markets',nargs='+',choices=list(SPECS))
    a=p.parse_args()
    for m in a.markets:run(a.root,a.out,m)
