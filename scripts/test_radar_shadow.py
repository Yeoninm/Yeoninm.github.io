import unittest
from radar_shadow import render, selected


class Shadow(unittest.TestCase):
    def setUp(self):
        self.doc = dict(schema=1,date='2026-12-30',checked_at='2026-12-30T17:00:00+08:00',
                        history=[{}],scored_count=9,emerging=[],rank_1=[],rank_5=[],rank_20=[],
                        top=[dict(id=str(i),name='<X>',rank=i,style=False,rank_delta=None) for i in (1,2)],
                        leaders=[dict(id=str(i),name='alias',status='ok',
                                      stocks=[dict(code='X',name='One')]) for i in (1,2)])
        self.fact = dict(session=self.doc['date'],stage='高位延续',name='demo',full_market=True,
                         identity_checked=True,available_at='2026-12-30T16:00:00+08:00',strength='a',
                         breadth='b',catalyst='c',invalid_if='d',rule_version='test',
                         market='CN',rule_approved=True,role='core',id='T1',evidence_groups=['a'])

    def test_insufficient(self):
        page = render(self.doc)
        self.assertEqual(page.count('<h1>'),3)
        self.assertEqual(page.count('aria-pressed="true"'),1)
        self.assertIn('暂无明确叙事',page)
        self.assertIn('同一只股票',page)
        self.assertIn('12-30 17:00',page)
        self.assertNotIn('<X>',page)
        self.assertIn('2 个非风格板块',page)

    def test_one_visible_or_abstain(self):
        page = render(self.doc,reviewed={'CN':(self.doc,[self.fact])})
        self.assertIn('高位延续',page)
        self.assertIn('失效条件',page)
        for change in [dict(available_at='2026-12-31T11:00:00Z'),dict(identity_checked=False),
                       dict(catalyst=''),dict(role='secondary'),dict(rule_approved=False),dict(market='US')]:
            self.assertEqual(selected('CN',self.doc,[dict(self.fact,**change)]),[])

    def test_cap_and_overlap(self):
        def second(i,group):
            return dict(self.fact,role='secondary',id=str(i),name='ex'+str(i),evidence_groups=[group])
        items = [self.fact,second(2,'a'),second(3,'b'),second(4,'c'),second(5,'d')]
        self.assertEqual([x['id'] for x in selected('CN',self.doc,items)],['T1','3','4'])
        self.assertEqual(len(selected('CN',self.doc,[self.fact,self.fact])),1)
        self.assertFalse(selected('CN',self.doc,items[1:]))
        self.assertFalse(selected('CRYPTO',self.doc,[dict(self.fact,market='CRYPTO')]))

    def test_proxy_date_does_not_create_narrative(self):
        study = dict(markets={'US':dict(date='2026-12-29',rows=[{}]*11)},
                     crypto=dict(market=dict(date='2026-12-30 14:20')))
        page = render(self.doc,study)
        self.assertIn('纽约时间 2026-12-29',page)
        self.assertIn('2026-12-30 14:20 UTC',page)
        self.assertEqual(page.count('暂无明确叙事'),3)
        self.assertNotIn('data-story=',page)
