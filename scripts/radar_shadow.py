"""Local L5-R2 proof view. Makes no inference about leadership from a V1 leaderboard."""
import argparse
from collections import defaultdict
from html import escape
import json
from pathlib import Path
from zoneinfo import ZoneInfo

from radar_contract import stamp, close

ROOT = Path(__file__).resolve().parents[1]
STAGES = {'启动','持续','高位延续','分化','失效'}


MARKETS = {'CN':'A 股','US':'美股','CRYPTO':'Crypto'}


def selected(market, clock, items):
    """No sorting. Accept the reviewed primary first, then independent evidence groups."""
    accepted = []
    used = set()
    for i,f in enumerate(items):
        try:
            groups = f['evidence_groups']
            ok = (f['market'] == market and f['rule_approved'] is True
                  and f['session'] == clock['date'] and f['stage'] in STAGES
                  and close(market,clock['date']) <= stamp(f['available_at']) <= stamp(clock['checked_at'])
                  and f['identity_checked'] is True and f['full_market'] is True
                  and f['role'] == ('core' if not i else 'secondary')
                  and all(isinstance(f[k],str) and f[k].strip() for k in
                          ('id','name','strength','breadth','catalyst','invalid_if','rule_version'))
                  and isinstance(groups,list) and groups and all(isinstance(g,str) and g for g in groups))
            identity = {('id',f['id']),('name',f['name'])} | {('group',g) for g in groups}
            if ok and not identity.intersection(used):
                accepted.append(f)
                used.update(identity)
                if len(accepted)==3:
                    break
        except (ValueError,KeyError,TypeError,AttributeError,IndexError):
            pass
        if not accepted:
            break
    return accepted


def evidence(items, fallback):
    if not items:
        return '<h1>暂无明确叙事</h1>'+fallback
    parts = []
    for i,f in enumerate(items):
        tag = 'h2' if i else 'h1'
        why = ' · '.join(escape(f[k]) for k in ('strength','breadth','catalyst'))
        parts.append(f'<article data-story="{escape(f["id"])}"><{tag}>{escape(f["name"])}'
                     f'　<small>{escape(f["stage"])}</small></{tag}><p>{why}</p>'
                     f'<aside>失效条件　{escape(f["invalid_if"])}</aside></article>')
    return ''.join(parts)


def proxy_dates(study):
    if not study:
        return {'US':'纽约时间 · 暂无可验证收盘日','CRYPTO':'UTC · 暂无完整日线'}
    us = study['markets']['US']
    close('US',us['date'])
    label = f"纽约时间 {us['date']} 收盘 · {len(us['rows'])} 只行业 ETF"
    scan = study.get('crypto',{}).get('market',{}).get('date')
    utc = 'UTC · 暂无完整日线'
    if scan:
        from datetime import datetime
        when = datetime.strptime(scan,'%Y-%m-%d %H:%M')
        utc = f"{when:%Y-%m-%d %H:%M} UTC · 24 小时扫描"
    return {'US':label,'CRYPTO':utc}


def render(doc, study=None, reviewed=None, audit=False):
    # The CLI is preview-only. Reviewed records are synthetic test inputs, never inferred from prices.
    reviewed = reviewed or {}
    if doc['schema'] != 1 or close('CN',doc['date']) > stamp(doc['checked_at']):
        raise ValueError('invalid V1 snapshot')
    rows,leaders,appearances = {},{},defaultdict(list)
    for key in ('top','emerging','rank_1','rank_5','rank_20'):
        for row in doc[key]:
            if not row['style']:
                rows.setdefault(row['id'],row)
    ordered = sorted(rows.values(),key=lambda x:x['rank'])
    if not ordered or len(ordered)>doc['scored_count']:
        raise ValueError('inconsistent coverage')
    for item in doc['leaders']:
        if item['id'] not in rows or item.get('status') != 'ok' or not item['stocks']:
            continue
        first = item['stocks'][0]
        leaders[item['id']] = first['name']
        appearances[first['code']].append((first['name'],item['name']))
    checked = stamp(doc['checked_at']).astimezone(ZoneInfo('Asia/Shanghai')).isoformat(sep=' ',timespec='minutes')[5:16]
    top = ordered[0]
    reasons = [f"综合分最高的已展示板块是{top['name']}。只有一份收盘记录，无法判断是否持续增强。"
               if len(doc['history']) == 1 else '现有名单不足以核对全市场主题间的强弱差距。']
    repeat = max(appearances.values(),key=len,default=[])
    if len(repeat)>1:
        names = '、'.join(x[1] for x in repeat)
        reasons.append(f"{names} 的首位领涨股都是{repeat[0][0]}。同一只股票重复出现，无法证明行情已扩散。")
    else:
        reasons.append('缺少可核实的成分扩散证据。')
    reasons.append('快照未提供可核实的事件及发生时间。')
    fallback = {
        'CN':'<ul>'+''.join('<li>'+escape(x)+'</li>' for x in reasons)+'</ul>'
             '<p><b>何时再看</b>　补齐收盘记录，核实相关公司的共同业务和事件来源后再判断。</p>',
        'US':'<p>行业 ETF 只能反映部分行业的强弱。缺少跨行业公司的业务关联和同期催化证据，无法确认独立叙事。</p>',
        'CRYPTO':'<p>滚动 24 小时扫描不对应完整的 UTC 自然日。还需核实当时的币种覆盖、同类项目扩散和事件来源。</p>'}
    times = dict(CN=doc['date']+' 上海收盘',**proxy_dates(study))
    blocks = {}
    for market in MARKETS:
        clock,items = reviewed.get(market,(doc if market=='CN' else {},[]))
        accepted = selected(market,clock,items)
        if accepted:
            zone = {'US':'纽约收盘','CN':'上海收盘','CRYPTO':'UTC 完整日'}[market]
            times[market] = clock['date']+' '+zone
        note = f'北京时间 {checked} 核对' if market=='CN' else '本地研究样本'
        if accepted:
            note = '可得时间 '+escape(accepted[0]['available_at'])
        state = '已核实' if accepted else '证据不足'
        part = f'<main><small>{escape(times[market])} · {state}</small>'+evidence(accepted,fallback[market])
        blocks[market] = part+f'<aside>{note} · 仅供研究</aside></main>'
    tabs = ''.join(f'<button aria-controls="{m}" aria-pressed="{str(m=="CN").lower()}">{s}</button>'
                   for m,s in MARKETS.items())
    def history(m):
        href = {'CN':'tdx','US':'us','CRYPTO':'crypto'}[m]
        link = f'<a href="radar-audit.html#{href}">查看 {MARKETS[m]} 回测</a>　' if audit else ''
        return f'<aside class="history">{link}叙事起止时间待核验。</aside>'
    lines = []
    for x in ordered:
        change = x['rank_delta']
        label = '—' if change is None else f'{change:+d}'
        lines.append('<tr data-source-id="'+escape(x['id'])+'">'+''.join('<td>'+escape(v)+'</td>' for v in
                     [x['name'],str(x['rank']),label,leaders.get(x['id'],'—')])+'</tr>')
    return f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>主线判断 · Limin’Log</title>
