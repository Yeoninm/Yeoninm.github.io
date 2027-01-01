"""Read-only date preflight for saved V1 source pages. Never fetch or publish."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

from lxml import etree, html
from market_radar import concept_page
from radar_contract import expected
from radar_core import sessions
from radar_v1_guard import SOURCE, private, sentinels


def require(value,reason):
    if not value:
        raise ValueError(reason)


def unique(items):
    doc=dict(items)
    require(len(doc)==len(items),'duplicate chart field')
    return doc


def detail(doc,day):
    links=doc.xpath('//link[@rel="canonical"]/@href')
    require(len(links)==1 and links[0].startswith(SOURCE),'canonical')
    code='/concept/'+links[0][len(SOURCE):]
    require(re.fullmatch(r'/concept/[^/?#]+/',code),'identity')
    visible=' '.join(' '.join(doc.xpath('//body//text()[not(ancestor::script or ancestor::style)]')).split())
    dates=re.findall(r'板块涨跌幅（(\d{4}-\d\d-\d\d)）',visible)
    ends=re.findall(r'数据区间 \d{4}-\d\d-\d\d ~ (\d{4}-\d\d-\d\d)',visible)
    require(len(dates)==len(ends)==1,'headline')
    # Parse the JSON literal only. Do not run page scripts or trust a regenerated label.
    chunks=[a.text for a in doc.xpath('//script') if re.match(r'\s*var\s+S\s*=',a.text or '')]
    require(len(chunks)==1,'chart')
    line=re.sub(r'^\s*var\s+S\s*=\s*','',chunks[0])
    values,n=json.JSONDecoder(object_pairs_hook=unique).raw_decode(line)
    require(line[n:].lstrip().startswith(';') and isinstance(values,dict),'payload')
    axis=values['dates']
    require(isinstance(axis,list) and len(axis)>=21 and all(isinstance(x,str) for x in axis),'short')
    need=list(sessions('CN',day)[-21:])
    checks={'headline':dates[0]==day,'visible_end':ends[0]==day,'series_end':axis[-1]==day,
            'missing_session':day in axis,'window':axis[-21:]==need,
            'ordered':axis==sorted(set(axis)),
            'lengths':all(isinstance(values[k],list) and len(values[k])==len(axis)
                          for k in ('close','pct','up','down','inflow'))}
    return code,axis[-1],[k for k,v in checks.items() if not v]


def preflight(old,main,details,decision):
    day=expected('CN',decision)
    require(old['source']==SOURCE and old['date']<=day,'snapshot identity')
    selected=set(sentinels(old['rank_index']))
    ds,total,page,pages,rows=concept_page(main)
    require(page==1 and pages>0 and len(rows)>0 and total>=len(rows),'main')
    failures=Counter()
    actual=Counter()
    seen=set()
    if ds!=day:
        failures['main_day']+=1
    for doc in details:
        key,end,flags=detail(doc,day)
        require(key not in seen,'duplicate board')
        seen.add(key)
        failures.update(flags)
        actual[end]+=1
    if selected-seen:
        failures['missing_sentinel']=len(selected-seen)
    return dict(expected=day,main=ds,observed_ends=dict(actual),checked=len(seen),
                sentinels=len(selected&seen),failures=dict(failures),
                status='hold' if failures else 'dates-only',publish=False)


def read(path):
    raw=private(path).read_bytes()
    require(len(raw)<=3000000,'oversized')
    return html.fromstring(raw.decode('utf-8'),parser=html.HTMLParser(no_network=True))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--previous',type=Path,required=True)
    p.add_argument('--main',type=Path,required=True)
    p.add_argument('--details',type=Path,required=True,nargs='+')
    p.add_argument('--at',required=True)
    args=p.parse_args()
    try:
        result=preflight(json.loads(args.previous.read_bytes()),read(args.main),
                         [read(f) for f in args.details],args.at)
    except (ValueError,KeyError,TypeError,IndexError,OSError,AttributeError,etree.LxmlError):
        result=dict(status='hold',publish=False,reason='unusable evidence')
    print(json.dumps(result,sort_keys=True))
    if result['status']=='hold':
        raise SystemExit(2)
