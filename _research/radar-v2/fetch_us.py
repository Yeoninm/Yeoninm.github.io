#!/usr/bin/env python3
"""Rebuild the fixed Ken French US 49-industry daily return panels (study use).

Usage: python fetch_us.py [--input /path/to/original.csv] [--out data]
The upstream dataset is copyright Eugene F. Fama and Kenneth R. French.
Method: https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/Data_Library/det_49_ind_port.html
"""
import argparse
import csv
import datetime as dt
import hashlib
import io
import urllib.request
from decimal import Decimal
from pathlib import Path

COMMIT = '973fa98ea7cf2446ffdb20d0ae13d946db53809d'
URL = f'https://raw.githubusercontent.com/HowardLiYH/RISP/{COMMIT}/data/french/49_Industry_Portfolios_Daily.csv'
EXPECTED = {
    'us.csv': 'e1b1db25732872ba1443950517e2aadef11a1306a5a358026264b94c85575fd6',
    'us_equal.csv': '84ba715f6d29b7475a91e5b75b3ade1c365071dc3d94c09980a2d0725b7bbb11',
}


def fmt(value):
    x = Decimal(value)
    if not x.is_finite() or x <= -90 or x >= 100:
        raise ValueError(f'Missing or out-of-range return: {value!r}')
    return format(x / 100, 'f').rstrip('0').rstrip('.') if x else '0'


def parse(raw):
    lines = raw.decode('latin-1').splitlines()
    if not lines or '202605' not in lines[0]:
        raise ValueError('Unexpected data vintage. Require 202605 CRSP.')
    outputs = {}
    for weight, filename in [('Value','us.csv'),('Equal','us_equal.csv')]:
        start = next(i for i, line in enumerate(lines)
                     if line.strip() == f'Average {weight} Weighted Returns -- Daily')
        reader = csv.reader(lines[start+1:])
        cols = ['date'] + [x.strip() for x in next(reader)[1:]]
        if len(cols) != 50 or len(set(cols)) != 50:
            raise ValueError('Unexpected number of industry columns')
        out = io.StringIO()
        writer = csv.writer(out, lineterminator='\n')
        writer.writerow(cols)
        last = ''
        for row in reader:
            if not row:
                break
            day = row[0].strip()
            if not '19900102' <= day <= '20260529':
                continue
            if day <= last or len(row) != len(cols):
                raise ValueError('Duplicate, unordered, or incomplete US row')
            last = day
            iso = dt.datetime.strptime(day,'%Y%m%d').date().isoformat()
            writer.writerow([iso] + [fmt(v) for v in row[1:]])
        data = out.getvalue().encode()
        if hashlib.sha256(data).hexdigest() != EXPECTED[filename]:
            raise ValueError(f'{filename} normalization mismatch. No outputs written.')
        outputs[filename] = data
    return outputs


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--input', type=Path, help='Original CSV, before any cleaning')
    ap.add_argument('--out', type=Path, default=Path('.'))
    args = ap.parse_args()
    if args.input:
        raw = args.input.read_bytes()
    else:
        with urllib.request.urlopen(URL,timeout=90) as src:
            raw = src.read(32*1024*1024)
    outputs = parse(raw)
    args.out.mkdir(parents=True, exist_ok=True)
    for name, data in outputs.items():
        path = args.out / name
        path.write_bytes(data)
        print(path, EXPECTED[name])


if __name__ == '__main__':
    main()
