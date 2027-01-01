from copy import deepcopy
from unittest import TestCase

from radar_v1_guard import (SOURCE, FIELDS, inspect, diagnostics, sentinels,
                            interval_count, sessions)


def good(end):
    ds=sessions('CN',end)[-21:]
    clock=end+'T18:00:00+08:00'
    row=dict(id='fixture',r1=1.,r5=5.10100501,r20=22.01900399,flow5=10,breadth=60,n=10,up=6,down=4)
    fields={key:dict(period_start=ds[-n-1],period_end=end,available_at=clock,source_revision='s1',value=row[key])
            for key,n in [('r1',1),('breadth',0),('r5',5),('r20',20),('flow5',4)]}
    fields['flow5'].update(unit='亿元',mode='additive')
    offset=1 if end=='2026-12-31' else 0
    bars=[dict(day=d,close=100*1.01**(i+offset),net=2,available_at=d+'T15:02:00+08:00') for i,d in enumerate(ds)]
    proof=dict(row=row,id=row['id'],source=SOURCE,basis='same-board-close',fields=fields,bars=bars,
               detail_day=end,chart_end=end,up=6,down=4)
    stock={key:{'to':end,'from':start} for key,start in [('day',None),('5day',ds[-6]),('month','2026-11-30')]}
    doc=dict(schema=1,date=end,checked_at=clock,rank_index={'fixture':1},scored_count=1,stock=stock,
             top=[deepcopy(row)],source=SOURCE,leaders=[dict(id='fixture',name='example',stocks=['fixture'],status='ok')])
    return doc,{'fixture':proof}


class V1(TestCase):
    def setUp(self):
        self.old,self.before=good('2026-12-30')
        self.new,self.after=good('2026-12-31')
        self.p=self.after['fixture']
        self.now=self.new['checked_at']

    def run_check(self):
        return inspect(self.old,self.new,self.after,self.now)

    def test_rolling_same_legitimate(self):
        r=self.run_check()
        self.assertEqual(r['status'],'verified-shadow')
        self.assertFalse(r['publish'])
        self.assertEqual(r['audit']['equal_windows'],1)
        self.assertEqual(inspect(self.new,self.new,{},self.now)['status'],'unchanged')

    def test_mixed_day_twins(self):
        for key in FIELDS:
            with self.subTest(key=key):
                valid=self.p['fields'][key]
                self.p['fields'][key]=self.before['fixture']['fields'][key]
                self.assertEqual(self.run_check()['status'],'hold')
                self.p['fields'][key]=valid

    def test_missing_data_lookahead_and_cross_basis(self):
        for key,value in [('basis','other-index'),('detail_day','2026-12-30'),('chart_end','2026-12-30'),
                          ('bars',self.p['bars'][:8]+self.p['bars'][9:])]:
            saved=self.p[key]
            self.p[key]=value
            self.assertEqual(self.run_check()['status'],'hold')
            self.p[key]=saved
        self.p['fields']['r20']['available_at']='2026-12-31T19:00:00+08:00'
        self.assertEqual(self.run_check()['reason'],'r20-clock')

    def test_untrusted_total_and_roundoff(self):
        self.p['fields']['flow5']['value']=10.01
        self.assertEqual(self.run_check()['status'],'verified-shadow')
        self.p['fields']['flow5']['mode']='unknown'
        self.assertEqual(self.run_check()['reason'],'flow-method')

    def test_mixed_day_canary(self):
        # Frozen #2 acceptance pattern. Do not infer a provider cause or publish a partial.
        prev=dict(r1=2.48,up=8,down=11,r5=8.34,r20=14.93,flow5=55.85)
        curr=dict(prev,r1=9.38,up=18,down=1)
        self.assertEqual(diagnostics({'vpn':prev},{'vpn':curr}),
                         {'common':1,'changed_daily':1,'equal_windows':1})
        self.p.update(detail_day='2026-12-30',chart_end='2026-12-30')
        self.p['row'].update(curr)
        self.assertEqual(self.run_check()['reason'],'sentinel-day')

    def test_stratified_before_new_ranks_and_calendar(self):
        old={str(n):n for n in range(1,301)}
        sample=sentinels(old)
        self.assertEqual(sample,sentinels(dict(reversed(list(old.items())))))
        self.assertEqual([sum(a<int(i)<=b for i in sample) for a,b in [(0,100),(100,200),(200,300)]],[2,2,2])
        self.assertEqual(interval_count('2026-12-23','2026-12-30'),5)
        self.assertEqual(interval_count('2026-11-30','2026-12-30'),22)
        self.new['stock']['5day']['from']=self.new['stock']['month']['from']
        self.assertEqual(self.run_check()['reason'],'stock-five')

    def test_detail_mismatch(self):
        self.new['leaders'][0]['status']='unavailable'
        self.assertEqual(self.run_check()['reason'],'leader-detail')

    def test_absent_evidence_does_not_pass_and_does_not_write(self):
        backup=deepcopy(self.old)
        self.after={}
        self.assertEqual(self.run_check()['status'],'hold')
        self.assertEqual(self.old,backup)
