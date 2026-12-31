"""Generate idempotent, data-minimized review requests locally. No network or ticket creation."""
import argparse, hashlib, json
from pathlib import Path
from datetime import date
from engine.radar import SPECS
import pandas as pd

def propose(out,market,rule='R5_raw'):
    if market not in SPECS or rule not in ('R5_raw','R3_quiet'):raise ValueError('unknown rule')
    data=pd.read_csv(out/(market+'_audit.csv'),dtype={'code':str},keep_default_na=False)
    flags=pd.read_csv(out/(market+'_scores.csv')).set_index('rule').loc[rule]
    days=pd.read_csv(out/(market+'_picks.csv'),keep_default_na=False).date.unique()
    dates=sorted(set(days))
    # The evaluation is at the last closed bar. Wait 5 bars for the hold label,
    # even if enough retention observations came in sooner.
    if dates[-1]!=flags['last']:raise ValueError('inconsistent revisions')
    eligible=data.loc[data.date<=dates[-6]].copy()
    if eligible.empty:return []
    def label(r):
        if r[rule]:return 'hit'
        if rule=='R5_raw' and r.track_late:return 'late'
        if rule=='R5_raw' and r.watch_hit:return 'capacity'
        return 'miss'
    eligible['kind']=eligible.apply(label,axis=1)
    # Only send a cohort, not the identity of any stock or short-lived private signal.
    latest=dates[-6][:7]
    rows=[]
    for (month,kind),g in eligible.groupby([eligible.date.str[:7],'kind']):
        if month>=latest or kind=='hit' or len(g)<3:continue
        version='r5-cool5.q3-v1'
        ticket='|'.join((market,rule,version,month,kind))
        rows.append(dict(schema='research.request/1',id=hashlib.sha256(ticket.encode()).hexdigest()[:16],
          owner='local',market=market,rule=rule,period=month,reason=kind,policy=version,
          test={'late':'compare faster ranking at fixed K','capacity':'test overlap deduplication at fixed K',
                'miss':'compare breadth conditional on matched returns'}[kind],
          gate='same budget, fewer misses without more false alerts',state='queued'))
    return rows
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--results',type=Path,default=Path('results'))
    p.add_argument('market',choices=list(SPECS))
    args=p.parse_args()
    for rule in ['R5_raw','R3_quiet']:
        for row in propose(args.results,args.market,rule):print(json.dumps(row))
