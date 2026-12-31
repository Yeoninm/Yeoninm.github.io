"""Offline crypto export bridge. See docs/bridge.md. Never calls a service."""
import argparse
import csv
from datetime import datetime, timedelta, timezone
import fcntl
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import shutil
import tempfile
from uuid import uuid4

UTC = timezone.utc
DAY = timedelta(days=1)


def options():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("file", type=Path)
    p.add_argument("--out", type=Path, default=Path("private/bridge"))
    p.add_argument("--mode", choices=("auto", "bars", "rank"), default="auto")
    p.add_argument("--rows-key", default="", help="nested array path, e.g. data.items")
    p.add_argument("--as-of", help="historical replay only, ISO 8601 with UTC offset")
    for name, default in (("date", "date"), ("symbol", "symbol"), ("close", "close"),
                          ("volume", "volume_usd"), ("rank", "rank"), ("score", ""),
                          ("closed", "closed")):
        p.add_argument("--"+name+"-col", default=default)
    return p


def stamp(value):
    s = str(value).strip()
    if re.fullmatch(r'\d{10}|\d{13}', s):
        return datetime.fromtimestamp(int(s)/(1000 if len(s)==13 else 1), UTC)
    ts = datetime.fromisoformat(s.replace('Z', '+00:00'))
    if ts.tzinfo is None:
        raise ValueError("timestamp needs a time zone")
    return ts.astimezone(UTC)


def day(value):
    s = str(value).strip()
    if re.fullmatch(r'\d{4}-\d\d-\d\d', s):
        return datetime.strptime(s, '%Y-%m-%d').date()
    dt = stamp(value)
    if dt.strftime('%H%M%S') != '235959' and any((dt.hour, dt.minute, dt.second, dt.microsecond)):
        raise ValueError("expected UTC daily candle, not an intraday observation")
    return dt.date()


def unique(keys):
    result = dict(keys)
    if len(result) != len(keys):
        raise ValueError("duplicate JSON key")
    return result


def unpack(data, a):
    default_day = None
    if a.file.suffix.lower() == ".csv":
        rdr = csv.DictReader(io.StringIO(data))
        if not rdr.fieldnames or len(set(rdr.fieldnames)) != len(rdr.fieldnames):
            raise ValueError("missing or duplicate CSV header")
        rows = list(rdr)
    elif a.file.suffix.lower() == ".json":
        item = json.loads(data, object_pairs_hook=unique)
        if isinstance(item, dict):
            default_day = item.get(a.date_col)
            if a.closed_col in item and str(item[a.closed_col]).strip().lower() not in ('true','1','yes'):
                raise ValueError('unfinished export')
            if a.rows_key:
                for part in a.rows_key.split('.'):
                    item = item[part]
            else:
                item = next((item[k] for k in ('rows','data','items','rankings') if k in item), None)
        rows = item
    else:
        raise ValueError("use a local CSV or JSON file")
    if not isinstance(rows,list) or not rows or not all(isinstance(r,dict) and None not in r for r in rows):
        raise ValueError("expected a nonempty row array")
    present = set().union(*(r.keys() for r in rows))
    mode = a.mode
    if mode == "auto":
        mode = "bars" if a.close_col in present else "rank"
    needed = [a.date_col, a.symbol_col]
    needed += [a.close_col,a.volume_col] if mode=="bars" else [a.score_col or a.rank_col]
    if not all(needed) or len(set(needed)) != len(needed):
        raise ValueError("empty or ambiguous column mapping")
    return mode, rows, default_day


def number(x):
    if isinstance(x,bool):
        raise ValueError("expected numeric field")
    f = float(x)
    if not math.isfinite(f):
        raise ValueError("nonfinite number")
    return f


