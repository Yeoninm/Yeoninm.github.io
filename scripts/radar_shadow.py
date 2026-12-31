"""Local L5-R1 proof view. Makes no inference about leadership from a V1 leaderboard."""
import argparse
from collections import defaultdict
from html import escape
import json
from pathlib import Path
from zoneinfo import ZoneInfo

from radar_contract import stamp, close

ROOT = Path(__file__).resolve().parents[1]
STAGES = {'启动','持续','高位延续','分化','失效'}


def conclusion(doc, findings=()):
    # Reserved for one independently verified, time-stamped result from the method review.
    if len(findings) == 1:
        f = findings[0]
        try:
            if (f['stage'] in STAGES and f['session'] == doc['date']
                    and close('CN',doc['date']) <= stamp(f['available_at']) <= stamp(doc['checked_at'])
                    and f['identity_checked'] is True and f['full_market'] is True
                    and all(isinstance(f[k],str) and f[k].strip() for k in
                            ('name','strength','breadth','catalyst','invalid_if','rule_version'))):
                return (f['name'],f['stage'],[f['strength'],f['breadth'],f['catalyst']],f['invalid_if'])
        except (ValueError,KeyError,TypeError,AttributeError):
            pass
    return ('暂不判定唯一主线','证据不足',[], '补齐可比收盘记录，核对代表股的共同业务、上涨范围和催化来源后再判断。')


def render(doc, findings=()):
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
    title,stage,reasons,condition = conclusion(doc,findings)
    if not reasons:
        top = ordered[0]
        reasons = [f"综合分最高的已展示板块是{top['name']}。只有一份收盘记录，无法判断是否持续增强。"
                   if len(doc['history']) == 1 else '现有名单不足以核对全市场主题间的强弱差距。']
        repeat = max(appearances.values(),key=len,default=[])
        if len(repeat)>1:
            names = '、'.join(x[1] for x in repeat)
            reasons.append(f"{names} 的首位领涨股都是{repeat[0][0]}。同一只股票重复出现，无法证明行情已扩散。")
        else:
            reasons.append('缺少可核实的成分扩散证据。')
        reasons.append('快照没有带时间戳的催化来源。')
    checked = stamp(doc['checked_at']).astimezone(ZoneInfo('Asia/Shanghai')).strftime('%m 月 %d 日 %H:%M')
    facts = ''.join('<li>'+escape(x)+'</li>' for x in reasons)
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
</style><header><a href="https://yeoninm.github.io/">Limin’Log</a></header>
<main><small>A 股 · {escape(doc['date'])} 收盘 · {escape(stage)} · 本地预览</small>
<h1>{escape(title)}</h1><ul>{facts}</ul>
<p><b>{'失效条件' if reasons and stage!='证据不足' else '何时再看'}</b>　{escape(condition)}</p>
<aside>北京时间 {checked} 核对 · 仅供研究</aside></main>
<details><summary>核对板块与领涨股</summary>
<p>当日有 {doc['scored_count']} 个板块可评分。下表为公开榜单合并后的 {len(ordered)} 个非风格板块。
变化为相对上次的名次提升。缺少对比或成分记录时显示“—”。板块 5 日、20 日起点无法核对，严格收益暂缺。
领涨股只反映价格表现，业务关联待核。</p>
<table><thead><tr><th>板块</th><th>名次</th><th>变化</th><th>当日领涨</th></tr></thead>
<tbody>{''.join(lines)}</tbody></table>
<p><a href="https://www.tetegu.cn/concept/">板块来源</a>　<a href="https://yeoninm.github.io/market-radar.html">查看 V1 榜单</a></p></details></html>"""


if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('--output',type=Path,required=True)
    args = cli.parse_args()
    if ROOT in args.output.resolve().parents or args.output.suffix != '.html':
        cli.error('choose a new local HTML file outside checkout')
    snapshot = json.loads((ROOT/'assets/data/market-radar.json').read_text(encoding='utf8'))
    with args.output.open('x',encoding='utf8') as fp:
        fp.write(render(snapshot))
