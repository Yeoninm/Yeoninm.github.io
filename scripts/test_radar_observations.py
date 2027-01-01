import json
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch

import radar_observations as r


def record(kind,start,end,at):
    return dict(kind=kind,market='US' if kind=='us-close' else 'CRYPTO',
                period_start=start,period_end=end,available_at=at,review_only=True,
                source_revision='fixture',core=[],candidates=[])


DAY=record('crypto-day','2026-12-30T00:00:00Z','2026-12-31T00:00:00Z','2026-12-31T13:00:00Z')
ROLL=record('crypto-rolling','2026-12-30T07:23:00Z','2026-12-31T07:23:00Z','2026-12-31T07:24:00Z')
US=record('us-close','2026-12-30T16:00:00-05:00','2026-12-31T16:00:00-05:00','2027-01-01T03:00:00Z')


class Observations(TestCase):
    def test_calendar_early_closes_and_holiday(self):
        for at,ds in [('2026-12-31T21:00:00+08:00','2026-12-30'),
                      ('2027-01-02T08:00:00+08:00','2026-12-31'),
                      ('2026-11-27T12:59:59-05:00','2026-11-25'),
                      ('2026-11-27T13:00:00-05:00','2026-11-27'),
                      ('2026-12-24T13:00:00-05:00','2026-12-24')]:
            self.assertEqual(r.last_us(r.stamp(at)),ds)
        with self.assertRaises(ValueError):
            r.us_close('2027-01-01')

    def test_end_time_order_independent_of_other_clock(self):
        for a,b in ((DAY,ROLL),(ROLL,DAY)):
            with tempfile.TemporaryDirectory() as tmp:
                self.assertEqual(r.save(Path(tmp),a),'first')
                self.assertEqual(r.save(Path(tmp),b),'first')
                self.assertEqual(len(list(Path(tmp).glob('*/*.json'))),2)
            with self.assertRaises(ValueError):
                r.decision(a,b)

    def test_overlap_not_a_second_confirmation(self):
        later=dict(ROLL,period_start='2026-12-30T19:23:00Z',period_end='2026-12-31T19:23:00Z',
                   available_at='2026-12-31T19:24:00Z')
        self.assertEqual(r.decision(ROLL,later),'overlap')
        self.assertEqual(r.decision(DAY,dict(DAY,period_start=DAY['period_end'],period_end='2027-01-01T00:00:00Z',
                                              available_at='2027-01-01T00:10:00Z')),'adjacent')
        with self.assertRaises(ValueError):
            r.decision(later,ROLL)
        with self.assertRaises(ValueError):
            r.decision(None,dict(ROLL,available_at='2026-12-31T07:22:59Z'))

    def test_failed_market_does_not_rewrite_or_block_other(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            r.save(p,US)
            file,=(p/US['kind']).glob('*.json')
            old=file.read_bytes()
            self.assertEqual(r.save(p,dict(US,available_at='2027-01-02T00:00:00Z')),'unchanged')
            self.assertEqual(r.save(p,dict(US,candidates=['x'])),'revision-review')
            with self.assertRaises(ValueError):
                r.save(p,dict(US,core=['not reviewed']))
            self.assertEqual(r.save(p,ROLL),'first')
            self.assertEqual(file.read_bytes(),old)

    def test_coverage_and_breadth(self):
        g={'group':['a','b','c','d','e']}
        self.assertFalse(r.grouped(g,dict(a=11,b=2,c=2),0))
        self.assertFalse(r.grouped(g,dict(a=11,b=0,c=0,d=0,e=0),0))
        self.assertFalse(r.grouped(g,dict(a=-1,b=-1,c=-1,d=-1,e=-1),-5))
        self.assertEqual(r.grouped(g,dict(a=2,b=3,c=4,d=5,e=-1),1)[0]['above'],4)

    def test_independent_price_control(self):
        bars=json.dumps([['100','10','101','110','95','99','10','true']])
        r.confirm(bars,100,101)
        for t,v in ((100,103),(101,101)):
            with self.assertRaises(ValueError):
                r.confirm(bars,t,v)
        with self.assertRaises(ValueError):
            r.confirm(bars.replace('true','false'),100,101)

    def test_stale_rolling_and_unfinished_day(self):
        t=r.stamp('2026-12-31T00:00:00Z')
        cutoff=int(t.timestamp()*1000)
        rolls=[dict(symbol=str(i)+'USDT') for i in range(110)]
        rolls.append(dict(symbol='BTCUSDT',openTime=cutoff-2*r.DAY,closeTime=cutoff-r.DAY))
        with self.assertRaises(ValueError):
            r.crypto('crypto-rolling',t,lambda name:json.dumps(rolls))
        bars=[[cutoff-i*r.DAY] for i in range(6,-1,-1)]
        with self.assertRaises(ValueError):
            r.crypto('crypto-day',t,lambda name:json.dumps(bars))

    def test_us_universe_no_future_constituents(self):
        with patch.object(r,'holdings',return_value=('2027-01-04',['A','B'])):
            with self.assertRaises(ValueError):
                r.us_universe(Path('.'),'2026-12-31')

    def test_coin_after_decision_or_different_endpoint(self):
        btc=dict(openTime=0,closeTime=r.DAY)
        now=r.ms(r.DAY+10000)
        for delta,label in [(30000,'future'),(1000,'mismatch'),(-1,'mismatch'),(0,'aligned')]:
            row=dict(openTime=delta,closeTime=r.DAY+delta)
            self.assertEqual(r.rolling_quality(row,btc,now,now),label)
        self.assertEqual(r.rolling_quality(btc,btc,r.ms(r.DAY-1),now),'future')
        self.assertEqual(r.rolling_quality(btc,btc,r.ms(r.DAY+11000),now),'future')
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(r.save(Path(tmp),dict(ROLL,status='insufficient-alignment')),'hold-alignment')
            self.assertFalse(list(Path(tmp).glob('*')))