def build(a, now):
    data = a.file.read_bytes()
    mode, rows, default_day = unpack(data.decode('utf-8-sig'),a)
    latest = now.date()-DAY
    days = {}
    check_closed = any(a.closed_col in row for row in rows)
    for row in rows:
        d = day(row.get(a.date_col,default_day))
        if d>latest or (check_closed and str(row.get(a.closed_col)).strip().lower() not in ('true','1','yes')):
            raise ValueError("future or unfinished UTC bar")
        raw = row[a.symbol_col]
        symbol = raw.strip().upper() if isinstance(raw, str) else ""
        if not re.fullmatch(r'[A-Z0-9][A-Z0-9._/-]{0,47}',symbol) or symbol=='DATE':
            raise ValueError("invalid symbol")
        records = days.setdefault(d,{})
        if symbol in records:
            raise ValueError("duplicate symbol and UTC date")
        if mode == "bars":
            price, volume = number(row[a.close_col]), number(row[a.volume_col])
            if price<=0 or volume<=0:
                raise ValueError("expected positive spot close and USD turnover")
            records[symbol] = (price,volume)
        else:
            value = number(row[a.score_col or a.rank_col])
            if not a.score_col and (value<1 or not value.is_integer()):
                raise ValueError("invalid rank")
            records[symbol] = value
    if max(days) != latest:
        raise ValueError("stale export, expected "+latest.isoformat())
    meta = dict(schema="radar.bridge.v1", mode=mode, through=latest.isoformat(),
                as_of=now.isoformat(), historical_replay=bool(a.as_of),
                sha256=hashlib.sha256(data).hexdigest(), assets=len(days[latest]),
                scoreable=mode=="bars")
    if mode=="rank":
        if len(days)!=1:
            raise ValueError("provide only one closed UTC day for watchlist")
        items = sorted(days[latest].items(), key=lambda p: (-p[1] if a.score_col else p[1],p[0]))
        watch = [dict(symbol=s,rank=i+1,score=x) if a.score_col else dict(symbol=s,rank=int(x))
                 for i,(s,x) in enumerate(items)]
        return meta, {"watch.json":json.dumps({**meta,"items":watch},indent=2)+'\n'}

    dates, symbols = sorted(days),sorted(days[latest])
    if len(symbols)<2 or len(dates)!=(latest-dates[0]).days+1 or any(sorted(r)!=symbols for r in days.values()):
        raise ValueError("need at least two assets and a complete calendar with a consistent universe")
    # The radar needs 25 warmup, 20 scored and 6 trailing return observations.
    first_score = max(dates[0]+26*DAY,datetime(2024,1,1).date())
    if latest<first_score+25*DAY:
        raise ValueError("not enough daily history for radar.py")
    meta.update(first_return=dates[1].isoformat(), return_days=len(dates)-1)
    result = {}
    for name, volume in (('crypto.csv',False),('crypto_volume.csv',True)):
        out = io.StringIO()
        writer = csv.writer(out,lineterminator='\n')
        writer.writerow(['date',*symbols])
        for prev, d in zip(dates,dates[1:]):
            values = [days[d][s][1] if volume else days[d][s][0]/days[prev][s][0]-1 for s in symbols]
            if not all(math.isfinite(v) and v>-1 for v in values) or (volume and not math.isfinite(sum(values))):
                raise ValueError("invalid derived return or turnover")
            writer.writerow([d.isoformat(),*values])
        result[name] = out.getvalue()
    return meta,result


def publish(root,meta,files):
    versions = root/'versions'
    versions.mkdir(parents=True,exist_ok=True)
    with (root/'.lock').open('a') as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        live = root/'current'
        if live.exists():
            previous = json.loads((live/'manifest.json').read_text(encoding='utf8'))
            if previous['through'] > meta['through']:
                raise ValueError("rollback blocked, use a separate replay directory")
        version = Path(tempfile.mkdtemp(dir=versions,prefix=meta["through"]+'-'))
        pointer = root/('.next-'+uuid4().hex)
        try:
            for name, content in files.items():
                (version/name).write_text(content,encoding='utf8')
            (version/'manifest.json').write_text(json.dumps(meta,indent=2)+'\n',encoding='utf8')
            pointer.symlink_to(Path('versions')/version.name,target_is_directory=True)
            os.replace(pointer,live)
        except Exception:
            pointer.unlink(missing_ok=True)
            shutil.rmtree(version,ignore_errors=True)
            raise
    return version


def run(a):
    now = stamp(a.as_of) if a.as_of else datetime.now(UTC)
    if now > datetime.now(UTC):
        raise ValueError("future replay clock")
    meta, files = build(a,now)
    version = publish(a.out,meta,files)
    return {**meta,"root":str(version)}


def main():
    parser = options()
    args = parser.parse_args()
    try:
        print(json.dumps(run(args)))
    except (ValueError, KeyError, TypeError, OSError, OverflowError, csv.Error) as exc:
        parser.error("No snapshot published: "+str(exc))


if __name__=='__main__':
    main()
