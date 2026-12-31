"""Retrieve 3 hindsight-identified stocks for separate case studies, never for basket formation.

python fetch_cn_cases.py --out .
"""
import argparse, time, urllib.request
from pathlib import Path

BASE='https://raw.githubusercontent.com/JustinZhou88/ashare-quant/c906b05f7a6588bb72fba9c66af96781c34482d5/data_cache/{}.csv'
CODES=['301666','688146','688432']

def reduce_data(raw):
    lines=raw.splitlines()
    if not lines[0].startswith('date,open,') or 'raw_close' not in lines[0]: raise ValueError('schema change')
    rows=[l for l in lines[1:] if '2025-01-01'<=l[:10]<='2026-08-26' and l.endswith(',False')]
    if not rows or not rows[-1].startswith('2026-08-26,') or len(rows)!=len(set(l[:10] for l in rows)): raise ValueError('bad period')
    return '\n'.join([lines[0]]+rows)+'\n'

def run(out):
    out.mkdir(exist_ok=True,parents=True)
    for code in CODES:
        for attempt in range(4):
            try:
                with urllib.request.urlopen(BASE.format(code),timeout=45) as f:
                    raw=f.read().decode('utf-8-sig')
                break
            except OSError:
                if attempt==3: raise
                time.sleep(2**attempt)
        (out/('cn_'+code+'.csv')).write_text(reduce_data(raw),encoding='utf-8')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',type=Path,default=Path('.'))
    run(parser.parse_args().out)
