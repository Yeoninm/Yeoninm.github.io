"""Offline labels only. Never imported by the trading-session state machine."""
from statistics import mean
from radar_lifecycle import check, fingerprint

COSTS = (0,10,30)


def path(values,start,end):
    if start is None or end is None or end>=len(values) or end<start:
        return None
    nav=peak=1.
    dd=mae=0.
    for change in values[start+1:end+1]:
        if change is None:
            return None
        nav*=1+change/100
        peak=max(peak,nav)
        dd=min(dd,nav/peak-1)
        mae=min(mae,nav-1)
    return dict(change=round((nav-1)*100,6),drawdown=round(dd*100,6),
                adverse=round(mae*100,6),giveback=round(100*(nav/peak-1),6))


def score(events,frames):
    """Paired QQ entries, independent of seats. Track FFF even after X1 closed a wave."""
    check(len(events)==len(frames) and all(fingerprint(f)==e['input_hash'] for f,e in zip(frames,events)),
          'outcome source mismatch')
    dates=[e['session'] for e in events]
    base=[e['benchmark']['1'] for e in events]
    panel=[{r['id']:r for r in e['records']} for e in events]
    total=len(events)
    results=[]
    def day(i):
        return dates[i] if i is not None else None

    for i,book in enumerate(panel):
        for key,r in book.items():
            early='early_alert' in r['flags']
            confirmed='confirmed' in r['flags']
            if not (early or confirmed):
                continue
            members=set(r['exit_members'] if confirmed else r['members'])
            history=[None]*total
            for j in range(i+1,total):
                prev,now=frames[j-1]['prices'],frames[j]['prices']
                if members and members<=prev.keys() and members<=now.keys():
                    history[j]=mean(100*(now[k]/prev[k]-1) for k in sorted(members))

            def fill(t):
                if t is not None:
                    for j in range(t+1,total):
                        if members<=frames[j]['prices'].keys() and not members.intersection(frames[j].get('blocked',())):
                            return j
                return None

            def later(t):
                values={}
                for n in (5,10,20):
                    end=t+n if t is not None else None
                    basket=path(history,t,end)
                    ref=path(base,t,end)
                    if basket:
                        basket.update(excess=round(basket['change']-ref['change'],6) if ref else None,
                                      decline_avoided=max(0.,-basket['change']),upside_missed=max(0.,basket['change']))
                    values[str(n)]=basket
                return values

            entry=fill(i)
            record=dict(id=key,wave=r['wave_id'],signal=dates[i],early=early,confirmed=confirmed,
                        model='next-available-close-proxy',entry=day(entry),forward=later(entry))
            results.append(record)
            if not confirmed:
                continue
            failures=0
            baseline=exit_at=None
            restarts=[]
            uncertain=[]
            for j in range(i+1,total):
                item=panel[j][key]
                failures=failures+1 if item['gates']['grade']=='F' else 0
                if failures>=3 and baseline is None:
                    baseline=j
                if item['wave_id']==r['wave_id']:
                    if item['exit_unknown']:
                        uncertain.append(j)
                    if item['exit']:
                        exit_at=j
                if 'restart' in item['flags']:
                    restarts.append(j)

            def strategy(t,needs_votes):
                sold=fill(t)
                late=entry is None or (t is not None and entry>t)
                until=None if entry is None else entry+20
                if late:
                    sold=None
                mark=min(until,sold) if sold is not None else until
                unknown=(needs_votes and (not r['features']['leaders'] or
                         any(j<until for j in uncertain if until is not None)))
                mature=until is not None and until<total
                value=path(history,entry,mark) if mature and not (late or unknown) else None
                liquidated=sold is not None and sold<=until
                net={}
                for bp in COSTS:
                    cost=bp/10000
                    if value is not None:
                        net[str(bp)]=round((1+value['change']/100)*(1-cost)**(1+int(liquidated)),8)
                    else:
                        net[str(bp)]=None
                held=path(history,entry,sold)
                return dict(signal=day(t),sold=day(sold),unfilled=late or (t is not None and sold is None),
                            incomplete=unknown or not mature,nav20=net,
                            giveback=held['giveback'] if held else None,after=later(sold))

            record['X1']=strategy(exit_at,True)
            record['FFF']=strategy(baseline,False)
            record['delta20']={}
            for bp in map(str,COSTS):
                a,b=record['X1']['nav20'][bp],record['FFF']['nav20'][bp]
                record['delta20'][bp]=round(a-b,8) if None not in (a,b) else None
            record['vs_baseline']=exit_at-baseline if None not in (exit_at,baseline) else None
            record['restart5']=(any(exit_at<j<=exit_at+5 for j in restarts)
                                if exit_at is not None and exit_at+5<total and all(
                                  panel[j][key]['gates']['grade']!='N' for j in range(exit_at+1,exit_at+6))
                                else None)
            record['reentry']='restart' in r['flags'] and entry is not None and not record['X1']['unfilled']
    return results
