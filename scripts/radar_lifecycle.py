"""Private G5 daily research stream. No orders, model calls, internet access or delivery."""
from collections import deque
from datetime import date, timedelta
from hashlib import sha256
import json
from math import isfinite
import re
from statistics import mean, median

from radar_contract import close, stamp
from radar_core import sessions
import radar_wafer
from radar_observations import us_close

RULE = 'G5-v1/G4-v0.2/panel-2'
H = {'CN':8, 'US':6, 'CRYPTO':15}
COVERAGE = {'CN':'401 boards, not issuer coverage', 'US':'11 sectors, not every industry',
            'CRYPTO':'53 classified assets, not the full venue'}
HORIZONS = (1,3,5,10,20,60,120)
METHODS = ('E1','PD','R5','G4')


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def fingerprint(data):
    return sha256(json.dumps(data,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def ident(value):
    check(isinstance(value,str) and re.fullmatch(r'[A-Za-z0-9_.-]{1,64}',value),'stable ID')
    return value


def cutoff(market,day):
    return us_close(day) if market=='US' else close(market,day)


def previous(market,day):
    if market=='CRYPTO':
        return (date.fromisoformat(day)-timedelta(days=1)).isoformat()
    return sessions(market,day)[-2]


def timed(source,decision):
    check(stamp(source['source_time'])<=stamp(source['available_at'])<=decision,'future source')


def rank(values):
    # Average tied ranks, one weight per independent theme.
    ordered=sorted(values.values())
    return {k:(ordered.index(v)+(ordered.count(v)+1)/2)/len(values) for k,v in values.items()}


def metrics(bars,returns,bench,members,leaders,age):
    """Return points use percentage units. Do not manufacture turnover for price-only archives."""
    z={'n':len(members),'leaders':leaders,'share':None,'volume':None,'V':None}
    for h in HORIZONS:
        z['r'+str(h)]=z['x'+str(h)]=z['b'+str(h)]=None
        ret=returns[h]
        if age<=h or not members or bench[h] is None or not members<=ret.keys():
            continue
        values=[ret[k] for k in sorted(members)]
        z['r'+str(h)]=mean(values)
        z['x'+str(h)]=mean(values)-bench[h]
        z['b'+str(h)]=sum(x>bench[h] for x in values)/len(values)
    if age>=21 and len(bars)>=21 and members:
        window=bars[-21:]
        if all(b['total'] and b['roster']==bars[-1]['roster'] and members<=b['volume'].keys() for b in window):
            values=[sum(b['volume'][m] for m in sorted(members)) for b in window]
            shares=[v/b['total'] for v,b in zip(values,window)]
            base=median(shares[:-1])
            z.update(volume=values[-1],share=shares[-1],V=shares[-1]/base if base else None)
            if leaders is None:
                leaders=sorted(members,key=lambda k:(-median(b['volume'][k] for b in window[:-1]),k))[:3]
                z['leaders']=leaders
    for h in (3,5):
        z['leader'+str(h)]=([returns[h][k]-bench[h] for k in leaders]
                              if leaders and len(leaders)==3 and z['x'+str(h)] is not None else None)
    return z


def conditions(z,ranks,key):
    def route(short,long):
        if key not in ranks[short] or z['x'+str(long)] is None or z['n']<5:
            return None
        return (z['x'+str(short)]>0 and z['x'+str(long)]>0 and ranks[short][key]>=.90
                and z['b'+str(short)]>=.60)
    fast,slow=route(5,20),route(60,120)
    grade='Q' if fast or slow else ('N' if None in (fast,slow) else 'F')
    strength=max([ranks[h][key] for h,ok in ((5,fast),(60,slow)) if ok],default=None)
    p=(z['x1']>z['x3']/3>z['x5']/5 and z['x3']>0) if z['x5'] is not None else None
    d=(z['b3']>=.60 and sum(x>0 for x in z['leader3'])>=2) if z['leader3'] else None
    m=z['V']>=1.5 if z['V'] is not None else None
    return dict(grade=grade,fast=fast,slow=slow,strength=strength,P=p,D=d,M=m)


def exit_votes(z,drawdown,negative,h):
    if z['x10'] is None or z['V'] is None or not z['leader5']:
        return None
    return dict(drawdown=None if drawdown is None else drawdown<=-h/2,relative=z['x5']<0 and z['x10']<0,
                breadth=z['b5']<=.40,leaders=sum(x<0 for x in z['leader5'])>=2,
                selling=z['V']>=1.5 and z['x1']<0,reversal=negative)


class Wave:
    """Per narrative state. Membership changes never rewrite the confirmed exit basket."""
    def __init__(self):
        self.number=0
        self.pending=None
        self.active=False
        self.qq=self.fail=self.warnings=0
        self.warning=False
        self.last_breadth=None
        self.members=None
        self.leaders=None
        self.base_exit=None
        self.shadow_exit=None
        self.ratio=self.peak=1.
        self.bridge=True

    def advance(self,day,grade,watch,exit_data,proposed,h):
        flags=[]
        self.qq=self.qq+1 if grade=='Q' else 0
        self.fail=self.fail+1 if grade=='F' else 0
        if not self.active and self.pending is None and (watch or grade=='Q'):
            self.pending=day
            flags.append('first_watch')
        if not self.active and self.qq>=2:
            self.active=True
            self.number+=1
            self.members,self.leaders=proposed
            self.warning=False
            self.warnings=0
            self.ratio=self.peak=1.
            self.bridge=True
            self.base_exit=self.shadow_exit=None
            flags.append('confirmed')
            if self.number>1:
                flags.append('restart')
        if not self.active:
            return flags,None,None
        z,benchmark,negative=exit_data
        if 'confirmed' in flags:
            self.last_breadth=z['b5']
            return flags,None,0.
        if grade=='F' and self.fail==1:
            flags.append('diverging')
        if grade=='Q' and z['b5'] is not None and self.last_breadth is not None:
            if z['b5']>=.75 and z['b5']>self.last_breadth:
                flags.append('strengthening')
        self.last_breadth=z['b5']
        if z['r1'] is None or benchmark is None:
            self.bridge=False
        if self.bridge:
            self.ratio*=(100+z['r1'])/(100+benchmark)
            self.peak=max(self.ratio,self.peak)
        dd=100*(self.ratio/self.peak-1) if self.bridge else None
        votes=exit_votes(z,dd,negative,h)
        if self.fail>=3 and self.base_exit is None:
            self.base_exit=day
            flags.append('baseline_exit')
        if votes is None or (dd is None and sum(v is True for v in votes.values())<2):
            self.warnings=0
        else:
            warning=sum(v is True for v in votes.values())>=2
            self.warnings=self.warnings+1 if warning else 0
            if warning!=self.warning:
                flags.append('exit_warning' if warning else 'warning_cleared')
            self.warning=warning
            severe=(dd is not None and dd<=-h and votes['breadth'] and (votes['leaders'] or votes['reversal']))
            if severe or self.warnings>=2:
                self.shadow_exit=day
                flags.extend(['exit','fast_exit' if severe else 'normal_exit'])
                self.active=False
                self.qq=0
        return flags,votes,dd


class Engine:
    """Pass the same dated inputs in both modes. Disclosures are point-in-time additions."""
    def __init__(self,market,mode,scope):
        check(market in H and mode in ('shadow','replay') and bool(scope),'stream')
        self.market,self.mode,self.scope=market,mode,scope
        self.clock='utc-day' if market=='CRYPTO' else 'close'
        self.last=self.last_time=None
        self.seq=0
        self.catalog={}
        self.aliases={}
        self.waves={}
        self.bars=deque(maxlen=121)
        self.cool={}
        self.last_grade={}

    def validate(self,frame):
        check(frame['market']==self.market and frame['clock']==self.clock,'mixed clock')
        day=frame['session']
        end=cutoff(self.market,day)
        at=stamp(frame['decided_at'])
        check(stamp(frame['source_time'])==end and frame['data_version'],'session end')
        check(frame.get('delivered_at') is None,'delivery is separate')
        check(at<end+timedelta(days=1),'stale decision')
        timed(frame,at)
        check(type(frame['pool_size']) is int and frame['pool_size']>0,'pool size')
        if self.last:
            check(previous(self.market,day)==self.last and at>self.last_time,'explicit missing session required')
        prices,vol=frame['prices'],frame['turnover']
        for table in (prices,vol):
            check(all(ident(k) and type(v) in (int,float) and isfinite(v) and v>0 for k,v in table.items()),
                  'invalid quote')
        check(not vol or prices.keys()==vol.keys(),'incomplete panel')
        blocked=frame.get('blocked',[])
        check(isinstance(blocked,list) and all(ident(k) for k in blocked),'trading status')
        if 'quote_clocks' in frame:
            stamps=frame['quote_clocks']
            check(stamps.keys()==prices.keys(),'missing quote clock')
            for clock in stamps.values():
                timed(clock,stamp(frame['available_at']))
                check(stamp(clock['source_time'])==end,'mixed endpoints')
        check(not prices or frame['pool_size']>=len(prices),'universe')
        check(frame.get('missing') if not prices else not frame.get('missing'),'missing state')
        check(isinstance(frame['data_version'],str) and isinstance(frame['updates'],list),'input schema')
        fingerprint(frame)
        changed={}
        aliases=dict(self.aliases)
        for group in frame['updates']:
            timed(group,stamp(frame['available_at']))
            check(stamp(group['source_time'])<=end and group['evidence'] and group['version'],'evidence')
            key=ident(group['id'])
            check(isinstance(group['name'],str) and group['name'] and isinstance(group['aliases'],list)
                  and isinstance(group['members'],list) and len(group['aliases'])==len(set(group['aliases'])),'group')
            check(key not in changed,'duplicate narrative')
            members=frozenset(ident(k) for k in group['members'])
            check(len(members)==len(group['members']),'duplicate issuer')
            for name in [key,group['name'],*group['aliases']]:
                check(isinstance(name,str) and name and aliases.setdefault(name,key)==key,'conflicting alias')
            if key==radar_wafer.ID:
                radar_wafer.validate(group,self.market,stamp(frame['available_at']))
            else:
                check(not group.get('watch_only') and 'fundamentals' not in group,'unknown evidence contract')
            prior=self.catalog.get(key)
            if prior:
                check(stamp(group['available_at'])>=stamp(prior['available_at']),'stale classification')
            check(group.get('catalyst') in (None,'support','denied'),'catalyst')
            changed[key]=dict(group,members=members,since=(prior['since'] if prior and
                              prior['members']==members else self.seq))
        return changed,aliases,at

    def step(self,frame):
        changed,aliases,at=self.validate(frame)
        self.catalog.update(changed)
        self.aliases=aliases
        day=frame['session']
        prices,vol=frame['prices'],frame['turnover']
        # Missing turnover for even one pool member invalidates total volume and V.
        roster=fingerprint(sorted(prices))
        self.bars.append(dict(price=dict(prices),volume=dict(vol),pool_size=frame['pool_size'],roster=roster,
                              total=sum(vol.values()) if len(vol)==frame['pool_size'] else None))
        bars=list(self.bars)
        bench,returns,coverage={},{},{}
        for h in HORIZONS:
            history=bars[-h-1:]
            known=set(prices).intersection(*(b['price'] for b in history)) if len(history)>h else set()
            returns[h]={k:100*(prices[k]/history[0]['price'][k]-1) for k in known}
            reason=('warmup' if len(history)<=h else
                    'incomplete' if any(len(b['price'])!=b['pool_size'] for b in history) else
                    'roster-change' if any(b['roster']!=roster for b in history) else None)
            coverage[str(h)]=dict(eligible=len(known),expected=frame['pool_size'],status=reason or 'full')
            bench[h]=median(returns[h].values()) if known and not reason else None
        z={k:metrics(bars,returns,bench,g['members'],None,self.seq-g['since']+1)
           for k,g in self.catalog.items()}
        ranks={h:rank({k:v['x'+str(h)] for k,v in z.items() if v['n']>=5 and
                       v['x'+str(h)] is not None and v['x'+str(20 if h==5 else 120)] is not None})
               for h in (5,60)}
        gates={k:conditions(v,ranks,k) for k,v in z.items()}
        common={k for k,v in z.items() if v['n']>=5 and v['x5'] is not None and v['V'] is not None
                and v['leader3'] and gates[k]['grade']!='N'}
        alerts={k:[] for k in z}
        for method in METHODS:
            for cap in (1,2,3):
                for subset in ('all','common'):
                    label=f'{method}/{cap}/{subset}'
                    eligible=[]
                    for k,v in z.items():
                        if v['n']<5 or (subset=='common' and k not in common):
                            continue
                        gate=gates[k]
                        valid={'E1':gate['P'] and gate['D'] and gate['M'],
                               'PD':gate['P'] and gate['D'],'R5':v['r5'] is not None,
                               'G4':gate['grade']=='Q' and self.last_grade.get(k)!='Q'}[method]
                        if not valid or self.seq-self.cool.get((label,k),-6)<=5:
                            continue
                        score=v['r5'] if method=='R5' else gate['strength'] if method=='G4' else v['x3']
                        eligible.append((-score,k))
                    for _,k in sorted(eligible)[:cap]:
                        self.cool[label,k]=self.seq
                        alerts[k].append(label)
        records=[]
        for k,group in sorted(self.catalog.items()):
            w=self.waves.setdefault(k,Wave())
            gate=gates[k]
            m=z[k]
            watch=any(gate[a] for a in ('P','D','M')) or changed.get(k,{}).get('catalyst')=='support'
            fixed=metrics(bars,returns,bench,w.members,w.leaders,121) if w.active else m
            f,votes,dd=w.advance(day,gate['grade'],watch,(fixed,bench[1],group.get('catalyst')=='denied'),
                                 (group['members'],m['leaders'] or []),H[self.market])
            if 'E1/3/all' in alerts[k]:
                f.append('early_alert')
            wave=w.pending
            row=dict(id=k,name=group['name'],wave_id=f'{self.market}/{k}/{wave}' if wave else None,
                     evidence=group['evidence'],member_version=group['version'],aliases=group['aliases'],
                     member_source_time=group['source_time'],member_available_at=group['available_at'],
                     catalyst=group.get('catalyst'),members=sorted(group['members']),
                     exit_members=sorted(w.members or ()) if w.active or 'exit' in f else [],
                     features=m,exit_features=fixed if w.active or 'exit' in f else None,
                     gates=gate,alerts=alerts[k],common=k in common,flags=f,confirmed=w.active,first_watch=wave,
                     warning=w.active and w.warning,exit='exit' in f,exit_votes=votes,relative_dd=dd,
                     exit_unknown=w.active and 'confirmed' not in f and (votes is None or dd is None),
                     phase=('exit' if 'exit' in f else 'exit_warning' if w.active and w.warning else
                         'restart' if 'restart' in f else 'confirmed' if 'confirmed' in f else
                         'strengthening' if 'strengthening' in f else 'diverging' if w.active and gate['grade']=='F'
                         else 'tracking' if w.active else 'early_alert' if 'early_alert' in f else
                         'watch' if wave else 'inactive'),
                     missing=frame.get('missing') or ('incomplete-pool' if len(prices)<frame['pool_size'] else
                             'roster-change' if coverage['5']['status']=='roster-change' else
                             'insufficient-history' if m['x5'] is None else
                             'missing-turnover' if m['V'] is None else None),seat=None)
            if group.get('watch_only'):
                row.update(watch_only=True,fundamentals=group['fundamentals'],missing='observation-only')
            records.append(row)
            if 'exit' in f:
                w.pending=None
                w.warning=False
        core=sorted((r for r in records if r['confirmed'] and r['gates']['grade']=='Q'),
                    key=lambda r:(-r['gates']['strength'],r['id']))
        for i,row in enumerate(core[:3],1):
            row['seat']=i
        self.last_grade={k:g['grade'] for k,g in gates.items()}
        self.last,self.last_time=day,at
        self.seq+=1
        return dict(schema='radar.life/1',market=self.market,clock=self.clock,session=day,scope=self.scope,
                    pool_version=roster,benchmark_coverage=coverage,
                    coverage=COVERAGE[self.market],available=len(prices),pool_size=frame['pool_size'],
                    rule=RULE,data_version=frame['data_version'],input_hash=fingerprint(frame),
                    source_time=frame['source_time'],available_at=frame['available_at'],decided_at=frame['decided_at'],
                    delivered_at=None,benchmark={str(n):b for n,b in bench.items()},records=records,
                    tied=len(core)>1 and core[0]['gates']['strength']-core[1]['gates']['strength']<.05)
