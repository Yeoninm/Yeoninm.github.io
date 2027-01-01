"""Read-only V1 preflight. Quarantine incomplete windows before scoring or publication."""
import argparse
import hashlib
import json
import re
from math import isfinite
from pathlib import Path

from radar_contract import close, expected, stamp
from radar_core import sessions


FIELDS = ('r1','breadth','r5','r20','flow5')
ROLLING = FIELDS[2:]
# A dated snapshot of the producer's daily table alone is insufficient.
SOURCE = 'https://www.tetegu.cn/concept/'


def finite(value):
    return type(value) in (int,float) and isfinite(value)


def summary_rows(snapshot):
    found = {}
    for name in ('top','top_all','emerging','emerging_all','rank_1','rank_1_all',
                 'rank_5','rank_5_all','rank_20','rank_20_all'):
        for row in snapshot.get(name,[]):
            prior = found.setdefault(row['id'],row)
            if any(prior[k]!=row[k] for k in FIELDS):
                raise ValueError('duplicate conflict')
    return found


def diagnostics(prior,now):
    ids = sorted(prior.keys() & now.keys())
    comparable = [i for i in ids if all(finite(t[i].get(k)) for t in (prior,now) for k in ROLLING)]
    same = [i for i in comparable if all(prior[i][k]==now[i][k] for k in ROLLING)]
    return dict(common=len(comparable),equal_windows=len(same),
                changed_daily=sum(prior[i]['r1']!=now[i]['r1'] for i in same))


