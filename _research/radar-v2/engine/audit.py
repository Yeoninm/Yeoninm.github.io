"""Extra coverage, alerts by month and event-by-event research rows."""
import argparse
from pathlib import Path
import pandas as pd
import numpy as np
from engine.radar import SPECS,inputs,features,picks

def audit(root,out,m):
    h,k,start=SPECS[m]
    r,names,ex=inputs(root,m)
    r=r.loc['2023-10-01':]
    f=features(r,{},h)
    e=pd.read_csv(out/(m+'_events.csv'),dtype={'code':str},keep_default_na=False)
    close=r.index.strftime('%Y-%m-%d').to_numpy()
    dates=r.index.get_indexer(pd.to_datetime(e.date))
    codes=r.columns.get_indexer(e.code)
    for key,score,allowed,n in [('watch',f.ret[5],f.valid,10),('track',f.ret[5],f.valid,k),('quiet',f.ret[3],f.quiet,k)]:
        if key=='watch' and len(r.columns)<100:continue
        sel=picks(score,allowed,n)
        for label,d0,d1 in [('hit',1,10),('before',11,15),('late',-5,0)]:
            offsets=np.arange(d1,d0-1,-1)
            bit=sel[dates[:,None]-offsets,codes[:,None]]
            e[key+'_'+label]=np.where(bit.any(axis=1),close[dates-offsets[bit.argmax(axis=1)]],'')
            if label=='before':e.loc[dates<r.index.searchsorted(start)+15,key+'_'+label]='NA'
    e.to_csv(out/(m+'_audit.csv'),index=False)
    days=[]
    for rule,sc,mask,n in [('R5_raw',f.ret[5],f.valid,k),('R3_quiet',f.ret[3],f.quiet,k),('watch',f.ret[5],f.valid,10)]:
        if rule=='watch' and len(r.columns)<100:continue
        a,b=np.where(picks(sc,mask,n))
        z=pd.DataFrame(dict(date=close[a],rule=rule,code=r.columns[b],name=[names.get(x,x) for x in r.columns[b]],
                    r3=f.ret[3].to_numpy()[a,b],r5=f.ret[5].to_numpy()[a,b],x10=f.x[10].to_numpy()[a,b],
                    r20=f.ret[20].to_numpy()[a,b]))
        z=z.loc[z.date>=start].copy()
        z['complete']=z.date<=close[-16]
        days.append(z)
    pd.concat(days,ignore_index=True).to_csv(out/(m+'_picks.csv'),index=False,float_format='%.7f')
    q=e.assign(period=e.date.str[:7])
    print(m, len(q), 'watch', (q.get('watch_hit',pd.Series(dtype=str))!='').sum())
    if m=='tdx':
        z=q.groupby('period').agg(n=('name','size'),watch=('watch_hit',lambda v:v.ne('').sum()),track=('track_hit',lambda v:v.ne('').sum()),quiet=('quiet_hit',lambda v:v.ne('').sum()))
        z.to_csv(out/'monthly.csv')

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--root',type=Path,default=Path('private'))
    ap.add_argument('--out',type=Path,default=Path('results'))
    args=ap.parse_args()
    for m in ['tdx','cn_theme','sw2','sw3','us','crypto']:audit(args.root,args.out,m)
