"""Read pinned public files as data. Never execute remote JavaScript."""
import argparse,csv,json,time,urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

TDX='imfang77/market-review/7e59ae1abe4a2e506a513ba89353b888112f8852/'
SW='zl1990118-design/sw-index-data/c7eb02d6bedbcfd8ee87890816c1d82daf46b07e/'
def get(repo,name):
    for i in range(4):
        try:
            with urllib.request.urlopen('https://raw.githubusercontent.com/'+repo+name,timeout=60) as r:
                s=r.read().decode('utf-8-sig')
            return json.loads(s.partition('=')[2].strip().removesuffix(';') if name.endswith('.js') else s)
        except OSError:
            if i==3: raise
            time.sleep(2**i)

def tdx(root):
    data=get(TDX,'_board_kline.js')
    b=get(TDX,'_board_rps_data.js')
    if b['anchor']!='2026-12-30' or len(data)!=401 or set(data)!=set(b['boards']):raise ValueError('board archive changed')
    with TemporaryDirectory(dir=root) as tmp:
        dest=Path(tmp)/'tdx.csv'
        with dest.open('w',encoding='utf8',newline='') as f:
            w=csv.writer(f)
            w.writerow(['date','code','name','high','low','close'])
            for code,rs in data.items():
                for day,o,h,l,c in rs:w.writerow([day,code,b['boards'][code]['name'],h,l,c])
        dest.replace(root/'tdx.csv')

def sw(root):
    meta=[[x['code'],x['name'],x['level'],x['date']] for x in get(SW,'meta.json')]
    if len(meta)!=417:raise ValueError('metadata')
    if (root/'sw').exists():raise ValueError('select a new output root, sw exists')
    with TemporaryDirectory(dir=root) as tmp:
        base=Path(tmp)/'sw'
        base.mkdir()
        (base/'meta.json').write_text(json.dumps(meta,ensure_ascii=False),encoding='utf8')
        deltas=[get(SW,'delta/2026-%02d.json'%m) for m in range(9,13)]
        def one(row):
            code=row[0]
            if not (len(code)==6 and code.isdigit()):raise ValueError('code')
            data=get(SW,'sw/'+code+'.json')['day']
            for d in deltas:data.extend(d.get(code,[]))
            rows={r[0]:r for r in data if 20211001<=r[0]<=20261230}
            if not rows:raise ValueError(code)
            with (base/(code+'.csv')).open('w',newline='') as f:
                csv.writer(f).writerows(rows[k] for k in sorted(rows))
        with ThreadPoolExecutor(max_workers=4) as pool:list(pool.map(one,meta))
        base.rename(root/'sw')

if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('--out',type=Path,default=Path('private'))
    a.add_argument('source',choices=['tdx','sw','both'],default='both',nargs='?')
    v=a.parse_args()
    v.out.mkdir(exist_ok=True,parents=True)
    if v.source!='sw':tdx(v.out)
    if v.source!='tdx':sw(v.out)
