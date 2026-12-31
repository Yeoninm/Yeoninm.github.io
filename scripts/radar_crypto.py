"""Read-only bridge for the local 24h BTC-relative tracker. Export public matches only."""
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import re
from statistics import mean

HOUR = 3600000
DAY = 24*HOUR


def public_scan(data):
    # No path, watchlist, account, user setting, or raw scan is copied to the website.
    w = data.get('window')
    if not w or data.get('version') != 4 or w['end']-w['start'] != DAY or w['lastTime'] != w['end']:
        return None
    end = w['end']+300000  # timestamp is the OPEN of the last completed 5-minute candle
    dt = datetime.fromtimestamp(end/1000, timezone.utc)
    if datetime.fromisoformat(data['cutoff'].replace('Z', '+00:00')) != dt:
        return None
    allowed = set(data.get('marketSymbols', []))
    if len(allowed) < 20 or not all(re.fullmatch('[A-Z0-9一-龥]{1,24}USDT', k) for k in allowed):
        return None
    btc = w['lastPrice']
    drop = (btc / w['startPrice'] - 1)*100
    if not math.isfinite(btc) or btc <= 0 or not math.isfinite(drop) or abs(drop-w['drop']) > .001:
        return None
    quotes = {}
    for r in data['rows']:
        symbol = r['symbol']
        if symbol not in allowed:
            continue
        if (symbol in quotes or not all(math.isfinite(r[x]) for x in ('lastPrice','change','excess','maxDrawdown'))
                or r['lastPrice'] <= 0 or abs(r['change']-drop-r['excess']) > .001):
            return None
        quotes[symbol] = (r['lastPrice'], r['excess'], r['change'], r['maxDrawdown'])
    if quotes.keys() != allowed:
        return None
    return end, btc, drop, quotes


def rank(quotes):
    return sorted(quotes, key=lambda k: (-quotes[k][1], k))


def public_table(scan):
    end, _, drop, quotes = scan
    return {'date': datetime.fromtimestamp(end/1000, timezone.utc).strftime('%Y-%m-%d %H:%M'),
            'count': len(quotes), 'btc': round(drop, 2),
            'rows': [{'symbol': s, 'r24': round(quotes[s][2], 2),
                      'excess': round(quotes[s][1], 2), 'dd': round(quotes[s][3], 2)}
                     for s in rank(quotes)[:15]]}


def scan_study(folder, end_date):
    scans = {}
    for file in sorted(Path(folder).glob('*.json')):
        data = json.loads(file.read_text(encoding='utf-8'))
        scan = public_scan(data)
        if not scan or data['cutoff'][:10] > end_date:
            continue
        scans.setdefault(scan[0], scan)
    seq = sorted(scans.values())
    if not seq:
        raise ValueError('no complete 24h public scans')
    last = None
    hits = total = signals = missing = unknown = windows = considered = 0
    returns, durations, drawdowns, exposures = [], [], [], []
    for i, (t, btc, _, quotes) in enumerate(seq):
        # Freeze the decision and denominator before inspecting any follow-up scan.
        if last is not None and t < last + DAY:
            continue
        last = t
        considered += 1
        picks = set(rank(quotes)[:max(1, len(quotes)//10)])
        j = next((j for j in range(i+1, len(seq)) if seq[j][0] >= t+DAY), None)
        if j is None or seq[j][0] > t+30*HOUR:
            continue
        windows += 1
        durations.append((seq[j][0]-t)/HOUR)
        _, new_btc, _, future = seq[j]
        benchmark = (new_btc/btc-1)*100
        missing += len(quotes.keys()-future.keys())
        unknown += len(picks-future.keys())
        for s in quotes.keys() & future.keys():
            start = quotes[s][0]
            gain = (future[s][0]/start-1)*100
            strong = gain >= 5 and gain-benchmark >= 5
            if strong:
                total += 1
                hits += s in picks
                exposures.append(100*len(picks & future.keys())/len(quotes.keys() & future.keys()))
            if s in picks:
                signals += 1
                returns.append(gain)
                peak = start
                worst = 0
                for obs in seq[i+1:j+1]:
                    if s in obs[3]:
                        px = obs[3][s][0]
                        peak = max(peak, px)
                        worst = min(worst, (px / peak - 1)*100)
                drawdowns.append(worst)
    if not windows or not returns:
        raise ValueError('no evaluable crypto windows')
    return {'market': public_table(seq[-1]), 'start': public_table(seq[0])['date'][:10],
            'scans': len(seq), 'decisions': considered, 'windows': windows, 'missing': missing,
            'unknown': unknown, 'hits': hits, 'events': total, 'settled': signals, 'false': signals-hits,
            'baseline': round(mean(exposures), 2) if exposures else None,
            'hours': round(mean(durations), 1), 'mean': round(mean(returns), 2),
            'worst': round(min(drawdowns), 2)}
