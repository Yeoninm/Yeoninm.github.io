#!/usr/bin/env python3
"""Private Tushare daily snapshots. Python 3.10+, POSIX, TUSHARE_TOKEN.
python fetch_ts.py --out private/ts --end 2026-12-30
Docs: https://tushare.pro/document/2?doc_id=555 (also 556, 557, 26, 27)
"""
import argparse, csv, datetime as dt, fcntl, gzip, hashlib, json, math, os, re
import statistics, tempfile, time, urllib.request, uuid
from pathlib import Path

VERSION = 'ts-pit/1'
CN = dt.timezone(dt.timedelta(hours=8))
FIRST = dt.date(2025, 3, 28)
SCHEMA = {
    'trade_cal': (3000, 'cal_date,is_open'),
    'ts_index': (3000, 'trade_date,ts_code,name,count'),
    'ts_daily': (3000, 'trade_date,ts_code,close,pre_close,amount'),
    'ts_member': (6000, 'trade_date,ts_code,con_code'),
    'daily': (6000, 'trade_date,ts_code,pct_chg'),
}
FILES = ('ts.csv', 'ts_amount.csv', 'ts_breadth.csv', 'ts_coverage.csv')


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def post(api, params, fields):
    token = os.environ.get('TUSHARE_TOKEN', '').strip()
    require(token, 'Set TUSHARE_TOKEN locally, never in source control')
    body = json.dumps(dict(api_name=api, params=params, fields=fields, token=token)).encode()
    request = urllib.request.Request('https://api.tushare.pro', body, {'Content-Type':'application/json'})
    for attempt in range(3):
        time.sleep(.25 + (2**attempt if attempt else 0))
        try:
            with urllib.request.urlopen(request, timeout=45) as response:
                return json.load(response)
        except (OSError, json.JSONDecodeError):
            if attempt == 2:
                raise RuntimeError(f'{api}: transport failure') from None


def pull(api, send, **params):
    cap, fields = SCHEMA[api]
    rows = {}
    for _ in range(500):
        result = send(api, dict(params, offset=len(rows), limit=cap), fields)
        require(result.get('code') == 0, f"{api} failed: {result.get('code')}")
        data = result['data']
        cols, items = data['fields'], data['items']
        more = data.get('has_more', result.get('has_more'))
        require(more in (True, False, None) and len(items) <= cap, f'{api}: page format')
        require(sorted(cols) == sorted(fields.split(',')), f'{api}: fields changed')
        for values in items:
            row = dict(zip(cols, values, strict=True))
            key = row.get('ts_code', row.get('cal_date'))
            if api == 'ts_member':
                key = key, row['con_code']
            require(key and key not in rows, f'{api}: repeated row/page {key}')
            if api != 'trade_cal':
                require(row['trade_date'] == params['trade_date'], f'{api}: wrong trading day')
            rows[key] = row
        if more and not items:
            raise ValueError(f'{api}: incomplete page')
        if not more and len(items) < cap:
            return rows
    raise ValueError(f'{api}: pagination did not finish')


def trading_days(start, end, send):
    fmt = lambda d: d.strftime('%Y%m%d')
    cal = pull('trade_cal', send, exchange='SSE', start_date=fmt(start), end_date=fmt(end))
    dates = [fmt(start+dt.timedelta(days=i)) for i in range((end-start).days+1)]
    require(set(dates) == set(cal), 'calendar gaps')
    require(all(str(row['is_open']) in ('0','1') for row in cal.values()), 'calendar flags')
    days = [d for d in dates if str(cal[d]['is_open']) == '1']
    require(days, 'no trading days')
    return days


def number(v):
    n = float(v)
    require(math.isfinite(n), 'invalid number')
    return n


def build(day, send, floors=(4000, 300)):
    idx, quotes, members, daily = [pull(api, send, trade_date=day)
                                   for api in ('ts_index','ts_daily','ts_member','daily')]
    # A-share codes only. pct_chg is based on the ex-rights reference close.
    stocks = {k: number(v['pct_chg']) / 100 for k,v in daily.items()
              if re.fullmatch(r'(?:6\d{5}\.SH|[03]\d{5}\.SZ|[489]\d{5}\.BJ)', k)}
    require(len(stocks) >= floors[0] and len(idx) >= floors[1], f'{day}: low universe count')
    require(set(quotes) <= set(idx), f'{day}: unknown quote codes')
    med = statistics.median(stocks.values())
    groups = {k: [] for k in idx}
    for k,stock in members:
        require(k in groups and re.fullmatch(r'\d{6}\.(?:SH|SZ|BJ)', stock), 'unknown member')
        groups[k].append(stock)
    unique = {s for _,s in members}
    require(unique and len(unique & stocks.keys())/len(unique) >= .95, f'{day}: stock coverage <95%')
    values, names = {}, {}
    for k, info in idx.items():
        require(re.fullmatch(r'\d{6}\.TS', k) and info['name'], f'{day}: concept key/name')
        names[k] = info['name']  # Current labels for display only.
        n = len(groups[k])
        require(n == number(info['count']), f'{day} {k}: member count mismatch')
        if n == 0:
            continue
        require(k in quotes, f'{day} {k}: missing quote')
        close, prev, amount = (number(quotes[k][f]) for f in ('close','pre_close','amount'))
        require(close > 0 and prev > 0 and amount >= 0, f'{day} {k}: invalid quote')
        observed = [stocks[s] for s in groups[k] if s in stocks]
        coverage = len(observed)/n
        breadth = sum(r > med for r in observed)/len(observed) if coverage >= .90 else None
        values[k] = [close/prev-1, amount, breadth, coverage]
    stats = dict(stocks=len(stocks), median=med, labels=len(idx), active=len(values),
                 members=len(members), covered=len(unique & stocks.keys())/len(unique),
                 low_coverage=sum(row[2] is None for row in values.values()))
    return dict(day=day, schema=VERSION, fetched_at=dt.datetime.now(CN).isoformat(),
                values=values, names=names, stats=stats, groups=groups, stocks=stocks)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(',',':'), allow_nan=False).encode()


