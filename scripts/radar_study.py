"""Retrospective diagnostics. The event detector is never imported by production signals."""
import argparse
import json
from pathlib import Path
from statistics import mean, median

from radar_core import BENCH, PANELS, VERSION, change, current, load_panel, trailing, triggers
from radar_crypto import scan_study

START = '2026-01-01'
END = '2026-12-30'
COST = 0.002  # indicative round-trip haircut, not an observed fill


def avg(xs):
    return round(mean(xs), 2) if xs else None


def events(bars, bench):
    """First qualifying close. Require a fresh crossing and a 20-session separation."""
    result = []
    above = False
    for i in range(10, len(bars)):
        r = trailing(bars, i, 10)
        qualifies = r is not None and r >= 8 and r - trailing(bench, i, 10) >= 5
        if qualifies and not above and (not result or i - result[-1] > 20):
            result.append(i)
        above = qualifies
    return result


def match(signals, i):
    return next((s for s in signals if i-10 <= s < i), None)


def forward(bars, i, n):
    """Enter at the next open, mark at closes through day n. Never shorten the horizon."""
    if i + n >= len(bars) or None in bars[i+1:i+n+1]:
        return None
    start = peak = bars[i+1][0]
    drawdown = 0
    for _, close in bars[i+1:i+n+1]:
        peak = max(close, peak)
        drawdown = min(drawdown, change(close, peak))
    return change(close*(1-COST), start), drawdown


def summarize(days, panel, market, ids, start=START):
    bench = panel[BENCH[market]]['bars']
    outcomes = {5: [], 10: [], 20: []}
    controls = []
    opportunities = []
    settled = false = pending = 0
    baseline = []
    early_base = []
    for sid in ids:
        bars = panel[sid]['bars']
        signals = triggers(bars, bench)
        occurrences = events(bars, bench)
        # Same-instrument baseline: fraction of all eligible dates with an alert
        # in the previous ten sessions. No random seed or test-period fit.
        dates = [i for i, d in enumerate(days) if d >= start]
        exposure = mean(match(signals, i) is not None for i in dates)
        # Before any of the 10 return intervals starts: T-14 ... T-10 at the close.
        early_exposure = mean(any(i-14 <= s <= i-10 for s in signals) for i in dates if i >= 19)
        for i in occurrences:
            if days[i] < start:
                continue
            s = match(signals, i)
            baseline.append(exposure * 100)
            early = next((j for j in signals if i-14 <= j <= i-10), None)
            if i >= 19:
                early_base.append(early_exposure * 100)
            opportunities.append({'id': sid, 'name': panel[sid]['name'], 'date': days[i],
                                  'base': days[i-10], 'early': days[early] if early is not None and i>=19 else None,
                                  'r10': round(trailing(bars, i, 10), 2),
                                  'signal': days[s] if s is not None else None,
                                  'lead': i-s if s is not None else None})
        for i in signals:
            if days[i] < start:
                continue
            if i+10 >= len(days):
                pending += 1
            else:
                settled += 1
                false += not any(i < j <= i+10 for j in occurrences)
            for n, basket in outcomes.items():
                result = forward(bars, i, n)
                if result is not None:
                    basket.append(result)
        # Descriptive unconditional benchmark for the 10-session signal return.
        controls.extend(forward(bars, i, 10)[0] for i in dates if i+10 < len(days))
    leads = [x['lead'] for x in opportunities if x['lead'] is not None]
    return {'size': len(ids), 'hits': len(leads), 'events': len(opportunities),
            'earlyHits': sum(bool(x['early']) for x in opportunities), 'earlyCount': len(early_base),
            'earlyBaseline': avg(early_base),
            'baseline': avg(baseline), 'unconditional10': avg(controls),
            'lead': median(leads) if leads else None, 'settled': settled, 'false': false,
            'pending': pending,
            'forward': {str(n): {'count': len(xs), 'mean': avg([r for r, _ in xs]),
                                 'worst': round(min(dd for _, dd in xs), 2) if xs else None,
                                 'positive': sum(r > 0 for r, _ in xs)}
                        for n, xs in outcomes.items()},
            'episodes': sorted(opportunities, key=lambda x: x['date'], reverse=True)}


