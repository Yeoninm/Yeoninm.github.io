"""Frozen v2 rules shared by the daily radar and the historical replay (Python 3.9+)."""
import json
import math
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path
from time import sleep
from urllib.request import Request, urlopen

VERSION = 'rs-1'
HORIZONS = (1, 5, 20, 60, 120)
# Annual exchange notices linked in README. Never extrapolate into an unknown year.
CLOSED = {
    'CN': {
        2025: '0101 0128-0204 0404 0501-0505 0602 1001-1008',
        2026: '0101-0103 0215-0223 0404-0406 0501-0505 0619-0621 0925-0927 1001-1007',
        2027: '0101-0103 0205-0213 0403-0405 0501-0505 0609 0915 1001-1007',
    },
    'US': {
        2025: '0101 0109 0120 0217 0418 0526 0619 0704 0901 1127 1225',
        2026: '0101 0119 0216 0403 0525 0619 0703 0907 1126 1225',
        2027: '0101 0118 0215 0326 0531 0618 0705 0906 1125 1224',
    },
}
BENCH = {'CN': '1.000300', 'US': '107.SPY'}
# Fixed research panel. Exclude the duplicate electronics chemicals level III series.
THEMES = """
0655 1325 1039 1137 0428 1024 1326 1139 1138 1090 1184 1106 1047 1104 1086 1173
1166 1128 1163 1146 1073 1010 1185 1115 1134 1101
""".split()
ETFS = dict(zip('XLB XLC XLE XLF XLI XLK XLP XLRE XLU XLV XLY'.split(),
                '原材料 通信服务 能源 金融 工业 科技 必需消费 房地产 公用事业 医疗保健 可选消费'.split()))
PANELS = {'CN': ['90.BK'+k for k in THEMES], 'US': ['107.'+k for k in ETFS]}
CASES = ['0.301666', '1.688146', '1.688432']
KLINE = 'https://push2his.eastmoney.com/api/qt/stock/kline/get'


@lru_cache(None)
def sessions(market, end):
    last = date.fromisoformat(end)
    days = []
    for year in range(2025, last.year + 1):
        if year not in CLOSED[market]:
            raise ValueError(f'no approved {market} calendar for {year}')
        holidays = [item.split('-') for item in CLOSED[market][year].split()]
        d = date(year, 1, 1)
        while d.year == year and d <= last:
            mmdd = d.strftime('%m%d')
            if d.weekday() < 5 and not any(a[0] <= mmdd <= a[-1] for a in holidays):
                days.append(d.isoformat())
            d += timedelta(days=1)
    return tuple(days)


def window_dates(days):
    if len(days) <= max(HORIZONS):
        raise ValueError('insufficient calendar')
    return {str(n): days[-1-n] for n in HORIZONS}


def read_public(url):
    request = Request(url, headers={'User-Agent': 'LiminMarketRadar/2.0 (limited research summaries)'})
    with urlopen(request, timeout=18) as response:
        if response.geturl() != url:
            raise ValueError('unexpected redirect')
        raw = response.read(3000001)
    if len(raw) > 3000000:
        raise ValueError('response too large')
    sleep(4)
    return raw


def history_bytes(url, sid):
    try:
        return read_public(url)
    except OSError as exc:
        raise ValueError(f'{sid} price request failed: {exc}') from exc


def parse_series(raw, sid, days, required=True):
    obj = json.loads(raw)
    data = obj.get('data')
    if obj.get('rc') != 0 or not data or f"{data['market']}.{data['code']}" != sid:
        raise ValueError(f'{sid} missing or mismatched series')
    allowed = set(days)
    prices = {}
    prev = None
    for line in data['klines']:
        cells = line.split(',')
        if len(cells) != 11:
            raise ValueError(f'{sid} invalid columns')
        d = cells[0]
        if d not in allowed or (prev and d <= prev):
            raise ValueError(f'{sid} off calendar, future or unordered date {d}')
        op, close, high, low, volume = map(float, cells[1:6])
        pct = float(cells[8])
        if (not all(math.isfinite(v) and v > 0 for v in (op, close, high, low, volume))
                or not low <= min(op, close) <= max(op, close) <= high or not math.isfinite(pct)):
            raise ValueError(f'{sid} invalid bar {d}')
        if prev and abs(change(close, prices[prev][1]) - pct) > 0.05:
            raise ValueError(f'{sid} price/return mismatch {d}')
        prices[d] = (op, close)
        prev = d
    if not prices:
        raise ValueError(f'{sid} empty series')
    if required and len(prices) != len(days):
        gaps = sorted(allowed - prices.keys())
        raise ValueError(f'{sid} missing {len(gaps)} sessions including {gaps[:4]}')
    return {'name': ETFS.get(data['code'], data['name']), 'bars': [prices.get(d) for d in days]}


