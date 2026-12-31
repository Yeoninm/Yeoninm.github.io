"""Conditional diagnostic. The caller supplies a retrospective basket, never an eligible universe."""
import argparse
from pathlib import Path
import pandas as pd
import numpy as np

def check(prices,market):
    # Five complete changes are required. Exclude the leader before confirming peers.
    perf=prices.pct_change(5,fill_method=None).where(prices.rolling(6).count()==6)
    rel=perf.sub(market.pct_change(5,fill_method=None),axis=0)
    out=[]
    last=-99
    for i,(d,row) in enumerate(rel.iterrows()):
        x=row.dropna().sort_values(ascending=False)
        if len(x)<4:continue
        peers=x.iloc[1:]
        trigger=peers.median()>=.03 and (x>0).mean()>=.6 and i-last>5
        if trigger:last=i
        stock=x.index[0]
        # Forward label, never used by trigger.
        forward=np.nan
        if i+11<len(prices):
            p=prices[stock].iloc[i+1:i+12]
            if len(p.dropna())==11:forward=p.iloc[-1]/p.iloc[0]-1
        out.append(dict(date=d,selected=trigger,leader=stock,r5=perf.loc[d,stock],
                 excess5=x.iloc[0],peer_excess5=peers.median(),breadth=(x>0).mean(),
                 n=len(x),future_r10=forward))
    return pd.DataFrame(out)

def run(a):
    data=pd.read_csv(a.root/'cases.csv')
    early=pd.read_csv(a.root/'cases_early.csv')
    all_rows=[]
    for name in sorted(set(data.group)-{'基准'}):
        source=early if name in ('电力','网络安全') else data
        market=source.loc[source.group=='基准'].set_index('date').sort_index().adj_close
        prices=source[source.group==name].pivot(index='date',columns='name',values='adj_close').reindex(market.index)
        q=check(prices,market)
        q['theme']=name
        all_rows.append(q)
    pd.concat(all_rows,ignore_index=True).to_csv(a.out/'conditional.csv',index=False,float_format='%.7f')

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--root',type=Path,default=Path('private'))
    ap.add_argument('--out',type=Path,default=Path('results'))
    run(ap.parse_args())
