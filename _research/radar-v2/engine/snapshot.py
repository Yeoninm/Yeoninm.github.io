"""Build a read-only, dated radar snapshot using only trailing data."""
import argparse, hashlib, json, os, tempfile
from datetime import datetime,timezone
from pathlib import Path
from engine.radar import SPECS,inputs,features,picks,rank
import pandas as pd, numpy as np

def generate(r,names,mkt):
    h,k,start=SPECS[mkt]
    f=features(r,{},h)
    q=picks(f.ret[3],f.quiet,k)
    tracking=picks(f.ret[5],f.valid,k)
    watch=picks(f.ret[5],f.valid,10) if len(r.columns)>=100 else tracking
    r5=f.ret[5].where(f.valid)
    ranks=r5.rank(axis=1,method='min',ascending=False).to_numpy()
    freq=rank(r5).to_numpy()
    r3,r5,r20,x10=[v.to_numpy() for v in [f.ret[3],r5,f.ret[20],f.x[10]]]
    names2=[names.get(c,c) for c in r.columns]
    rows=[]
    for t,d in enumerate(r.index.strftime('%Y-%m-%d')):
        if d<start or t<25:continue
        def name_list(mask,score):
            candidates=np.where(mask)[0]
            ordered=candidates[np.argsort(-score[t,candidates],kind='stable')][:10]
            result=[]
            for j in ordered:
                change=ranks[t-5,j]-ranks[t,j]
                heat=(x10[t,j]>=2*h or r20[t,j]>=3*h)
                if heat:state='过热观察'
                elif freq[t-5,j]>=.9 and (freq[t,j]<.6 or r3[t,j]<0):state='转弱'
                elif freq[t,j]>=.9 and freq[t-5,j]>=.8:state='持续强势'
                elif freq[t,j]>=.9 and freq[t-5,j]<.7:state='新进前列'
                else:state='观察'
                result.append([names2[j],int(ranks[t,j]),None if np.isnan(change) else int(change),
                    *[round(float(a[t,j])*100,2) for a in (r3,r5,x10,r20)],state])
            return result
        weakening=(freq[t-5]>=.9)&(freq[t]<.6)&np.isfinite(r5[t])
        rows.append(dict(date=d,coverage=int(np.isfinite(r5[t]).sum()),
            strength=name_list(np.isfinite(r5[t]),r5),monitor=name_list(watch[t],r5),
            tracking=name_list(tracking[t],r5),quiet=name_list(q[t],r3),
            fading=name_list(weakening,r5)))
    return rows

def export(root,dest,mkt,expected):
    r,names,_=inputs(root.resolve(),mkt)
    r=r.loc['2023-10-01':]
    if expected!=r.index[-1].strftime('%Y-%m-%d'):raise ValueError('wrong close date')
    if r.iloc[-1].notna().sum()<.95*r.notna().sum(axis=1).tail(20).median():raise ValueError('coverage')
    data=generate(r,names,mkt)
    if not data or data[-1]['coverage']==0:raise ValueError('no eligible series')
    payload=dict(schema='radar.v2.1',market=mkt,session=expected,mode='shadow',
        policy='r5-cool5.q3-v1',source_sha256=hashlib.sha256(r.to_csv().encode()).hexdigest(),
        observed_at=datetime.now(timezone.utc).isoformat(),data=data[-1])
    dest.parent.mkdir(exist_ok=True,parents=True)
    if dest.exists():
        old=json.loads(dest.read_text(encoding='utf8'))
        if old['market']!=mkt or old['session']>expected:raise ValueError('rollback or wrong output')
        if old['session']==expected:
            if old['source_sha256']==payload['source_sha256'] and old['data']==payload['data']:return
            raise ValueError('revision needs review')
    with tempfile.NamedTemporaryFile(mode='w',encoding='utf8',dir=dest.parent,delete=False) as stream:
        json.dump(payload,stream,ensure_ascii=False,allow_nan=False)
    os.replace(stream.name,dest)

if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('market',choices=list(SPECS))
    a.add_argument('--expected',required=True)
    a.add_argument('--root',type=Path,default=Path('private'))
    a.add_argument('--out',type=Path,required=True)
    v=a.parse_args()
    export(v.root,v.out,v.market,v.expected)
