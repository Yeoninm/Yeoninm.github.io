import json
from pathlib import Path
import unittest

from radar_contract import FIELDS, accept, choose, expected, replay, signal_id
from radar_core import PANELS, VERSION


class ContractTests(unittest.TestCase):
    at = '2026-12-30T10:00:00Z'

    def setUp(self):
        self.doc = json.loads(Path(__file__).with_name('radar-example.json').read_text())
        self.scope = {k:self.doc[k] for k in FIELDS}
        self.old = dict(self.doc, session='2026-12-29', available_at='2026-12-29T16:00:00+08:00', signals=[])

    def test_formal_and_revisions(self):
        good, alerts, reason = accept(self.old, self.doc, self.scope, self.at)
        self.assertEqual((len(alerts),reason), (2,'accepted'))
        for rev in (1, 2):
            d = dict(self.doc, source_revision=rev, signals=self.doc['signals'][::-1])
            self.assertEqual(signal_id(d,'A'), alerts[0])
            self.assertEqual(accept(good,d,self.scope,self.at)[:2],(good,()))
        self.assertNotEqual(signal_id(self.old,'A'), alerts[0])

    def test_fail_closed(self):
        for field in self.doc:
            d = self.doc.copy()
            d.pop(field)
            self.assertEqual(accept(self.old,d,self.scope,self.at)[:2],(self.old,()))
        changes = [dict(data_status=v) for v in ['missing','stale','replay','unverified']]
        changes += [dict(available_at=v) for v in ['2026-12-30T17:00:00','2026-12-30T06:59:00Z',
                                                  '2026-12-30T10:00:01Z',None]]
        changes += [dict(signals=self.doc['signals']*2),dict(signals=[{'code':'C','signal_id':'x'}]),
                    dict(observed_count=4),dict(source_revision=True),dict(schema=1),
                    dict(session='2026-12-31'),dict(session='2026-12-29'),dict(session='2027-01-01')]
        changes += [{field:'other'} for field in FIELDS]
        for change in changes:
            with self.subTest(change=change):
                saved, alerts, _ = accept(self.old,dict(self.doc,**change),self.scope,self.at)
                self.assertIs(saved,self.old)
                self.assertFalse(alerts)

    def test_market_clocks(self):
        self.assertEqual(expected('CN','2027-01-03T09:00:00Z'),'2026-12-31')
        self.assertEqual(expected('CN','2027-01-04T07:00:00Z'),'2027-01-04')
        self.assertEqual(expected('US',self.at),'2026-12-29')
        self.assertEqual(expected('US','2026-07-01T20:00:00Z'),'2026-07-01')
        self.assertEqual(expected('CRYPTO','2026-06-20T00:00:00Z'),'2026-06-19')
        with self.assertRaises(ValueError):
            expected('CN','2028-02-01T00:00:00Z')

    def test_private_replay(self):
        rows = [dict(id=v,age=0,signal='2026-12-30') for v in PANELS['CN']]
        source = dict(schema=2, version=VERSION, markets={'CN':dict(date='2026-12-30', rows=rows)})
        doc = replay(source,'CN',self.at,1)
        self.assertEqual(len(doc['signals']),len(rows))
        self.assertEqual(accept(None,doc,{k:doc[k] for k in FIELDS},self.at),(None,(),'replay'))
        rows.pop()
        with self.assertRaises(ValueError):
            replay(source,'CN',self.at,1)

    def test_asof_alias_and_cooldown(self):
        ranked = ['A','A2','B','C','D']
        proof = [dict(code=c, theme=c[0], members_digest='same', available_at=self.at) for c in ranked]
        self.assertEqual(choose(ranked,[],proof,self.at,3),(['A','B','C'],[]))
        self.assertEqual(choose(ranked,['A'],proof,self.at,3),(['B','C','D'],[]))
        proof[1]['available_at'] = '2026-12-31T10:00:00Z'
        self.assertEqual(choose(ranked,[],proof,self.at,3),(['A','A2','B'],['A2']))
        proof[1].update(available_at=self.at,members_digest='different')
        self.assertEqual(choose(ranked,[],proof,self.at,3)[0],['A','A2','B'])
        proof[1]['members_digest'] = None
        self.assertEqual(choose(ranked,[],proof,self.at,3),(['A','A2','B'],['A2']))

    def test_independent_membership_and_observation(self):
        from radar_contract import admit
        manifest = dict(market='CN',universe_id='demo-1',valid_from='2026-12-01',valid_until='2026-12-31',
                        available_at='2026-11-30T10:00:00Z',codes=list('ABCDE'))
        log = dict(**self.scope,received_at=self.doc['available_at'],session=self.doc['session'],
                   source_revision=1,data_status='official',codes=list('ABCDE'),triggered_codes=['A','B'])
        def run(d,m=manifest,o=log):
            return admit(self.old,d,self.scope,self.at,manifest=m,observation=o)
        self.assertEqual(run(self.doc)[2],'accepted')
        other = dict(self.doc,signals=[dict(code='OTHER',signal_id=signal_id(self.doc,'OTHER'))])
        self.assertEqual(run(other)[2],'universe')
        for d,m,o in [(self.doc,manifest,None),(self.doc,None,log),
                      (self.doc,manifest,dict(log,received_at='2026-12-31T10:00:00Z')),
                      (self.doc,manifest,dict(log,codes=list('ABCDD'))),
                      (self.doc,manifest,dict(log,triggered_codes=['C'])),
                      (self.doc,dict(manifest,available_at='2027-01-01T00:00:00Z'),log),
                      (dict(self.doc,expected_count=4,observed_count=4),manifest,log)]:
            self.assertEqual(run(d,m,o)[:2],(self.old,()))