def us_prices(raw, ticker, days):
    obj = json.loads(raw)
    key = f'us{ticker}.AM'
    if obj.get('code') != 0 or key not in obj['data']:
        raise ValueError(f'missing US ETF {ticker}')
    # Tencent returns "day" for these ETFs. Never splice in adjusted bars.
    rows = obj['data'][key]['day']
    if tuple(line[0] for line in rows) != days:
        raise ValueError(f'{ticker} incomplete or unordered US sessions')
    bars = []
    for line in rows:
        op, close, high, low, volume = map(float, line[1:6])
        if (not all(math.isfinite(v) and v>0 for v in (op, close, high, low, volume))
                or not low <= min(op,close) <= max(op,close) <= high
                or (bars and abs(change(close, bars[-1][1])) > 25)):
            raise ValueError(f'{ticker} invalid price or possible split at {line[0]}')
        bars.append((op, close))
    return {'name': ETFS.get(ticker, ticker), 'bars': bars}


def load_panel(market, end, cache=None, cases=False):
    days = sessions(market, end)
    if not days or days[-1] != end:
        raise ValueError(f'{market} closed on {end}')
    if market == 'US':
        days = tuple(d for d in days if d >= '2025-12-08')
    panel = {}
    ids = [BENCH[market]] + PANELS[market] + (CASES if cases and market == 'CN' else [])
    for sid in ids:
        ticker = sid.split('.')[1]
        filename = 'us'+ticker if market == 'US' else sid
        path = Path(cache) / (filename + '.json') if cache else None
        if path and path.is_file():
            raw = path.read_bytes()
        elif market == 'US':
            until = date.fromisoformat(end) + timedelta(days=1)
            url = ('https://web.ifzq.gtimg.cn/appstock/app/fqkline/get'
                   f'?param=us{ticker}.AM,day,2025-12-08,{until},640,qfq')
            raw = history_bytes(url, sid)
        else:
            adjust = int(sid in CASES)
            url = (f'{KLINE}?secid={sid}&klt=101&fqt={adjust}&beg=20250101&end={end.replace("-", "")}'
                   '&fields1=f1,f2,f3,f4,f5,f6&fields2=f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61')
            raw = history_bytes(url, sid)
        panel[sid] = (us_prices(raw, ticker, days) if market == 'US' else
                      parse_series(raw, sid, days, required=sid not in CASES))
        if path and not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
    return days, panel


def change(end, start):
    return (end / start - 1) * 100


def trailing(bars, i, n):
    """No carry-forward, row skipping or endpoint substitution over a suspension."""
    if i < n or i >= len(bars) or None in bars[i-n:i+1]:
        return None
    return change(bars[i][1], bars[i-n][1])


def triggers(bars, bench):
    """Signal depends only on values through i. Suppress repeat alerts for ten sessions."""
    signals = []
    for i in range(5, len(bars)):
        if signals and i - signals[-1] <= 10:
            continue
        r5 = trailing(bars, i, 5)
        if r5 is None or r5 < 2 or r5 - trailing(bench, i, 5) < 1.5:
            continue
        if sum(bars[j][1] > bars[j-1][1] for j in range(i-4, i+1)) >= 3:
            signals.append(i)
    return signals


def current(market, days, panel):
    bench = panel[BENCH[market]]['bars']
    i = len(days)-1
    rows = []
    def trace(bars):
        return [round(change(x[1], bars[-21][1]), 2) for x in bars[-21:]]
    for sid in PANELS[market]:
        item = panel[sid]
        bars = item['bars']
        sig = triggers(bars, bench)
        returns = {f'r{n}': trailing(bars, i, n) for n in HORIZONS}
        if None in returns.values():
            raise ValueError(f'{sid} lacks complete history')
        rel = {n: returns[f'r{n}'] - trailing(bench, i, n) for n in (5, 20)}
        age = i-sig[-1] if sig else None
        if age is not None and age <= 2 and rel[5] > 0:
            status = '新信号'
        elif rel[5] > 0 and rel[20] > 0 and returns['r5'] > 0 and returns['r20'] > 0:
            status = '持续走强'
        elif rel[5] < 0 < rel[20]:
            status = '走弱'
        else:
            status = '观察'
        rows.append({'id': sid, 'name': item['name'], 'trace': trace(bars),
                     'group': 'ETF' if market == 'US' else '板块',
                     'stage': status, 'signal': days[sig[-1]] if sig else None, 'age': age,
                     'excess5': round(rel[5], 2), 'excess20': round(rel[20], 2),
                     **{k: round(v, 2) for k, v in returns.items()}})
    # Ranking is descriptive. Alerts do not require any ex-post top-k membership.
    rows.sort(key=lambda x: (-x['excess5'], -x['excess20'], x['id']))
    for rank, row in enumerate(rows, 1):
        row['rank'] = rank
    return {'date': days[-1], 'from': window_dates(days), 'rows': rows,
            'dates': days[-21:], 'trace': trace(bench),
            'benchmark': panel[BENCH[market]]['name'] if market=='CN' else 'SPY',
            'benchmark5': round(trailing(bench, i, 5), 2)}
