"""No market data required. The fixtures deliberately include losers and broken clocks."""
import json
import sqlite3
from datetime import date, timedelta
from unittest import TestCase

from radar_lifecycle import Engine, Wave, cutoff
from radar_outcomes import path, score
from radar_replay import evaluate, ingest, report


def frames(count=45, hot=1):
    for i in range(count):
        day=(date(2026,1,1)+timedelta(days=i)).isoformat()
        t=cutoff('CRYPTO',day)
        meta=dict(source_time=t.isoformat(),available_at=(t+timedelta(seconds=10)).isoformat())
        groups=[dict(id=f'g{n}',name=f'Group {n}',aliases=[f'alias{n}'],members=[f's{n*5+j}' for j in range(5)],
                     version='v1',evidence='simulated industry disclosure',**meta) for n in range(hot)]
        p={}
        v={}
        for j in range(hot*15):
            active=j<hot*5 and i>=20
            p[f's{j}']=100+(i-19)*(1+j//5) if active else 100.
            v[f's{j}']=(200-j)*(5 if active and i<28 else 1)
        yield dict(market='CRYPTO',clock='utc-day',session=day,decided_at=(t+timedelta(seconds=20)).isoformat(),
                   pool_size=len(p),data_version='fixture1',prices=p,turnover=v,updates=groups if i==0 else [],**meta)


def simulate(sequence):
    w=Wave()
    output=[]
    for i,s in enumerate(sequence):
        z=dict(r1=0.,x10=3,x5=1,b5=.9,leader5=[1]*3,V=1,x1=1)
        if s=='W':
            z.update(x5=-1,x10=-1,b5=.25)
        if s=='S':
            z.update(r1=-20,b5=.2,leader5=[-1,-1,1])
        if s=='N':
            z['V']=None
        grade='Q' if s=='Q' else 'N' if s=='N' else 'F'
        flags,_,_=w.advance(str(i+1),grade,False,(z,0,False),(set(),[]),8)
        output.append((w.active,w.warning,flags))
    return output


class Lifecycle(TestCase):
    def test_q_missing_restart_and_severe_exit(self):
        self.assertFalse(simulate('QNQ')[-1][0])
        self.assertTrue(simulate('QQNFFF')[-1][0])
        self.assertIn('baseline_exit',simulate('QQNFFF')[-1][2])
        self.assertNotIn('baseline_exit',simulate('QQFFNF')[-1][2])
        self.assertIn('fast_exit',simulate('QQS')[-1][2])
        self.assertNotIn('restart',simulate('QQSQNQ')[-1][2])
        self.assertIn('restart',simulate('QQSQNQQ')[-1][2])
        self.assertTrue(simulate('QQWNW')[-1][0])
        self.assertTrue(simulate('QQWN')[-1][1])
        self.assertIn('normal_exit',simulate('QQWNWW')[-1][2])
        self.assertIn('warning_cleared',simulate('QQWF')[-1][2])

    def test_notice_then_confirm_and_keep_frozen_basket(self):
        source=list(frames())
        a=Engine('CRYPTO','shadow','fixture')
        rows=[a.step(f)['records'][0] for f in source[:22]]
        self.assertIn('early_alert',rows[20]['flags'])
        self.assertFalse(rows[20]['confirmed'])
        self.assertTrue(rows[21]['confirmed'])
        self.assertEqual(rows[21]['features']['leaders'],['s0','s1','s2'])
        source[22]['updates']=[dict(source[0]['updates'][0],members=['s1','s2','s3','s4','s5'],version='v2')]
        x=a.step(source[22])['records'][0]
        self.assertEqual(x['exit_members'],rows[21]['members'])
        self.assertNotEqual(x['members'],x['exit_members'])
        self.assertIsNone(x['features']['x5'])
        self.assertTrue(x['confirmed'])

    def test_displacement_does_not_exit_or_create_alias_seats(self):
        engine=Engine('CRYPTO','replay','fixture')
        # Five winners out of 50 qualify for the upper decile. Keep five independent IDs.
        source=list(frames(25,5))
        for f in source:
            for j in range(75,250):
                f['prices'][f's{j}']=100.
                f['turnover'][f's{j}']=100.
            f['pool_size']=250
        groups=source[0]['updates']
        for j in range(5,50):
            groups.append(dict(groups[0],id=f'g{j}',aliases=[],name=f'Group {j}',
                               members=[f's{5*j+n}' for n in range(5)]))
        d=[engine.step(f) for f in source]
        rows=d[21]['records']
        self.assertEqual(sum(r['confirmed'] for r in rows),5)
        self.assertEqual(sum(bool(r['seat']) for r in rows),3)
        self.assertEqual(sum('E1/3/all' in r['alerts'] for r in d[20]['records']),3)
        self.assertEqual(sum(r['confirmed'] for r in d[22]['records']),5)
        self.assertTrue(all(not r['exit'] for r in rows))
        self.assertEqual(len({r['id'] for r in rows}),50)

    def test_catalyst_only_and_rolling_roster(self):
        engine=Engine('CRYPTO','replay','fixture')
        s=list(frames(4))
        group=s[0]['updates'].pop()
        engine.step(s[0])
        s[1]['updates']=[dict(group,catalyst='support',members=[],source_time=s[1]['source_time'],
                              available_at=s[1]['available_at'])]
        x=engine.step(s[1])['records'][0]
        self.assertEqual(x['flags'],['first_watch'])
        self.assertFalse(x['alerts'])
        s[2]['updates']=[dict(s[1]['updates'][0],id='new',name='new')]
        with self.assertRaisesRegex(ValueError,'alias'):
            engine.step(s[2])
        s[2]['updates']=[]
        self.assertFalse(engine.step(s[2])['records'][0]['confirmed'])

    def test_future_perturbation_and_clock_separation(self):
        s=list(frames(40))
        a=Engine('CRYPTO','shadow','fixture')
        original=[a.step(f) for f in s]
        for day in s[30:]:
            day['prices']['s0']*=3
            day['turnover']['s3']*=200
        b=Engine('CRYPTO','replay','fixture')
        replay=[b.step(f) for f in s]
        self.assertEqual(original[:30],replay[:30])
        self.assertNotEqual(original[-1],replay[-1])
        self.assertTrue(all(v['delivered_at'] is None for v in replay))
        for key,bad in [('clock','rolling'),('market','US'),('delivered_at','2027-01-01T12:00:00Z'),
                        ('available_at','2027-01-01T12:00:00Z')]:
            with self.assertRaises(ValueError):
                Engine('CRYPTO','replay','fixture').step(dict(s[0],**{key:bad}))
        s[0]['updates'][0]['available_at']=s[1]['available_at']
        with self.assertRaisesRegex(ValueError,'future'):
            Engine('CRYPTO','shadow','fixture').step(s[0])

    def test_missing_explicit_and_unavailable_turnover(self):
        s=list(frames(28))
        engine=Engine('CRYPTO','shadow','fixture')
        for f in s[:22]:
            engine.step(f)
        with self.assertRaisesRegex(ValueError,'missing session'):
            engine.step(s[23])
        row=engine.step(dict(s[22],prices={},turnover={},missing='outage'))['records'][0]
        self.assertTrue(row['confirmed'])
        self.assertIsNone(row['exit_votes'])
        self.assertEqual(row['missing'],'outage')
        row=engine.step(s[23])['records'][0]
        self.assertFalse(row['exit'])
        self.assertIsNone(row['features']['x1'])

    def test_immutable_log_cooldown_and_unconfirmed_failure(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        def append(stream):
            return ingest(db,stream,'CRYPTO','shadow','fixture')
        data=list(frames(40))
        for f in data[21:]:
            f['prices']={k:100. for k in f['prices']}
        first=append(data[:21])
        self.assertEqual(first,append(data[:21]))
        later=append(data[21:])
        self.assertEqual(later,append([]))
        original=json.dumps(later,sort_keys=True)
        with self.assertRaisesRegex(ValueError,'revision'):
            append([dict(data[15],data_version='different')])
        self.assertEqual(original,json.dumps(append([]),sort_keys=True))
        a=evaluate(later)
        self.assertEqual((a['alerts'],a['unconfirmed'],a['false']),(1,1,1))
        self.assertEqual(report(later,'shadow')['delivered_at'],None)
        self.assertEqual([i for i,e in enumerate(later) if 'R5/3/all' in e['records'][0]['alerts']],
                         [5,11,17,23,29,35])

    def test_anchor_is_only_scored_later_and_never_twice(self):
        e=Engine('CRYPTO','shadow','test')
        seq=[e.step(f) for f in frames(50)]
        for i,entry in enumerate(seq):
            row=entry['records'][0]
            row['alerts']=['E1/3/all'] if i in (15,19,49) else []
            row['features'].update(x5=10 if 20<=i<=30 else 0,b5=1.)
        result=evaluate(seq)
        self.assertEqual((result['early'],result['anchors'],result['unknown']),(1,1,1))
        self.assertEqual(result['lead_median'],5)
        self.assertFalse(result['missed'])

    def test_same_clock_per_asset_and_complete_benchmark(self):
        s=list(frames(27))
        e=Engine('CRYPTO','replay','test')
        for f in s[:21]:
            e.step(f)
        clocks={k:{t:s[21][t] for t in ('source_time','available_at')} for k in s[21]['prices']}
        clocks['s3']['source_time']=s[21]['available_at']
        with self.assertRaisesRegex(ValueError,'endpoints'):
            e.step(dict(s[21],quote_clocks=clocks))
        with self.assertRaisesRegex(ValueError,'stale decision'):
            e.step(dict(s[21],decided_at=s[22]['decided_at']))
        x=e.step(dict(s[21],pool_size=16))
        self.assertIsNone(x['benchmark']['1'])
        self.assertFalse(x['records'][0]['confirmed'])
        self.assertEqual(x['records'][0]['missing'],'incomplete-pool')
        with self.assertRaisesRegex(ValueError,'mixed report'):
            report([x,dict(x,market='US')],'replay')

    def test_paired_exit_next_close_cost_and_lock(self):
        source=list(frames(60))
        source[22]['blocked']=['s0']
        for f in source[25:]:
            f['prices'].update({f's{j}':70 for j in range(5)})
        source[26]['blocked']=['s0']
        e=Engine('CRYPTO','replay','test')
        seq=[e.step(f) for f in source]
        self.assertTrue(seq[25]['records'][0]['exit'])
        # Isolate baseline execution after the shadow wave has left the current seats.
        for day in seq[25:28]:
            day['records'][0]['gates']['grade']='F'
        rows=score(seq,source)
        r=next(x for x in rows if x['confirmed'])
        self.assertEqual(r['entry'],source[23]['session'])
        self.assertEqual(r['X1']['sold'],source[27]['session'])
        self.assertEqual(r['FFF']['sold'],source[28]['session'])
        self.assertEqual(r['vs_baseline'],-2)
        self.assertTrue(r['X1']['nav20']['0']>r['X1']['nav20']['10']>r['X1']['nav20']['30'])
        self.assertEqual(r['delta20']['10'],0)
        self.assertLess(r['forward']['20']['drawdown'],-20)
        self.assertEqual(r['X1']['after']['20']['upside_missed'],0)
        self.assertIsNone(path([None,2,None,5],0,3))
        self.assertEqual(path([None,10,-20],0,2)['drawdown'],-20.)
        source[-1]['prices']['s0']=9.
        with self.assertRaisesRegex(ValueError,'source mismatch'):
            score(seq,source)

    def test_no_fills_no_fictitious_returns_and_censored_anchors(self):
        s=list(frames(40))
        for f in s[21:]:
            f['blocked']=['s0']
        e=Engine('CRYPTO','replay','test')
        seq=[e.step(f) for f in s]
        for r in score(seq,s):
            self.assertIsNone(r['entry'])
            self.assertIsNone(r['forward']['5'])
            if r['confirmed']:
                self.assertTrue(r['X1']['unfilled'])
                self.assertIsNone(r['delta20']['10'])
        for i,entry in enumerate(seq):
            row=entry['records'][0]
            row['features'].update(x5=10 if i>=36 else 0,b5=1.)
            row['alerts']=['E1/3/all'] if i==34 else []
        result=evaluate(seq)
        self.assertEqual((result['unknown'],result['unknown_anchors'],result['false']),(1,1,0))
        self.assertEqual(result['missed'],[])

    def test_same_count_different_identity(self):
        stream=list(frames(23))
        engine=Engine('CRYPTO','replay','fixture')
        first=engine.step(stream[0])
        for table in ('prices','turnover'):
            stream[1][table]['new_asset']=stream[1][table].pop('s14')
        next_day=engine.step(stream[1])
        self.assertNotEqual(first['pool_version'],next_day['pool_version'])
        self.assertIsNone(next_day['benchmark']['1'])
        self.assertEqual(next_day['benchmark_coverage']['1'],
                         dict(eligible=14,expected=15,status='roster-change'))
        for frame in stream[2:21]:
            d=engine.step(frame)
        self.assertIsNone(d['benchmark']['20'])
        self.assertEqual(d['benchmark_coverage']['20']['eligible'],14)
        self.assertIsNone(d['records'][0]['features']['V'])
        engine.step(stream[21])
        self.assertIsNotNone(engine.step(stream[22])['benchmark']['20'])

    def test_batch_clock_covers_all_evidence(self):
        frame=next(frames())
        later=cutoff('CRYPTO',frame['session'])+timedelta(seconds=15)
        frame['updates'][0]['available_at']=later.isoformat()
        e=Engine('CRYPTO','shadow','fixture')
        with self.assertRaisesRegex(ValueError,'future source'):
            e.step(frame)
        e.step(dict(frame,available_at=later.isoformat()))