def sentinels(roster):
    # Select IDs before seeing the new ranking. Old rank, not new membership, defines strata.
    if not roster or len(set(roster.values()))!=len(roster):
        raise ValueError('invalid previous universe')
    buckets = [[],[],[]]
    for code,rank in roster.items():
        if type(rank)!=int or not 1<=rank<=len(roster):
            raise ValueError('invalid rank')
        buckets[min(2,3*(rank-1)//len(roster))].append(code)
    return [code for bucket in buckets
            for code in sorted(bucket,key=lambda i:hashlib.sha256(i.encode()).digest())[:2]]


def interval_count(start,end):
    days = sessions('CN',end)
    return days.index(end)-days.index(start)


class Rejected(ValueError):
    pass


def private(path):
    root=Path(__file__).resolve().parents[1]
    if root in path.resolve().parents:
        raise Rejected('private-path')
    return path


def require(ok,reason):
    if not ok:
        raise Rejected(reason)


def certify(row,proof,dates,decision):
    """Proof must come from an independently checked same-board and same-basis history."""
    end=dates[-1]
    require(proof['id']==row['id'] and proof['source']==SOURCE and proof['basis']=='same-board-close',
            'identity')
    require(proof['detail_day']==proof['chart_end']==end,'detail-day')
    require(0<=row['up']<=row['n'] and 0<=row['down']<=row['n'] and
            0<row['up']+row['down']<=row['n'],'counts')
    require((proof['up'],proof['down'])==(row['up'],row['down']),'detail-counts')
    bars=proof['bars']
    require([b['day'] for b in bars]==list(dates),'missing-session')
    for b in bars:
        require(finite(b['close']) and b['close']>0 and
                close('CN',b['day'])<=stamp(b['available_at'])<=decision,'bar-clock')
    for key,n in [('r1',1),('breadth',0),('r5',5),('r20',20),('flow5',4)]:
        meta=proof['fields'][key]
        start=dates[-1-n]
        require((meta['period_start'],meta['period_end'])==(start,end),key+'-window')
        require(meta['source_revision'] and max(stamp(b['available_at']) for b in bars[-1-n:])
                <=stamp(meta['available_at'])<=decision,key+'-clock')
        require(finite(row[key]) and finite(meta['value']),key+'-value')
        tolerance=.011 if key=='flow5' else .00501
        if key=='breadth':
            derived=100*row['up']/(row['up']+row['down'])
        elif key=='flow5':
            # No assumed additivity across providers. Accept a verified aggregate or certified daily units.
            mode=meta['mode']
            require(meta['unit']=='亿元' and mode in ('verified-total','additive'),'flow-method')
            if mode=='additive':
                require(all(finite(b['net']) for b in bars[-5:]),'flow-gap')
                derived=sum(b['net'] for b in bars[-5:])
            else:
                derived=meta['value']
        else:
            derived=100*(bars[-1]['close']/bars[-1-n]['close']-1)
        require(abs(derived-row[key])<=tolerance and abs(meta['value']-row[key])<=tolerance,key+'-value')


def validate_rows(rows,ids,end,checked,period=None,board=None):
    """Require a separately captured ordered ID list and row clocks, never a copied page date."""
    require(isinstance(rows,list) and rows and isinstance(ids,list) and len(rows)==len(ids),'stock-count')
    require(len(set(ids))==len(ids),'stock-duplicate')
    previous=0
    for code,row in zip(ids,rows):
        require(isinstance(row,dict) and isinstance(code,str) and re.fullmatch(r'[0-9]{6}',code)
                and row['code']==code and isinstance(row['name'],str) and row['name'].strip(),'stock-id')
        require(row['date']==end and close('CN',end)<=stamp(row['source_time'])
                <=stamp(row['available_at'])<=checked,'stock-clock')
        if board is not None:
            require(row['board_id']==board and finite(row['r1']),'leader-board')
        else:
            rank=row['provider_rank']
            require(row['period']==period['kind'] and row['from']==period['from']
                    and type(rank) is int and previous<rank<=period['ranked_page_size']
                    and finite(row['ret']),'stock-period')
            previous=rank


def inspect(old,candidate,evidence,decision_at):
    """Entire scored universe required. Never authorize a partial or post a snapshot."""
    audit={}
    try:
        at=stamp(decision_at)
        ds=candidate['date']
        require(candidate['source']==old['source']==SOURCE and candidate['schema']==old['schema']==1,'scope')
        require(expected('CN',decision_at)==ds and close('CN',ds)<=stamp(candidate['checked_at'])<=at,'clock')
        if ds==old['date']:
            return dict(status='unchanged',publish=False)
        require(ds>old['date'],'regression')
        days=sessions('CN',ds)[-21:]
        require(days[-1]==ds and len(days)==21,'sessions')
        rows=summary_rows(candidate)
        audit=diagnostics(summary_rows(old),rows)
        pool=candidate['rank_index']
        require(len(pool)==candidate['scored_count'] and len(pool)>0,'denominator')
        verify=set(sentinels(old['rank_index']))
        for k in verify:
            p=evidence.get(k)
            require(p and p['detail_day']==p['chart_end']==ds,'sentinel-day')
            if k not in pool:
                require(p['row']['id']==k,'sentinel-id')
                certify(p['row'],p,days,stamp(candidate['checked_at']))
        require(set(rows)<=pool.keys() and set(pool)<=evidence.keys(),'unverified-universe')
        sentinels(pool)
        for code in sorted(pool):
            proof=evidence[code]
            row=proof['row']
            require(row['id']==code and (code not in rows or
                    all(rows[code][k]==row[k] for k in (*FIELDS,'n','up','down'))),'row-mismatch')
            certify(row,proof,days,stamp(candidate['checked_at']))
        require(candidate['leaders'] and len({v['id'] for v in candidate['leaders']})==len(candidate['leaders']),'leaders')
        for v in candidate['leaders']:
            require(v['id'] in pool and v.get('stocks') and v.get('status')=='ok' and
                    evidence[v['id']]['detail_day']==ds,'leader-detail')
            validate_rows(v['stocks'],evidence[v['id']]['leader_ids'],ds,stamp(candidate['checked_at']),board=v['id'])
        for key in ('day','5day','month'):
            period=candidate['stock'][key]
            require(period['to']==ds,'stock-end')
            if key=='day':
                require(period['from'] is None,'stock-day')
            elif key=='5day':
                require(interval_count(period['from'],ds)==5,'stock-five')
            elif key=='month':
                audit['month_intervals']=interval_count(period['from'],ds)
                require(audit['month_intervals']>0,'stock-month')
            require(type(period['ranked_page_size']) is int and period['ranked_page_size']>=len(period['rows'])
                    and period['kind']==key,'stock-list')
            validate_rows(period['rows'],evidence['stock_ids'][key],ds,stamp(candidate['checked_at']),period=period)
        require(abs(len(pool)/old['scored_count']-1)<=.1,'coverage-review')
        return dict(status='verified-shadow',publish=False,audit=audit)
    except (ValueError,KeyError,TypeError,IndexError,AttributeError,ArithmeticError) as exc:
        # Error text and all inputs are private, even when the CLI is used by a scheduler.
        return dict(status='hold',publish=False,reason=str(exc) if isinstance(exc,Rejected) else 'invalid',audit=audit)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--previous',type=Path,required=True)
    p.add_argument('--candidate',type=Path,required=True)
    p.add_argument('--evidence',type=Path)
    p.add_argument('--at',required=True)
    args=p.parse_args()
    old=json.loads(args.previous.read_bytes())
    candidate=json.loads(private(args.candidate).read_bytes())
    evidence=json.loads(private(args.evidence).read_bytes()) if args.evidence else {}
    result=inspect(old,candidate,evidence,args.at)
    print(json.dumps(result))
    if result['status']=='hold':
        raise SystemExit(2)
