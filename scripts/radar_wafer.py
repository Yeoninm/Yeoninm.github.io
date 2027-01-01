"""Point-in-time semiconductor wafer observation. No price or consensus inference."""
from math import isfinite
from datetime import date, datetime, time
from zoneinfo import ZoneInfo
from urllib.parse import urlsplit
from radar_contract import stamp

ID='CN_SEMI_WAFER_PRICE'
START='2027-01-01T14:42:04Z'
SPEC='https://github.com/Yeoninm/Yeoninm.github.io/issues/4#issuecomment-8283440029'
DIRECT={'605358':'立昂微','688783':'西安奕材','688126':'沪硅产业'}
SOURCES={'sse.com.cn','cninfo.com.cn','eswinsi.com'}
KINDS={'contracts':{'contract_change_pct','order_coverage_pct','asp'},
       'operations':{'capacity','shipments','utilization_pct','new_capacity'},
       'earnings':{'quarterly_adjusted_parent_profit_cny','yoy_cny','qoq_cny','wafer_margin_pct'}}


def require(value):
    if not value:
        raise ValueError('wafer proof')


def validate(group,market,at):
    require(market=='CN' and group['name']=='半导体硅片涨价' and group.get('watch_only') is True
            and not group['aliases'] and set(group['members'])==set(DIRECT) and group['evidence']==SPEC
            and group.get('catalyst')=='support' and stamp(group['source_time'])==stamp(START)
            and stamp(START)<=stamp(group['available_at'])<=at)
    info=group['fundamentals']
    require(set(info)==set(KINDS))
    identities=set()
    for kind,items in info.items():
        require(isinstance(items,list))
        for r in items:
            host=urlsplit(r['url'])
            require(host.scheme=='https' and any(host.hostname==h or (host.hostname or '').endswith('.'+h)
                    for h in SOURCES) and r['source_kind'] in ('issuer','exchange') and r['revision'])
            end=date.fromisoformat(r['period_end'])
            if 'disclosed_on' in r:
                # Date-only filings become usable after that exchange-local calendar day.
                require('disclosed_at' not in r and 'event_at' not in r)
                disclosed=datetime.combine(date.fromisoformat(r['disclosed_on']),time.max,ZoneInfo('Asia/Shanghai'))
                require(date.fromisoformat(r['event_on'])<=disclosed.date())
            else:
                disclosed=stamp(r['disclosed_at'])
                require(stamp(r['event_at'])<=disclosed)
            require(r['issuer'] in DIRECT and r['metric'] in KINDS[kind] and r['basis'] and r['unit']
                    and r['status'] in ('reported','negotiating','signed','effective','planned')
                    and disclosed<=stamp(r['available_at'])<=stamp(group['available_at']))
            require(date.fromisoformat(r['period_start'])<=end)
            if r['status'] in ('reported','effective'):
                require(end<=disclosed.date())
            if r['status']=='effective':
                require(stamp(r['effective_at'])<=disclosed)
            value=r['value']
            require(type(value) in (int,float) and isfinite(value))
            if r['metric'].endswith('_pct'):
                require(r['unit']=='%')
            if r['metric'] in ('order_coverage_pct','utilization_pct'):
                require(0<=value<=100)
            if kind=='earnings':
                q={'03-31':'01-01','06-30':'04-01','09-30':'07-01','12-31':'10-01'}
                require(r['status']=='reported' and r['period_start']==str(end.year)+'-'+q.get(r['period_end'][5:],'')
                        and (r['metric']=='wafer_margin_pct' or r['unit']=='CNY'))
                if r['metric'] in ('yoy_cny','qoq_cny'):
                    require(r['comparison_basis']==r['basis'])
            else:
                require(r['diameter_in'] in (8,12) and r['doping'] in ('light','heavy','unspecified')
                        and r['product'] in ('polished','epitaxial','semiconductor-unspecified'))
                if kind=='contracts':
                    require(r['status']!='planned' and (r['metric']!='asp' or r['status']=='reported'))
                if kind=='operations':
                    require(r['status']=='reported' or (r['metric']=='new_capacity' and r['status']=='planned'))
            key=tuple(r.get(k) for k in ('issuer','metric','basis','diameter_in','doping','product',
                                         'period_start','period_end','status','revision'))
            require(key not in identities)
            identities.add(key)


def candidate(available_at,records=None):
    group=dict(id=ID,name='半导体硅片涨价',aliases=[],members=sorted(DIRECT),version='CN-wafer/1',
               source_time=START,available_at=available_at,evidence=SPEC,catalyst='support',watch_only=True,
               fundamentals=records if records is not None else {k:[] for k in KINDS})
    validate(group,'CN',stamp(available_at))
    return group