def snapshot(root, day, send, refresh, floors):
    prefix = root / day
    pointer = prefix.with_suffix('.sha256')
    if pointer.exists() and not refresh:
        sha = pointer.read_text().strip()
        require(re.fullmatch('[0-9a-f]{64}', sha), f'{day}: cache pointer')
        raw = (root / f'{day}-{sha}.json.gz').read_bytes()
        require(digest(raw) == sha, f'{day}: cache checksum')
        obj = json.loads(gzip.decompress(raw))
        require(obj['schema'] == VERSION and obj['day'] == day, f'{day}: cache version')
    else:
        obj = build(day, send, floors)
        raw = gzip.compress(encode(obj), compresslevel=3, mtime=0)
        sha = digest(raw)
        (root / f'{day}-{sha}.json.gz').write_bytes(raw)
        tmp = prefix.with_suffix('.tmp')
        tmp.write_text(sha)
        tmp.replace(pointer)
    obj.pop('groups')
    obj.pop('stocks')
    obj['cache_sha256'] = sha
    return obj


def run(out, start, end, send=post, refresh=False, floors=(4000,300)):
    out = Path(out).absolute()
    now = dt.datetime.now(CN)
    require(FIRST <= start <= end <= now.date(), 'dates must be 2025-03-28 through today')
    root = out.parent / ('.' + out.name + '-private')
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (root / '.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if out.is_symlink():
            require(out.resolve().parent == root.resolve(), 'foreign output link')
        else:
            require(not out.exists(), '--out must be a new path or a previous snapshot link')
        days = trading_days(start, end, send)
        require(days[-1] < now.strftime('%Y%m%d') or now.hour >= 19, 'TS daily not due yet')
        if out.is_symlink():
            prior = json.loads((out/'ts_manifest.json').read_bytes())
            require(prior['schema'] == VERSION and prior['first'] == days[0]
                    and prior['last'] <= days[-1], 'refusing schema change, window change or rollback')
        dates, rows, names, audit = [], [], {}, []
        for day in days:
            obj = snapshot(root, day, send, refresh, floors)
            stats = obj['stats']
            if audit:
                for key in ('stocks','labels'):
                    require(stats[key] >= .95*audit[-1]['stats'][key], f'{day}: {key} count drop >5%')
            dates.append(dt.datetime.strptime(day, '%Y%m%d').date().isoformat())
            rows.append(obj.pop('values'))
            names.update(obj.pop('names'))
            audit.append(obj)
        cols = sorted(names)
        dest = Path(tempfile.mkdtemp(dir=root, prefix='snapshot-'))
        for i, file in enumerate(FILES):
            with (dest/file).open('w', newline='') as f:
                writer = csv.writer(f, lineterminator='\n')
                writer.writerow(['date']+cols)
                for date, row in zip(dates,rows):
                    writer.writerow([date]+[row[k][i] if k in row else None for k in cols])
        (dest/'ts_names.json').write_bytes(encode(names))
        hashes = {f.name:digest(f.read_bytes()) for f in dest.iterdir()}
        manifest = dict(schema=VERSION, first=days[0], last=days[-1], sessions=audit, sha256=hashes,
                        amount='ts_daily.amount native units', breadth_min_coverage=.90,
                        vendor_vintage='as retrieved, not guaranteed original release')
        (dest/'ts_manifest.json').write_bytes(encode(manifest))
        link = out.parent / ('.ts-' + uuid.uuid4().hex)
        link.symlink_to(dest.relative_to(out.parent), target_is_directory=True)
        link.replace(out)
        return dest


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', required=True)
    p.add_argument('--start', type=dt.date.fromisoformat, default=FIRST)
    p.add_argument('--end', type=dt.date.fromisoformat, required=True)
    p.add_argument('--refresh', action='store_true', help='Capture new vintages without deleting old ones')
    args = p.parse_args()
    print(run(args.out, args.start, args.end, refresh=args.refresh))
