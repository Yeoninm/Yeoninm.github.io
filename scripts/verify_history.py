"""L6 display invariants. No network calls or private inputs required."""
import json
from pathlib import Path
import unittest

import numpy as np
import pandas as pd

from radar_history import (MARKETS, VERSION, after, build, measure, signals,
                           summarize, tracks)


class Timeline(unittest.TestCase):
    def test_weak_close_needs_confirmation(self):
        rank = np.array([.92,.91,.82,.85,.91,.97,.84,.59,.63,.58,.57])[:,None]
        r3 = np.ones_like(rank)
        selected = np.zeros_like(rank,dtype=bool)
        selected[[0,6]] = True
        events = tracks(selected,rank,r3)
        self.assertEqual(len(events),1)
        self.assertEqual(events[0]['changes'],[(0,'start'),(5,'rise'),(7,'split'),(10,'end')])
        self.assertEqual(tracks(selected[:-1],rank[:-1],r3[:-1])[0]['reason'],'open')
        rank[-1,0] = .6
        self.assertEqual(tracks(selected,rank,r3)[0]['reason'],'open')

    def test_gap_and_prior_entry(self):
        rank = np.array([.94,.88,.8,np.nan,.95])[:,None]
        selected = np.array([True,False,False,False,True])[:,None]
        records = tracks(selected,rank,np.ones_like(rank))
        self.assertEqual([r['reason'] for r in records],['gap','open'])
        self.assertEqual(records[0]['last'],2)
        vals = np.array([[111],[100],[110],[np.nan],[105]])
        item = summarize(vals,records[0],1,['A'])
        self.assertEqual(item['steps'],[[0,'carry',1000,0]])
        self.assertIsNone(item['high'])
        self.assertEqual(item['post'],[])
        self.assertEqual(after(vals,0,1,2),'gap')
        self.assertIsNone(after(vals,0,4,1))

    def test_end_does_not_use_peak(self):
        x = np.array([[100,100,100],[125,105,101],[90,104,109],[100,103,109],[130,120,140]],float)
        e = dict(first=0,last=3,col=0,reason='ended',changes=[(0,'start'),(2,'split'),(3,'end')])
        item = summarize(x,e,0,['A','B','C'])
        self.assertEqual(item['dd'],-2800)
        self.assertEqual(item['rel'][-1],-300)
        self.assertEqual(item['high'],1)
        self.assertEqual(item['steps'][0], [0,'start',-1000,-2800])
        self.assertEqual(item['steps'][-1], [3,'end',None,None])
        self.assertEqual(item['post'],[None]*3)
        # The median is the third column's 109 -> 140, not the best-performing series.
        expected = round((1.30 - 140/109)*10000)
        self.assertEqual(after(x,0,3,1), [3000,expected,0])

    def test_unknown_future_cannot_change_an_entry(self):
        dates=pd.bdate_range('2025-01-01',periods=120)
        r=pd.DataFrame(np.random.default_rng(6).normal(0,.02,(120,25)),index=dates)
        mutated=r.copy()
        mutated.iloc[80:,:]=-.50
        a,b=tracks(*signals(r,3)),tracks(*signals(mutated,3))
        def before(events):
            return [(v['col'],v['first'],[(t,k) for t,k in v['changes'] if t<80])
                    for v in events if v['first']<80]
        self.assertEqual(before(a),before(b))
        self.assertTrue(any(v['first']>=20 for v in a))
        self.assertTrue(all(v['first']>=19 for v in a))

    def test_missing_cross_section_and_unordered(self):
        data=np.array([[100.,100.,100.],[110,np.nan,112],[120,200,130]])
        _,rel,_=measure(data,0,0,2)
        self.assertAlmostEqual(rel[-1],-.05)
        with self.assertRaises(ValueError):
            measure(data,1,0,2)
        p=pd.DataFrame(data,index=[1,0,2])
        with self.assertRaises(ValueError):
            build('CN',p,p,{},0,3)

    def test_published_aggregates_only(self):
        for key in MARKETS:
            path = Path(__file__).resolve().parents[1]/'assets/data'/('radar-history-'+key.lower()+'.json')
            doc=json.loads(path.read_text(encoding='utf8'))
            self.assertEqual(doc['schema'],VERSION)
            self.assertEqual(set(doc),{'schema','market','k','size','dates','names','events'})
            self.assertEqual(doc['market'],key)
            self.assertEqual(doc['dates'],sorted(set(doc['dates'])))
            self.assertTrue(doc['events'])
            for event in doc['events']:
                self.assertEqual(set(event),{'code','at','reason','steps','rel','move','dd','high','post'})
                self.assertIn(event['code'],doc['names'])
                self.assertEqual(event['steps'][0][0],0)
                self.assertEqual([event['move'][0],event['rel'][0]],[0,0])
                n=len(event['move'])
                self.assertEqual(n,len(event['rel']))
                self.assertLessEqual(event['at']+n,len(doc['dates']))
                self.assertLessEqual(event['dd'],0)
                self.assertTrue(all(0<=s[0]<n for s in event['steps']))
                if event['reason']=='ended':
                    self.assertEqual(event['steps'][-1][:2],[n-1,'end'])
                    self.assertEqual(len(event['post']),3)
                    self.assertLess(event['high'],n)
                    for h,value in zip((5,10,20),event['post']):
                        self.assertEqual(value is None,event['at']+n+h>len(doc['dates']))
                else:
                    self.assertIsNone(event['high'])
                    self.assertFalse(event['post'])


if __name__=='__main__':
    unittest.main()
