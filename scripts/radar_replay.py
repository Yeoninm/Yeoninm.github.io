"""Offline replay, append-only shadow ingestion and retrospective labels, never public data."""
import argparse
from collections import defaultdict
from datetime import timedelta
import json
from pathlib import Path
import sqlite3
import os
import tempfile
from statistics import median

from radar_lifecycle import Engine, H, RULE, METHODS, check, cutoff, fingerprint
from radar_outcomes import score

ROOT=Path(__file__).resolve().parents[1]
VOLUME='51242d408362aa391c68c46795bebaa38d40dad00a4606aa9475e2fbb1760160'


def private(p):
    path=Path(p).resolve()
    check(ROOT!=path and ROOT not in path.parents,'use a private directory')
    return path


def frozen(folder,market):
    """Test adapter only. Fixed alphabetical buckets are synthetic, not industry constituents."""
    from radar_forward import matrix, check as verify
    import pandas as pd
    pool={'CN':'tdx','US':'us','CRYPTO':'crypto'}[market]
    prices=matrix(folder,pool).loc['2025-01-01':]
    volume=None
    if market=='CRYPTO':
        verify(folder/'crypto_volume.csv',VOLUME)
        volume=pd.read_csv(folder/'crypto_volume.csv',index_col=0,parse_dates=True).loc['2025-01-01':]
        check(volume.index.equals(prices.index) and set(volume)==set(prices),'volume coverage')
    columns=sorted(prices)
    ids=['asset'+str(i) for i in range(len(columns))]
    for index,(day,line) in enumerate(prices.iterrows()):
        session=day.date().isoformat()
        when=cutoff(market,session)
        visible=when+timedelta(seconds=1)
        updates=[]
        if index==0:
            count=len(ids)//5
            for j in range(count):
                updates.append(dict(id=f'fixture-{j}',name=f'合成分组 {j+1}',members=ids[j::count],
                              aliases=[],version='fixed-test-only',source_time=when.isoformat(),
                              available_at=visible.isoformat(),evidence='synthetic partition, no business claim'))
        values={k:float(line[col]) for k,col in zip(ids,columns) if pd.notna(line[col])}
        amounts={k:float(volume.at[day,col]) for k,col in zip(ids,columns)} if volume is not None else {}
        yield dict(session=session,market=market,clock='utc-day' if market=='CRYPTO' else 'close',
                   prices=values,turnover=amounts,pool_size=len(ids),updates=updates,
                   source_time=when.isoformat(),available_at=visible.isoformat(),
                   decided_at=(visible+timedelta(seconds=1)).isoformat(),data_version=pool+'-archive/test-clock')


def ingest(db,frames,market,mode,scope):
    """Append only and commit an entire batch atomically. Rebuild causal state from the prefix."""
    db.execute('CREATE TABLE IF NOT EXISTS events(session TEXT PRIMARY KEY, raw TEXT, event TEXT)')
    db.execute('BEGIN IMMEDIATE')
    engine=Engine(market,mode,scope)
    seen={}
    try:
        for day,raw,event in db.execute('SELECT session,raw,event FROM events ORDER BY session'):
            item=json.loads(event)
            check(item['scope']==scope and item['rule']==RULE and item['session']==day,'incompatible stream')
            check(engine.step(json.loads(raw))==item,'journal divergence')
            seen[day]=item['input_hash']
        for frame in frames:
            key=frame['session']
            if key in seen:
                check(fingerprint(frame)==seen[key],'conflicting revision')
                continue
            item=engine.step(frame)
            db.execute('INSERT INTO events VALUES (?,?,?)',(key,json.dumps(frame),json.dumps(item,ensure_ascii=False)))
            seen[key]=item['input_hash']
        db.commit()
    except BaseException:
        db.rollback()
        raise
    return [json.loads(row[0]) for row in db.execute('SELECT event FROM events ORDER BY session')]


def bursts(rows,h):
    raw=[]
    for r in rows:
        if not r or r['features']['x5'] is None or r['features']['n']<5:
            raw.append(None)
            continue
        m=r['features']
        raw.append(m['x5']>=h/2 and m['b5']>=.60)
    anchors=[]
    known=[]
    for i,v in enumerate(raw):
        ok=i+3<len(raw) and None not in raw[i:i+4]
        known.append(ok)
        if not ok or not v or sum(raw[i+1:i+4])<2:
            continue
        if not anchors or i-anchors[-1]>20:
            anchors.append(i)
    return anchors,known


