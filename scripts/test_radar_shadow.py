import unittest
from radar_shadow import render


class Shadow(unittest.TestCase):
    def setUp(self):
        self.doc = dict(schema=1,date='2026-12-30',checked_at='2026-12-30T17:00:00+08:00',
                        history=[{}],scored_count=9,emerging=[],rank_1=[],rank_5=[],rank_20=[],
                        top=[dict(id=str(i),name='<X>',rank=i,style=False,rank_delta=None) for i in (1,2)],
                        leaders=[dict(id=str(i),name='alias',status='ok',
                                      stocks=[dict(code='X',name='One')]) for i in (1,2)])
        self.fact = dict(session=self.doc['date'],stage='高位延续',name='demo',full_market=True,
                         identity_checked=True,available_at='2026-12-30T16:00:00+08:00',strength='a',
                         breadth='b',catalyst='c',invalid_if='d',rule_version='test')

    def test_insufficient(self):
        page = render(self.doc)
        self.assertEqual(page.count('<h1>'),1)
        self.assertIn('暂不判定',page)
        self.assertIn('同一只股票',page)
        self.assertNotIn('<X>',page)
        self.assertIn('2 个非风格板块',page)

    def test_one_visible_or_abstain(self):
        page = render(self.doc,[self.fact])
        self.assertIn('高位延续',page)
        self.assertIn('失效条件',page)
        for clues in [[self.fact,self.fact],[dict(self.fact,available_at='2026-12-31T11:00:00Z')],
                      [dict(self.fact,identity_checked=False)],[dict(self.fact,catalyst='')]]:
            self.assertIn('暂不判定',render(self.doc,clues))
