"""P1 anchor, calendar and evidence checks. Uses public normalized data and synthetic prices."""
from datetime import date,timedelta
import json
from pathlib import Path
import unittest
import numpy as np

from radar_basket import interval, summarize
from radar_core import sessions

DATA=Path(__file__).resolve().parents[1]/'assets'/'data'


def read(name):
    return json.loads((DATA/name).read_text(encoding='utf-8'))


class PriceTests(unittest.TestCase):
    def test_daily_calendars_and_anchors(self):
        seen=0
        for key,count in [('cn',29),('us',2),('crypto',2)]:
            d=read('radar-narratives-'+key+'.json')
            self.assertEqual(d['market'],key.upper())
            calendar=sessions(key.upper(),d['through']) if key!='crypto' else None
            waves=[w for s in d['stories'] for w in s['waves']]
            self.assertEqual(len(waves),count)
            for w in waves:
                dates=w['dates']
                if calendar:
                    self.assertEqual(dates,[x for x in calendar if dates[0]<=x<=dates[-1]])
                else:
                    self.assertEqual(dates,[(date.fromisoformat(dates[0])+timedelta(days=i)).isoformat()
                                            for i in range(len(dates))])
                self.assertEqual(len(dates),len(w['move']))
                self.assertEqual(len(dates),len(w['rel']))
                self.assertTrue(all(x['links'] and all(y.startswith('https://') for y in x['links'])
                                    for x in w['facts']))
                self.assertEqual(dates[5],w['facts'][0]['day'])
                stat=w['result'] if w.get('basis') else w['sinceBurst']
                self.assertEqual(stat['until'],min(w['last'],d['through']))
                path=[v+10000 for v in w['move'][dates.index(w['start']):dates.index(stat['until'])+1]]
                self.assertGreaterEqual(len(path),2)
                self.assertAlmostEqual(stat['change'],10000*(path[-1]/path[0]-1),delta=2)
                dd=min(v/max(path[:i+1])-1 for i,v in enumerate(path))
                self.assertAlmostEqual(stat['dd'],10000*dd,delta=2)
                if key!='cn':
                    self.assertEqual((w['first'],w['lag'],w['state']),(None,None,'unknown'))
                seen+=1
        self.assertEqual(seen,33)

    def test_published_basket_alignment(self):
        b=read('radar-basket-cn.json')
        r=read('radar-current-cn.json')['records'][-1]
        core=r['core'][0]
        self.assertEqual([v['name'] for v in core['representatives']],b['members'])
        self.assertEqual((b['id'],b['record'],b['burst']),(core['id'],core['first'],core['burst']))
        self.assertEqual(b['dates'][-1],r['asOf'][:10])
        self.assertEqual(b['base'],b['dates'][-1])
        self.assertIsNone(b['sinceRecord'])
        self.assertEqual(b['sinceBurst'],dict(change=4850,dd=-716,benchmark=-17,excess=4867))

    def test_drawdown_resets_and_first_close_is_not_performance(self):
        dates=['2026-12-28','2026-12-29','2026-12-30','2026-12-31']
        levels=np.array([500.,100.,90.,120.])
        benchmark=np.array([200.,100.,100.,102.])
        result=summarize(levels,benchmark,dates,dates[1],'2026-12-29T15:01:00+08:00')
        self.assertEqual(result['base'],'2026-12-30')
        self.assertEqual(result['sinceBurst'],dict(change=2000,benchmark=200,excess=1800,dd=-1000))
        self.assertEqual(result['sinceRecord']['dd'],0)
        self.assertEqual(result['sinceRecord']['change'],3333)
        self.assertIsNone(interval(levels,benchmark,3,3))
        self.assertIsNone(summarize(levels,benchmark,dates,dates[1],'2026-12-31T15:01:00+08:00')['base'])

    def test_bad_prices_fail(self):
        for x in (0,float('nan'),-1,float('inf')):
            with self.assertRaises(ValueError):
                summarize(np.array([1.,x]),np.array([1.,1.]),['2026-12-30','2026-12-31'],
                          '2026-12-30','2026-12-31T09:30:00+08:00')


if __name__=='__main__':
    unittest.main()
