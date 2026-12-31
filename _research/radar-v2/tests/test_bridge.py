import contextlib
import io
import json
from datetime import date,timedelta
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from engine import bridge, radar


class BridgeTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.out = self.path/'out'
        self.live = self.out/'current'
        self.source = self.path/'old.csv'

    def args(self,*extra,clock='2025-04-01T08:05:00+08:00'):
        return bridge.options().parse_args([str(self.source),'--out',str(self.out),
                                            '--as-of',clock,*extra])

    def bars(self):
        rows=['d,pair,px,usd,closed']
        for i in range(90):
            for s,k in (('btc',1),('ETH',2)):
                rows.append(f'{date(2025,1,1)+timedelta(days=i)},{s},{100+k*i},{1000+k*i},true')
        self.source.write_text('\n'.join(rows))
        return self.args('--date-col','d','--symbol-col','pair','--close-col','px','--volume-col','usd')

    def test_end_to_end(self):
        meta=bridge.run(self.bars())
        self.assertTrue(meta['scoreable'])
        self.assertEqual(meta['return_days'],89)
        r,names,factors=radar.inputs(self.live,'crypto')
        self.assertEqual(r.shape,(89,2))
        self.assertAlmostEqual(r['BTC'].iloc[0],.01)
        self.assertEqual(r.index[-1].date(),date(2025,3,31))
        self.assertTrue(factors['turnover'].iloc[-1].notna().all())
        self.assertEqual(radar.read(self.live/'crypto_volume.csv')['ETH'].iloc[0],1002)
        with contextlib.redirect_stdout(io.StringIO()):
            radar.run(Path(meta['root']),self.path/'reports','crypto')
        self.assertTrue((self.path/'reports'/'crypto_scores.csv').is_file())

    def test_rank_disjoint(self):
        first=bridge.run(self.bars())
        self.source=self.path/'old.json'
        self.source.write_text(json.dumps(dict(date='2025-03-31',payload=dict(leaders=[
            dict(symbol='eth',strength=3),dict(symbol='BTC',strength=7)]))))
        meta=bridge.run(self.args('--rows-key','payload.leaders','--score-col','strength'))
        self.assertFalse(meta['scoreable'])
        self.assertFalse((self.live/'crypto.csv').exists())
        self.assertTrue((Path(first['root'])/'crypto.csv').exists())
        x=json.loads((self.live/'watch.json').read_text())
        self.assertEqual(x['items'][0],{'rank':1,'symbol':'BTC','score':7.0})

    def test_utc_and_dates(self):
        self.source.write_text('date,symbol,rank\n2025-03-31T08:00:00+08:00,btc,1')
        bridge.run(self.args())
        old=self.live.resolve()
        for bad in ['2025-03-30','2025-04-01','2025-03-31T12:00:00Z',
                    '2025-03-31T12:00:00','2025-04-01T08:00:00+08:00']:
            with self.subTest(bad=bad):
                self.source.write_text(f'date,symbol,rank\n{bad},BTC,1')
                with self.assertRaises(ValueError): bridge.run(self.args())
                self.assertEqual(old,self.live.resolve())

    def test_bad_bars_do_not_replace(self):
        args=self.bars()
        bridge.run(args)
        old=self.live.resolve()
        orig=self.source.read_text()
        rows=orig.splitlines()
        for bad in [orig+'\n'+rows[1], '\n'.join(rows[:3]+rows[4:]),
                    '\n'.join(rows[:3]+rows[5:]),orig.replace('true','false',1),
                    orig.replace('1000','-1',1),orig.replace('1000','nan',1),
                    orig.replace('1000','0',1),orig.replace('btc','=cmd',1)]:
            self.source.write_text(bad)
            with self.assertRaises(ValueError): bridge.run(args)
            self.assertEqual(old,self.live.resolve())
        self.source.write_text(orig)
        with patch('engine.bridge.os.replace',side_effect=OSError('interrupted write')):
            with self.assertRaises(OSError): bridge.run(args)
        self.assertEqual(old,self.live.resolve())
        self.assertEqual(len(list((self.out/'versions').iterdir())),1)

    def test_rollback_guard_and_no_implicit_price(self):
        bridge.run(self.bars())
        old=self.live.resolve()
        self.source.write_text('date,symbol,rank\n2025-03-30,BTC,1')
        with self.assertRaises(ValueError):
            bridge.run(self.args(clock='2025-03-31T11:00:00Z'))
        self.source.write_text('date,symbol,rank,close\n2025-03-31,BTC,1,123')
        with self.assertRaises(KeyError): bridge.run(self.args())
        self.assertEqual(old,self.live.resolve())


if __name__=='__main__': unittest.main()
