"""Internal journal inspection only. Never produce a public radar page."""
import argparse
import json
import os
from pathlib import Path
import sqlite3
import tempfile

from radar_replay import ROOT, private
import radar_audit
import radar_wafer
from radar_lifecycle import H, RULE, check

PAGE="""<!doctype html>
<html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<meta name="referrer" content="no-referrer">
<title>内部回归测试 · 事件日志</title>
<style>
body{margin:36px auto;padding:0 20px;max-width:820px;font:16px/1.65 -apple-system,BlinkMacSystemFont,sans-serif;color:#24292e;overflow-wrap:anywhere}
h2{font-size:26px;margin:0 0 12px}h4{margin:10px 0}
a{color:#0366d6;text-decoration:none}a:hover{text-decoration:underline}
#radar .curve svg{width:100%;height:auto}
#radar .review{margin:22px 0 16px}
#radar .readout{display:block;min-height:24px}
#radar .annual select{font-size:16px}
#radar .facts li{grid-template-columns:4.7em 1fr}
#radar .facts li b{font-weight:500;color:var(--muted)}
@media(max-width:540px){body{margin:18px auto;padding:0 15px}#radar .facts li{font-size:14px}}
</style>
<main id="radar">
<h2>内部回归测试</h2>
<p>本页核对程序行为，含合成分组与模拟时钟。没有真实市场判断。</p>
<a href="https://yeoninm.github.io/market-radar.html">前往市场主线雷达</a>
<nav aria-label="切换市场"><button data-market="CN">A 股</button>
<button data-market="US">美股</button><button data-market="CRYPTO">Crypto</button></nav>
<div id="screen" aria-live="polite"></div>
<footer>本地研究预览 · 仅回放 · 无真实通知或交易</footer>
</main>"""


def project(base,market):
    key=market.lower()+'-replay'
    data=json.loads(private(base/(key+'.json')).read_text())
    check(data['market']==market and data['schema']=='radar.replay/1' and data['rule']==RULE and
          data['mode']=='replay' and data['delivered_at'] is None,'preview stream')
    screens=[]
    with sqlite3.connect(private(base/(key+'.sqlite')).as_uri()+'?mode=ro',uri=True) as db:
        for (row,) in db.execute('SELECT event FROM events ORDER BY session'):
            event=json.loads(row)
            check(event['market']==market and event['scope']==data['scope'] and event['rule']==RULE and
                  event['clock']==data['clock'] and event['delivered_at'] is None,'mixed preview')
            summary={k:event[k] for k in ('session','decided_at','available','pool_size','tied','input_hash')}
            rows=event['records']
            summary['incomplete']=sum(bool(r['missing']) for r in rows)
            summary['unknown']=sum(bool(r['exit_unknown']) for r in rows)
            summary['total']=len(rows)
            summary['records']=[]
            for r in rows:
                if r['seat'] or r['warning'] or r['exit'] or 'early_alert' in r['flags']:
                    s={k:r[k] for k in ('id','name','first_watch','flags','phase','seat','warning','exit','exit_unknown')}
                    s.update({k:r['features'][k] for k in ('x5','x3','b3','V','x60','b5','b60')})
                    s['via']=5 if r['gates']['fast'] else 60
                    s['votes']=[k for k,v in (r['exit_votes'] or {}).items() if v]
                    summary['records'].append(s)
            screens.append(summary)
    check([s['session'] for s in screens]==data['days'] and
          screens[-1]['input_hash']==data['latest']['input_hash'],'stale report')
    manual=json.loads((ROOT/'assets'/'data'/('radar-narratives-'+market.lower()+'.json')).read_text())
    check(manual['market']==market,'reference market')
    return dict(scope=data['scope'],days=data['days'],screens=screens,waves=data['waves'],outcomes=data['outcomes'],
                manual=manual['stories'],review=next(c for c in data['comparisons'] if c['method']=='E1/3/all'))


def build(folder,prices=None,wafer=None):
    base=private(folder)
    data={key:project(base,key) for key in H}
    data['CN']['archive']=radar_audit.check_archive()[0]
    data['CN']['comparisons']=radar_audit.paths(private(prices)) if prices else []
    data['CN']['wafer']=dict(id=radar_wafer.ID,issuers=list(radar_wafer.DIRECT.values()),source=radar_wafer.SPEC)
    if wafer:
        from radar_contract import stamp
        from datetime import datetime, timezone
        record=json.loads(private(wafer).read_text())
        check(record['id']==radar_wafer.ID and stamp(record['available_at'])<=datetime.now(timezone.utc),'wafer')
        radar_wafer.validate(record,'CN',datetime.now(timezone.utc))
        data['CN']['wafer'].update(proof=record['fundamentals'],received=record['available_at'])
    body=json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(',',':')).replace('<',r'\u003c')
    css=(ROOT/'assets'/'radar.css').read_text()
    script=(ROOT/'assets'/'radar-audit.js').read_text()+'\n'+Path(__file__).with_name('radar_preview.js').read_text()
    with tempfile.NamedTemporaryFile('w',dir=base,encoding='utf8',delete=False) as tmp:
        tmp.write(PAGE.replace('<style>','<style>'+css,1))
        tmp.write('<script id="archive" type="application/json">'+body+'</script>')
        tmp.write('<script>'+script+'</script></html>')
    Path(tmp.name).replace(base/'internal-regression.html')


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',required=True,type=Path)
    p.add_argument('--prices',type=Path)
    p.add_argument('--wafer',type=Path)
    os.umask(0o077)
    args=p.parse_args()
    build(args.out,args.prices,args.wafer)
