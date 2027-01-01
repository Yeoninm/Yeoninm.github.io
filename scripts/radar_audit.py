"""Reconcile the fixed #5 diagnostic and build private, explicitly labelled comparison paths."""
import json
from pathlib import Path
from hashlib import sha256
from statistics import mean

from radar_core import sessions

DATA=Path(__file__).resolve().parents[1]/'assets'/'data'
HISTORY='eae09f277856b19a09a4924e10448c69023a0b72176ad08b5f93ad8079f0aa9a'
NARRATIVES='f8f84c55dbc8dfd08cbfab4fd44ae450ea1ed1e55303d126394c7781ba4b0d00'
PINS={
    'sh688146':'cc76ccec2c0ebef5af5d1a39c7bb330919f41da945f27fd3ce75e48d8a7eafc8',
    'sh688549':'a4e9cf7ac93edecf12caf97c7de7908893ecc12be8e8f9601e6d55d26393809e',
    'sh000300':'6b4cd2fb1f8718a34c01132f66136f6e72e7e66474e8c57672acc4e185d07a93',
    'space-sh000300':'22ae6dd0403e9da12b9a4b472c7cf44557618256d1d3c09cb6ce9f50c84a826a',
    'space-csi':'86b76f740b8bdaa6d5d4433e38ad9ef2f043b0a7e3b537525ea3dc165242fd9a'
}
HALT=['2026-06-23','2026-06-24','2026-06-25']


def require(ok):
    if not ok:
        raise ValueError('audit source mismatch')


def rule_windows(stories):
    return {(w['code'],w['start'],w['last']) for s in stories for w in s['waves']
            if w.get('basis')=='r5'}


def check_source(folder,archive):
    from radar_history import inputs,build
    p,daily,names,lo,k=inputs(folder,'CN')
    require(names.get('880548')=='商业航天' and len(p.columns)==401 and p['880548'].count()==300)
    require(build('CN',p,daily,names,lo,k)==archive)
    return {'pool':len(p.columns),'with_events':len({e['code'] for e in archive['events']}),
            'space_bars':int(p['880548'].count()),'space_events':sum(e['code']=='880548' for e in archive['events'])}


def check_archive():
    raw=(DATA/'radar-history-cn.json').read_bytes()
    notes=(DATA/'radar-narratives-cn.json').read_bytes()
    require(sha256(raw).hexdigest()==HISTORY and sha256(notes).hexdigest()==NARRATIVES)
    h=json.loads(raw)
    stories=json.loads(notes)['stories']
    exact=rule_windows(stories)
    require(len(h['events'])==635 and h['size']==401)
    result=[]
    for e in h['events']:
        n=len(e['move'])
        if n>=20 and min(e['move'][-1],e['rel'][-1])>=1000:
            key=(e['code'],h['dates'][e['at']],h['dates'][e['at']+n-1])
            result.append((*key,n,key in exact))
    return h,result


def read(folder,key):
    raw=json.loads((folder/(key+'.json')).read_bytes())
    if key=='space-csi':
        require(raw['success'] and all(x['indexCode']=='932720' and x['indexNameCnAll']=='中证商业航天主题指数'
                                      for x in raw['data']))
        rows=[(r['tradeDate'],r['indexCode'],r['close']) for r in raw['data']]
    else:
        require(raw['code']==0)
        ticker=key.split('-')[-1]
        rows=raw['data'][ticker]['qfqday' if ticker.startswith('sh688') else 'day']
    require(sha256(json.dumps(rows,separators=(',',':')).encode()).hexdigest()==PINS[key])
    return {r[0].replace('-',''):float(r[2]) for r in rows}


def comparison(name,dates,values,base):
    # Daily rebalanced. Restart on both sides of a suspension. Never bridge a gap.
    ids=[d.replace('-','') for d in dates]
    require(len(ids)>=2 and all(t in series for t in ids for series in [base]+values))
    path=[1.]
    for prev,now in zip(ids,ids[1:]):
        path.append(path[-1]*mean(p[now]/p[prev] for p in values))
    return dict(name=name,dates=dates,start=dates[0],last=dates[-1],marks=[],
                move=[round((v-1)*100,4) for v in path],
                relative=[round(100*(v-base[t]/base[ids[0]]),4) for v,t in zip(path,ids)])


def paths(folder):
    bars={key:read(folder,key) for key in PINS}
    def span(a,b):
        return [s for s in sessions('CN',b) if s>=a]
    def dates(key):
        return [d[:4]+'-'+d[4:6]+'-'+d[6:] for d in bars[key]]
    full=span('2026-03-02','2026-09-30')
    require(dates('sh688146')==[d for d in full if d not in HALT])
    require(dates('sh688549')==dates('sh000300')==full)
    space=span('2026-10-26','2026-12-30')
    require(dates('space-csi')==dates('space-sh000300')==space)
    one,two=bars['sh688146'],bars['sh688549']
    # Start each retrospective comparison after documentary evidence. No contemporary delivery claim.
    return [comparison('中船特气 · 单股',span('2026-04-24','2026-06-22'),[one],bars['sh000300']),
            comparison('中巨芯 · 单股',span('2026-06-10','2026-09-22'),[two],bars['sh000300']),
            comparison('六氟化钨 · 双股停牌前',span('2026-06-10','2026-06-22'),[one,two],bars['sh000300']),
            comparison('六氟化钨 · 双股复牌后',span('2026-06-26','2026-09-22'),[one,two],bars['sh000300']),
            comparison('中证商业航天 · 932720',space,[bars['space-csi']],bars['space-sh000300'])]


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument('--prices',type=Path)
    p.add_argument('--inputs',type=Path)
    args=p.parse_args()
    history,rows=check_archive()
    print(len(history['events']),'events',len(rows),'screened',sum(r[-1] for r in rows),'previously exact')
    if args.inputs:
        from radar_replay import private
        print(check_source(private(args.inputs),history))
    if args.prices:
        from radar_replay import private
        for row in paths(private(args.prices)):
            print(row['name'],row['start'],row['last'],len(row['dates']))