# External dates are reporting landmarks, not the first news or the true onset.
# Where no specific day was supplied, use the first qualifying observation in the window.
EXAMPLES = [
    ('网络安全', '90.BK0655', None, '2026-12-29', None, '板块集中上涨',
     'https://m.10jqka.com.cn/20261229/c683375460.shtml'),
    ('电力', '90.BK0428', None, '2026-01-01', '2026-06-30', '上半年首次达标',
     'https://stock.finance.sina.com.cn/stock/go.php/vReport_Show/kind/search/rptid/836061139444/index.phtml'),
    ('企业级 SSD', '90.BK1137', '0.301666', '2026-05-07', None, '大普微两日异动公告',
     'https://disc.static.szse.cn/disc/disk03/finalpage/2026-05-07/8b6af25e-04dc-4525-9f6f-aedf208efa7d.PDF'),
    ('六氟化钨', '90.BK1039', '1.688146', '2026-06-10', None, '中船特气行情报道',
     'https://www.stcn.com/article/detail/3954367.html'),
    ('半导体硅片', '90.BK1325', '1.688432', '2026-04-01', '2026-06-30', '有研硅二季度首次达标',
     'https://quote.eastmoney.com/sh688432.html'),
]


def examples(days, panel):
    bench = panel[BENCH['CN']]['bars']
    result = []
    for label, proxy, stock, start, end, why, url in EXAMPLES:
        subject = panel[stock or proxy]['bars']
        anchor = (days.index(start) if not end else
                  next((i for i in events(subject, bench) if start <= days[i] <= end), None))
        case = {'label': label, 'why': why, 'url': url, 'date': days[anchor] if anchor else None}
        for role, sid in [('proxy', proxy), ('stock', stock)]:
            if not sid:
                continue
            bars = panel[sid]['bars']
            signals = triggers(bars, bench)
            s = match(signals, anchor) if anchor else None
            follow = forward(bars, s, 10) if s is not None else None
            case[role] = {'name': panel[sid]['name'], 'id': sid, 'signal': days[s] if s is not None else None,
                          'lead': anchor-s if s is not None else None,
                          'sameDay': anchor in signals,
                          'full': bool(anchor and trailing(bars, anchor-1, 14) is not None),
                          'r10': round(follow[0], 2) if follow else None,
                          'dd': round(follow[1], 2) if follow else None}
        result.append(case)
    return result


def build(cache, snapshots):
    report = {'version': VERSION, 'start': START, 'end': END, 'markets': {}, 'stats': {}}
    for market, ids in PANELS.items():
        days, panel = load_panel(market, END, cache, cases=True)
        report['markets'][market] = current(market, days, panel)
        report['stats'][market] = summarize(days, panel, market, ids)
        if market == 'CN':
            report['cases'] = examples(days, panel)
            comparison = [s for s in ids if s not in {case[1] for case in EXAMPLES}]
            report['other'] = summarize(days, panel, market, comparison)
            report['other'].pop('episodes')
            # Separate earlier period. No 2026 prices can settle a 2025 alert.
            cut = next(i for i,d in enumerate(days) if d>=START)
            older = {k:dict(v, bars=v['bars'][:cut]) for k,v in panel.items()}
            report['prior'] = summarize(days[:cut], older, market, ids, start='2025-03-01')
            report['prior'].pop('episodes')
    if snapshots:
        report['crypto'] = scan_study(snapshots, END)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--cache', type=Path, required=True, help='private, per-end-date directory')
    parser.add_argument('--crypto-scans', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    if args.output.name == 'market-radar.json' or any(root in x.resolve().parents or root == x.resolve()
                                                      for x in (args.output, args.cache)):
        parser.error('keep research inputs and outputs outside the repository and separate from V1')
    study = build(args.cache, args.crypto_scans)
    args.output.write_text(json.dumps(study, ensure_ascii=False, allow_nan=False, indent=1)+'\n',
                           encoding='utf-8')
