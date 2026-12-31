"""Check the L6-R2 public presentation using public summaries and synthetic prices."""
import json
from pathlib import Path
import unittest

import pandas as pd

from radar_core import sessions
from radar_narratives import AS_OF, CORE, DAYS, OBSERVATIONS, fact, wave

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT/'assets/data/radar-narratives-cn.json').read_text(encoding='utf-8'))
ALL = [w for s in DATA['stories'] for w in s['waves']]


class Annual(unittest.TestCase):
    def test_cutoffs_and_real_observation(self):
        self.assertEqual(DATA['asOf'],AS_OF)
        self.assertEqual(DATA['through'],'2026-12-30')
        self.assertEqual(DATA['core'],CORE)
        self.assertEqual([w for w in ALL if w['state']=='live'],ALL[:1])
        w = ALL[0]
        self.assertEqual([w[k] for k in ('first','start','last','days','lag')],
                         ['2026-12-31','2026-12-17','2026-12-31',11,10])
        self.assertEqual([(f['day'][5:],f['kind']) for f in w['facts']],
                         [('11-30','early'),('12-17','burst'),('12-21','again'),
                          ('12-29','rise'),('12-30','split'),('12-31','again')])
        self.assertEqual(w['dates'][-1],DATA['through'])
        self.assertTrue(all(w['first'] is None and w['lag'] is None for w in ALL[1:]))
        self.assertEqual(CORE['review']['window'],list(sessions('CN','2027-01-08')[-5:]))
        self.assertIsNone(CORE['review']['result'])
        self.assertLess(AS_OF,CORE['review']['at'])

    def test_annual_order_and_evidence(self):
        stories = DATA['stories']
        self.assertEqual((len(stories),len(ALL)),(8,9))
        self.assertEqual(len({s['name'] for s in stories}),len(stories))
        dates = [s['waves'][0]['last'] for s in stories]
        self.assertEqual(dates,sorted(dates,reverse=True))
        for s,(name,code,groups) in zip(stories,OBSERVATIONS):
            self.assertEqual((s['name'],s['code']),(name,code))
            self.assertEqual(len(s['waves']),len(groups))
            for w,group in zip(s['waves'],groups):
                self.assertEqual(w['facts'],list(group))
                self.assertEqual(w['days'],sum(w['start']<=d<=w['last'] for d in DAYS))
                self.assertEqual(w['state']=='ended',group[-1]['kind']=='end')
                for f in group:
                    self.assertIn(f['day'],DAYS)
                    self.assertTrue(f['links'] and all(x.startswith('https://') for x in f['links']))

    def test_curve_dates_and_units(self):
        for w in ALL:
            lo = DAYS.index(w['facts'][0]['day'])-5
            hi = min(DAYS.index(w['last'])+6,DAYS.index(DATA['through'])+1)
            self.assertEqual(w['dates'],list(DAYS[lo:hi]))
            for key in ['move','rel']:
                self.assertEqual(w[key][0],0)
                self.assertEqual(len(w[key]),hi-lo)
                self.assertTrue(all(isinstance(x,int) for x in w[key]))
                self.assertGreater(len(set(w[key])),1)

    def test_derived_series_and_unknown_end(self):
        dates = pd.to_datetime(DAYS[-12:-1])
        prices = pd.DataFrame({'A':[100]*10+[120], 'B':[100]*10+[110], 'C':[100]*11},index=dates)
        facts = [fact(DAYS[-7],'burst','A','123'),fact(DAYS[-2],'split','B','456')]
        w = wave(prices,'A',facts)
        self.assertEqual((w['move'][-1],w['rel'][-1],w['state']),(2000,1000,'unknown'))
        prices.iloc[5,0] = float('nan')
        with self.assertRaises(ValueError):
            wave(prices,'A',facts)
        with self.assertRaises(ValueError):
            wave(prices,'A',[fact('2026-12-27','burst','C','123')])

    def test_html_separates_current_from_history(self):
        page = (ROOT/'market-radar.html').read_text(encoding='utf-8')
        self.assertNotIn(CORE['name'],page)
        self.assertNotIn(AS_OF,page)
        self.assertIn('radar-current.js',page)
        for key,count in (('cn',635),('us',391),('crypto',253)):
            self.assertIn('data-current="'+key.upper()+'"',page)
            self.assertIn('id="replay-'+key+'"',page)
            self.assertIn(str(count)+' 段',page)
        self.assertNotIn('class="replay" open',page)


if __name__=='__main__':
    unittest.main()
