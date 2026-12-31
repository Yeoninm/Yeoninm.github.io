"""Matched stock test on the frozen concept sample. Signal at t, diagnosis t+1 to t+11."""
import argparse
from pathlib import Path
import pandas as pd
import numpy as np
from fetch_cn_theme import DATES

def run(cache,out):
    alerts=pd.read_csv(out/'cn_theme_alerts.csv.gz')
    alerts=alerts[alerts.rule=='R5_raw']
    groups={s.split(',')[1]:s.split(',')[2].split('|') for s in (cache/'cn_concepts.txt').read_text(encoding='utf8').splitlines()}
    prices=[];values=[]
    for d in DATES:
        df=pd.read_csv(cache/(d+'.txt'),header=None,dtype={0:str}).set_index(0)
        prices.append(df[1]);values.append(df[1]*df[2])
    ix=pd.to_datetime(DATES)
    price=pd.DataFrame(prices,index=ix)
    v=pd.DataFrame(values,index=ix)
    limit=np.where(price.columns.str.startswith('30'),.205,.105)
    r=price.pct_change(fill_method=None)
    r=r.mask(r.abs()>limit)
    five=np.expm1(np.log1p(r).rolling(5).sum())
    valid=v.rolling(5).mean()
    forward=np.expm1(np.log1p(r).rolling(10).sum()).shift(-11)
    rows=[]
    for alert in alerts.itertuples():
        t=pd.Timestamp(alert.date)
        members=price.columns.intersection(groups[alert.name])
        z=pd.DataFrame({'momentum':five.loc[t,members],'liquidity':valid.loc[t,members]}).dropna()
        if len(z)<5:continue
        z['blend']=.7*z.momentum.rank(pct=True)+.3*z.liquidity.rank(pct=True)
        for rule in z:
            pick=z[rule].idxmax()
            peers=forward.loc[t,z.index.drop(pick)].dropna()
            stock=forward.at[t,pick]
            peer=peers.median() if len(peers)>=.8*(len(z)-1) else np.nan
            rows.append(dict(signal=alert.date,theme=alert.name,rule=rule,pick=pick,eligible=len(z),
                         n_peer_obs=len(peers),r5=z.at[pick,'momentum'],future=stock,peer=peer,gap=stock-peer))
    q=pd.DataFrame(rows)
    q.to_csv(out/'leaders.csv',index=False,float_format='%.7f')
    print(q.dropna().groupby('rule').gap.agg(['size','mean','median',lambda x:(x>0).sum()]))
    print(q.drop_duplicates(['signal','pick','rule']).dropna().groupby('rule').gap.agg(['size','mean','median',lambda x:(x>0).sum()]))

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--cache',type=Path,default=Path('concept_tmp'))
    p.add_argument('--out',type=Path,default=Path('results'))
    args=p.parse_args()
    run(args.cache,args.out)
