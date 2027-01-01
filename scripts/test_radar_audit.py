"""Independent expected endpoints from #5 A1. No local raw data needed."""
from unittest import TestCase
from radar_audit import check_archive, comparison, rule_windows
from radar_wafer import ID, DIRECT, candidate
from radar_lifecycle import Engine, cutoff


class Boundaries(TestCase):
    def test_full_diagnostic(self):
        history,items=check_archive()
        self.assertEqual(len(items),12)
        expected={'880311':('09-28','11-06',25),'880734':('06-04','07-07',23),
                  '880351':('05-25','07-02',28),'880345':('05-12','07-03',38),
                  '880646':('04-15','07-03',54),'880550':('04-13','07-02',55),
                  '880672':('04-13','06-02',34),'880491':('04-10','06-02',35),
                  '880635':('04-08','06-02',37),'880327':('03-27','05-14',31),
                  '880347':('01-22','03-04',24),'880684':('01-16','02-24',22)}
        self.assertEqual({k:(s[5:],t[5:],n) for k,s,t,n,_ in items},expected)
        self.assertEqual({k for k,*_,ok in items if not ok},
                         {'880734','880345','880351','880327','880347','880684'})
        self.assertFalse(any(e['code']=='880548' for e in history['events']))

    def test_same_dates_without_r5_do_not_match(self):
        key=('880734','2026-06-04','2026-07-07')
        w=dict(code=key[0],start=key[1],last=key[2])
        stories=[dict(code=key[0],waves=[w,dict(w,basis='evidence'),dict(w,basis='r5',code='other')])]
        self.assertNotIn(key,rule_windows(stories))
        stories[0]['waves'].append(dict(w,basis='r5'))
        self.assertIn(key,rule_windows(stories))

    def test_other_paths(self):
        h,_=check_archive()
        self.assertEqual([(h['dates'][r['at']][5:],h['dates'][r['at']+len(r['move'])-1][5:])
                          for r in h['events'] if r['code'] in ('880734','880626')],
                         [('08-18','09-15'),('06-04','07-07'),('05-15','05-22'),('04-22','05-07'),('01-22','01-30')])
        base={'20260622':20,'20260623':20}
        with self.assertRaises(ValueError):
            comparison('halt',['2026-06-22','2026-06-23'],[base,{'20260622':10}],base)


class Wafer(TestCase):
    clock='2027-01-01T22:57:00+08:00'

    def point(self):
        return dict(issuer='688783',metric='quarterly_adjusted_parent_profit_cny',value=-10,
                    unit='CNY',status='reported',basis='synthetic',revision='v1',
                    period_start='2026-07-01',period_end='2026-09-30',source_kind='exchange',
                    url='https://www.sse.com.cn/example',event_at='2026-09-30T15:00:00+08:00',
                    disclosed_at='2026-10-30T18:00:00+08:00',available_at=self.clock)

    def test_candidate_no_quote_or_implied_report(self):
        group=candidate(self.clock)
        date='2027-01-04'
        end=cutoff('CN',date).isoformat()
        frame=dict(market='CN',clock='close',session=date,source_time=end,available_at=end,decided_at=end,
                   data_version='synthetic',pool_size=3,prices={k:1 for k in DIRECT},
                   turnover={},updates=[group])
        engine=Engine('CN','shadow','synthetic')
        x=engine.step(frame)['records'][0]
        self.assertEqual(x['id'],ID)
        self.assertTrue(x['watch_only'])
        self.assertEqual(x['flags'],['first_watch'])
        self.assertFalse(x['alerts'])
        self.assertIsNone(x['seat'])
        self.assertEqual(x['fundamentals'],dict(contracts=[],operations=[],earnings=[]))
        for key,bad in [('members',list(DIRECT)+['002129','000001']),('name','光伏硅片'),('watch_only',False)]:
            with self.assertRaises(ValueError):
                Engine('CN','shadow','synthetic').step(dict(frame,updates=[dict(group,**{key:bad})]))

    def test_disclosures_and_basis(self):
        entry=self.point()
        records=dict(contracts=[],operations=[],earnings=[entry])
        self.assertEqual(candidate(self.clock,records)['fundamentals'],records)
        for key,bad in [('status','planned'),('period_start','2026-01-01'),('issuer','002129'),
                        ('available_at','2027-01-02T09:00:00Z'),('url','https://sse.com.cn.invalid/a')]:
            with self.assertRaises(ValueError):
                candidate(self.clock,dict(records,earnings=[dict(entry,**{key:bad})]))
        product=dict(entry,product='polished',diameter_in=12,doping='light',unit='%',value=25)
        valid=dict(records,contracts=[dict(product,status='negotiating',metric='contract_change_pct')],
                   operations=[dict(product,metric='utilization_pct')])
        self.assertEqual(candidate(self.clock,valid)['fundamentals'],valid)
        for key,bad in [('diameter_in',6),('product','solar'),('value',101)]:
            with self.assertRaises(ValueError):
                candidate(self.clock,dict(valid,operations=[dict(valid['operations'][0],**{key:bad})]))

    def test_date_only_filing_is_not_known_during_that_session(self):
        row=self.point()
        del row['event_at'],row['disclosed_at']
        row.update(event_on='2026-09-30',disclosed_on='2026-10-30',available_at='2026-10-30T15:01:00+08:00')
        records=dict(contracts=[],operations=[],earnings=[row])
        with self.assertRaises(ValueError):
            candidate(self.clock,records)
        row['available_at']='2026-10-31T09:00:00+08:00'
        self.assertEqual(candidate(self.clock,records)['fundamentals'],records)
