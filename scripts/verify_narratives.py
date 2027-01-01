"""Check the L6-R2 public presentation using public summaries and synthetic prices."""
import json
from pathlib import Path
import unittest

import pandas as pd

from radar_core import sessions
from radar_coverage import MISSING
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
        self.assertEqual((len(stories),len(ALL)),(16,29))
        self.assertEqual(len({s['name'] for s in stories}),len(stories))
        dates = [s['waves'][0]['last'] for s in stories]
        self.assertEqual(dates,sorted(dates,reverse=True))
        self.assertEqual(DATA['schema'],'observations/2')
        for s in stories:
            self.assertEqual(s['waves'],sorted(s['waves'],key=lambda x:x['last'],reverse=True))
            for w in s['waves']:
                self.assertEqual(w['days'],sum(w['start']<=d<=w['last'] for d in DAYS))
                self.assertEqual(w['state']=='ended',w['facts'][-1]['kind']=='end')
                for f in w['facts']:
                    self.assertIn(f['day'],DAYS)
                    self.assertTrue(f['links'] and all(x.startswith('https://') for x in f['links']))
        for _,_,groups in OBSERVATIONS:
            for group in groups:
                self.assertTrue(any(all(f in w['facts'] for f in group) for w in ALL))

    def test_replay_windows_are_identical(self):
        a=json.loads((ROOT/'assets/data/radar-history-cn.json').read_bytes())
        starts=[a['dates'][e['at']][5:7] for e in a['events']]
        self.assertEqual(DATA['coverage']['monthly'],[starts.count(f'{m:02}') for m in range(1,13)])
        self.assertEqual(sum(DATA['coverage']['monthly']),635)
        self.assertEqual(DATA['coverage']['pool'],401)
        seen=set()
        for w in ALL:
            if w.get('basis')!='r5':
                continue
            self.assertNotIn('sinceBurst',w)
            e,=[e for e in a['events'] if e['code']==w['code'] and a['dates'][e['at']]==w['start']]
            self.assertEqual(w['result'],dict(change=e['move'][-1],dd=e['dd'],excess=e['rel'][-1],
                                              until=a['dates'][e['at']+len(e['move'])-1]))
            self.assertEqual((w['facts'][0]['kind'],w['facts'][-1]['kind']),('selected','exit'))
            self.assertEqual(w['days'],len(e['move']))
            seen.add((w['code'],w['start'][5:],w['days'],w['result']['change']))
        required={('880550','04-13',55,4154),('880646','04-15',54,4223),('880635','04-08',37,3223),
                  ('880656','04-08',17,1472),('880656','05-11',24,198),('880656','08-06',14,450),
                  ('880672','04-13',34,2717),('880311','07-08',19,1759),('880311','09-28',25,1075),
                  ('880471','07-10',17,857),('880652','07-16',5,-767)}
        self.assertTrue(required<=seen)

    def test_proxies_and_gaps(self):
        by_code={s['code']:s for s in DATA['stories']}
        self.assertEqual({w['code'] for w in by_code['880550']['waves']},{'880550','880646'})
        self.assertNotIn('880646',by_code)
        self.assertEqual(DATA['coverage']['missingSW'],MISSING)
        eq=by_code['850818']['waves'][0]
        self.assertFalse(set(eq['dates'])&set(MISSING))
        self.assertEqual(eq['dates'][eq['move'].index(max(eq['move']))],'2026-07-09')
        self.assertEqual((eq['basis'],eq['result']['excess'],eq['result']['dd']),('evidence',2892,-3485))
        self.assertEqual(DATA['coverage']['firstMLCC'],'2026-06-05')
        self.assertEqual(by_code['000636']['benchmark'],'沪深 300')
        self.assertTrue(all(w['basis']=='evidence' for w in by_code['000636']['waves']))
        self.assertTrue(all(w.get('code',s['code'])!='880345' for s in DATA['stories'] for w in s['waves']))
        self.assertEqual([w['basis'] for w in by_code['880652']['waves']],['evidence','r5'])

    def test_window_requires_complete_dates_and_benchmark(self):
        days=DAYS[-20:-1]
        frame=pd.DataFrame({'p':range(101,120),'q':range(150,169)},index=pd.to_datetime(days))
        facts=[fact(days[5],'sample','a','123'),fact(days[-6],'rise','b','234')]
        def calc(p):
            return wave(p,'p',facts,basis='evidence',benchmark='q')
        self.assertIsNone(calc(frame)['first'])
        with self.assertRaises(ValueError):
            calc(frame.drop(frame.index[6]))
        frame.iloc[6,1]=float('nan')
        with self.assertRaises(ValueError):
            calc(frame)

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