<style>
:root{{color-scheme:light dark;--ink:#24292f;--link:#0366d6;--muted:#586069;--line:#e1e4e8}}
@media(prefers-color-scheme:dark){{:root{{--ink:#e6edf3;--link:#79b8ff;--muted:#adb8c4;--line:#39424e}}}}
body{{font:16px/1.75 -apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif;max-width:950px;
margin:30px auto;padding:0 16px;color:var(--ink)}}a,summary{{color:var(--link);text-decoration:none}}
header,details{{display:block;padding:0 0 10px;border-bottom:1px solid var(--line)}}
header a{{font-weight:600;font-size:26px}}small,aside{{color:var(--muted);font-size:14px}}
h1{{font-size:25px;line-height:1.4;margin:8px 0 14px}}main{{max-width:720px;margin:30px 0}}
ul{{padding-left:20px}}li{{margin:8px 0}}summary{{cursor:pointer}}
table{{width:100%;border-collapse:collapse;font-size:14px}}td,th{{padding:8px 2px;border-bottom:1px solid var(--line);text-align:right}}
td:first-child,th:first-child{{text-align:left;max-width:8em}}details{{border-top:1px solid var(--line);padding-top:12px}}
nav{{display:flex;gap:22px;align-items:center;margin-top:18px}}nav small{{margin-left:auto;font-size:12px}}
button{{border:0;padding:6px 0;background:none;color:var(--link);font:inherit;cursor:pointer}}
button[aria-pressed=true]{{font-weight:600;color:var(--ink);box-shadow:inset 0 -2px currentColor}}
article+article{{border-top:1px solid var(--line);margin:22px 0}}h2{{font-size:18px}}
.history{{margin:16px 0}}.history a{{display:inline-block}}
</style><header><a href="https://yeoninm.github.io/">Limin’Log</a></header>
<nav aria-label="切换市场">{tabs}<small>本地预览</small></nav>
<section id="CN">{blocks['CN']}
<details><summary>核对板块与领涨股</summary>
<p>当日有 {doc['scored_count']} 个板块可评分。下表为公开榜单合并后的 {len(ordered)} 个非风格板块。
变化为相对上次的名次提升。缺少对比或成分记录时显示“—”。板块 5 日、20 日起点无法核对，严格收益暂缺。
领涨股只反映价格表现，业务关联待核。</p>
<table><thead><tr><th>板块</th><th>名次</th><th>变化</th><th>当日领涨</th></tr></thead>
<tbody>{''.join(lines)}</tbody></table>
<p><a href="https://www.tetegu.cn/concept/">板块来源</a>　<a href="https://yeoninm.github.io/market-radar.html">查看 V1 榜单</a></p></details>
{history('CN')}</section>
<section id="US" hidden>{blocks['US']}{history('US')}</section>
<section id="CRYPTO" hidden>{blocks['CRYPTO']}{history('CRYPTO')}</section>
<script>
const buttons=document.querySelectorAll('nav button');
function show(key) {{
  for(const b of buttons){{
    const id=b.getAttribute('aria-controls'),on=id===key;
    b.setAttribute('aria-pressed',String(on));
    document.getElementById(id).hidden=!on;
  }}
}}
for (const b of buttons) b.onclick=()=>show(b.getAttribute('aria-controls'));
if(['#CN','#US','#CRYPTO'].includes(location.hash))show(location.hash.slice(1));
</script></html>"""
if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('--output',type=Path,required=True)
    cli.add_argument('--study',type=Path,help='optional private proxy dates only')
    args = cli.parse_args()
    study = None
    if args.study:
        if ROOT in args.study.resolve().parents:
            cli.error('study files belong outside the repository')
        study = json.loads(args.study.read_text(encoding='utf8'))
    if ROOT in args.output.resolve().parents or args.output.suffix != '.html':
        cli.error('choose a new local HTML file outside checkout')
    snapshot = json.loads((ROOT/'assets/data/market-radar.json').read_text(encoding='utf8'))
    with args.output.open('x',encoding='utf8') as fp:
        fp.write(render(snapshot,study,audit=args.output.with_name('radar-audit.html').is_file()))
