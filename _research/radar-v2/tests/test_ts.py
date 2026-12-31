"""Offline fixtures, no network, no tokens. Run python -m unittest test_ts."""
import csv, datetime as dt, hashlib, json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import fetch_ts as ts

DAY1, DAY2 = '20250328', '20250331'
F, L = ts.FIRST, dt.date(2025,3,31)
A, B = '800001.TS','800002.TS'
X,Y,Z = '600001.SH','000001.SZ','920001.BJ'


def source(api, p, fields):
    d = p.get('trade_date')
    second = d == DAY2
    rows = {
        'trade_cal': [[DAY1,1],['20250329',0],['20250330',0],[DAY2,1]],
        'ts_index': [[d,A,'current name',2]] + ([[d,B,'new',1]] if second else []),
        'ts_daily': [[d,A,1010,1000,99]] + ([[d,B,1100,1000,200]] if second else []),
        'ts_member': [[d,A,X if not second else Y],[d,A,Z]] + ([[d,B,X]] if second else []),
        'daily': [[d,X,2],[d,Y,-2],[d,Z,0],[d,'900001.SH',10]],
    }[api]
    if api == 'trade_cal':
        rows = [r for r in rows if p['start_date'] <= r[0] <= p['end_date']]
    left, right = p['offset'], p['offset']+p['limit']
    return dict(code=0, data=dict(fields=fields.split(','),items=rows[left:right],
                                  has_more=right<len(rows)))


def mutate(api, func):
    def send(name,p,f):
        result = source(name,p,f)
        if api == name:
            func(result['data'])
        return result
    return send


class TestTS(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name)/'ts'

    def run_it(self, send=source, end=L, refresh=False):
        return ts.run(self.out,F,end,send,refresh,(3,1))

    def test_pit_and_no_fill(self):
        with patch.dict(ts.SCHEMA, ts_member=(2, ts.SCHEMA['ts_member'][1])):
            self.run_it()
        def read(file):
            return list(csv.reader((self.out/file).read_text().splitlines()))
        rows = read('ts.csv')
        self.assertEqual(rows[0],['date',A,B])
        self.assertEqual(rows[1][2],'')
        self.assertAlmostEqual(float(rows[2][2]),.1)
        self.assertEqual(read('ts_amount.csv')[2],['2025-03-31','99.0','200.0'])
        self.assertEqual(read('ts_breadth.csv')[1:], [['2025-03-28','0.5',''],['2025-03-31','0.0','1.0']])
        self.assertEqual(json.loads((self.out/'ts_names.json').read_text())[B],'new')
        manifest = json.loads((self.out/'ts_manifest.json').read_text())
        for path, sha in manifest['sha256'].items():
            self.assertEqual(hashlib.sha256((self.out/path).read_bytes()).hexdigest(),sha)

    def test_data_failures_preserve_pointer(self):
        before = self.run_it()
        for api,fn in [('daily', lambda x:x['items'].pop(0)),
                       ('ts_daily', lambda x:x['items'].pop()),
                       ('ts_member', lambda x:x['items'].pop()),
                       ('ts_index', lambda x:x['items'][0].__setitem__(0,'20250101')),
                       ('trade_cal', lambda x:x['items'].pop()),
                       ('ts_daily', lambda x:x['items'][0].__setitem__(2,float('nan'))),
                       ('ts_member', lambda x:x['fields'].__setitem__(0,'wrong'))]:
            with self.subTest(api=api),self.assertRaises(ValueError):
                self.run_it(mutate(api,fn),refresh=True)
            self.assertEqual(before, self.out.resolve())

    def test_ignored_offset(self):
        def broken(api,p,f):
            return source(api,dict(p,offset=0),f)
        with patch.dict(ts.SCHEMA, ts_member=(1,ts.SCHEMA['ts_member'][1])):
            with self.assertRaisesRegex(ValueError,'repeated'):
                self.run_it(broken)

    def test_cache_extension_and_corruption(self):
        old = self.run_it(end=F)
        def send(api,p,f):
            self.assertNotEqual(p.get('trade_date'),DAY1)
            return source(api,p,f)
        new = self.run_it(send)
        self.assertNotEqual(old,new)
        self.assertTrue((old/'ts.csv').exists())
        with self.assertRaisesRegex(ValueError,'rollback'):
            self.run_it(end=F)
        next(new.parent.glob(DAY1+'-*.json.gz')).write_bytes(b'bad')
        with self.assertRaisesRegex(ValueError,'checksum'):
            self.run_it()
        self.assertEqual(new, self.out.resolve())

    def test_partial_coverage_blank(self):
        def partial(api,p,f):
            data = source(api,p,f)
            more = [f'600{i:03d}.SH' for i in range(10,30)]
            if api == 'ts_index':
                data['data']['items'].append([DAY1,B,'extra',len(more)])
            if api == 'ts_daily':
                data['data']['items'].append([DAY1,B,1000,1000,45])
            if api == 'ts_member':
                data['data']['items'].extend([DAY1,B,s] for s in more)
            if api == 'daily':
                data['data']['items'] = [[DAY1,s,1] for s in [X,Y]+more]
            return data
        values = ts.build(DAY1,partial,(3,1))['values']
        self.assertEqual(values[A][2:], [None,.5])


if __name__ == '__main__':
    unittest.main()