def evaluate(events,method='E1',cap=3,subset='all'):
    """Anchors use future data only here, after the stream has been committed."""
    check(method in METHODS and cap in (1,2,3) and subset in ('all','common'),'comparison')
    dates=[v['session'] for v in events]
    size=len(dates)
    by_id={}
    for i,v in enumerate(events):
        for row in v['records']:
            if row['id'] not in by_id:
                by_id[row['id']]=[None]*size
            by_id[row['id']][i]=row
    budget=cap*size
    label=f'{method}/{cap}/{subset}'
    signals=[]
    missed=[]
    bursts_total=unknown_anchors=0
    fired=set()
    for key,rows in sorted(by_id.items()):
        anchors,known=bursts(rows,H[events[0]['market']])
        def comparable(start,stop):
            return (0<=start<=stop<size and all(known[start:stop+1]) and
                    (subset=='all' or all(v and v['common'] for v in rows[start:stop+1])))
        # All five alert opportunities must have matured through t+8, independent of method.
        eligible=[a for a in anchors if comparable(a-5,a+4)]
        unknown_anchors+=len(anchors)-len(eligible)
        bursts_total+=len(eligible)
        matched=set()
        for t,r in enumerate(rows):
            if not r or label not in r['alerts']:
                continue
            fired.add(t)
            complete=comparable(t,t+5)
            if any(1<=a-t<=5 and a not in eligible for a in anchors):
                complete=False
            targets=[a for a in eligible if 1<=a-t<=5 and a not in matched]
            lead=None
            result='unknown'
            if complete:
                if targets:
                    lead=targets[0]-t
                    matched.add(targets[0])
                    result='early'
                elif t in anchors:
                    result='same'
                elif any(0<t-a<=5 for a in anchors):
                    result='late'
                else:
                    result='miss'
            confirmed=None
            if complete:
                confirmed=any(v and (not r['wave_id'] or v['wave_id']==r['wave_id']) and
                              (v['confirmed'] or 'confirmed' in v['flags']) for v in rows[t:t+9])
                if not confirmed and any(not v or v['features']['x5'] is None for v in rows[t:t+9]):
                    confirmed=None
            signals.append(dict(session=dates[t],id=key,result=result,lead=lead,confirmed=confirmed))
        missed.extend(dict(session=dates[a],id=key) for a in eligible if a not in matched)
    streak=silent=0
    for i in range(size):
        streak=0 if i in fired else streak+1
        silent=max(streak,silent)
    leads=[s['lead'] for s in signals if s['lead'] is not None]
    unknown=sum(s['result']=='unknown' for s in signals)
    settled=len(signals)-unknown
    hits=len(leads)
    return dict(method=label,signals=signals,missed=missed,alerts=len(signals),anchors=bursts_total,
                unknown_anchors=unknown_anchors,same=sum(s['result']=='same' for s in signals),
                late=sum(s['result']=='late' for s in signals),early=hits,recall=hits/bursts_total if bursts_total else None,
                lead_median=median(leads) if hits else None,precision=hits/settled if settled else None,
                unconfirmed=sum(s['confirmed'] is False for s in signals),unknown=unknown,
                false=settled-hits,hits_per100=100*hits/budget if budget else None,
                false_per100=100*(settled-hits)/budget if budget else None,
                worst_false_per100=100*(len(signals)-hits)/budget if budget else None,
                empty=budget-len(signals),longest_silence=silent)


def timeline(events):
    """Keep missing points and unsuccessful waves. The review layer cannot write back to the engine."""
    dates=[v['session'] for v in events]
    rows=defaultdict(list)
    for i,event in enumerate(events):
        for r in event['records']:
            if r['wave_id']:
                rows[r['wave_id']].append((i,r))
    result=[]
    for key,points in rows.items():
        start=points[0][0]
        marks=[dict(day=dates[i],phase=p) for i,r in points for p in r['flags']]
        prices=[1.]
        base=[1.]
        for i,r in points[1:]:
            change=(r['exit_features'] or r['features'])['r1']
            ref=events[i]['benchmark']['1']
            for seq,v in [(prices,change),(base,ref)]:
                seq.append(None if v is None or seq[-1] is None else seq[-1]*(1+v/100))
        result.append(dict(id=key,name=points[0][1]['name'],start=dates[start],last=dates[points[-1][0]],
                           marks=marks,phase=points[-1][1]['phase'],days=len(points),
                           move=[round(100*(x-1),4) if x is not None else None for x in prices],
                           relative=[round(100*(x-y),4) if None not in (x,y) else None for x,y in zip(prices,base)]))
    return result


def report(events,mode,raw=None):
    check(events,'no input')
    check(all(v['market']==events[0]['market'] and v['clock']==events[0]['clock']
              and v['scope']==events[0]['scope'] and v['rule']==RULE and v['delivered_at'] is None
              for v in events),'mixed report')
    comparisons=[]
    for subset in ('all','common'):
        for cap in (1,2,3):
            for method in METHODS:
                item=evaluate(events,method,cap,subset)
                if item['method']!='E1/3/all':
                    item.pop('signals')
                    item.pop('missed')
                comparisons.append(item)
    return dict(schema='radar.replay/1',market=events[0]['market'],clock=events[0]['clock'],
                scope=events[0]['scope'],mode=mode,rule=RULE,days=[e['session'] for e in events],
                coverage=events[-1]['coverage'],waves=timeline(events),latest=events[-1],
                comparisons=comparisons,outcomes=score(events,raw) if raw is not None else [],delivered_at=None)


def main(args):
    base=private(args.out)
    base.mkdir(mode=0o700,parents=True,exist_ok=True)
    if args.fixture:
        frames=frozen(private(args.fixture),args.market)
        scope='diagnostic-synthetic-members-and-clocks'
    else:
        frames=(json.loads(line) for line in private(args.frames).read_text().splitlines() if line.strip())
        scope=args.scope
    key=args.market.lower()+'-'+args.mode
    with sqlite3.connect(base/(key+'.sqlite')) as db:
        events=ingest(db,frames,args.market,args.mode,scope)
        raw=[json.loads(x[0]) for x in db.execute('SELECT raw FROM events ORDER BY session')]
    data=report(events,args.mode,raw)
    dest=base/(key+'.json')
    with tempfile.NamedTemporaryFile('w',dir=base,encoding='utf8',delete=False) as tmp:
        json.dump(data,tmp,ensure_ascii=False,allow_nan=False,separators=(',',':'))
    Path(tmp.name).replace(dest)
    print(args.market,args.mode,len(events),'sessions',len(data['waves']),'waves',fingerprint(events))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--market',required=True,choices=H)
    p.add_argument('--mode',required=True,choices=('replay','shadow'))
    p.add_argument('--out',required=True,type=Path)
    p.add_argument('--scope')
    source=p.add_mutually_exclusive_group(required=True)
    source.add_argument('--fixture',type=Path)
    source.add_argument('--frames',type=Path)
    os.umask(0o077)
    main(p.parse_args())
