import unittest
from market_radar import percentile,score_themes,concept_page,stock_page
from lxml import html
class RadarTests(unittest.TestCase):
    def test_ties(self):
        self.assertEqual(percentile([{'id':'a','x':1},{'id':'b','x':1},{'id':'c','x':2}],'x'),{'a':25,'b':25,'c':100})
    def test_monotonic(self):
        rows=[{'id':str(i),'name':str(i),'n':10,'r1':i/10,'r5':i/5,'r20':i/3,'breadth':i/2,'flow_per_member':i/100,'style':False} for i in range(200)]
        scored=score_themes(rows,{},None)
        self.assertEqual(scored[0]['id'],'199')
        self.assertEqual(scored[0]['score'],100)
        self.assertIsNone(scored[0]['rank_delta'])
        self.assertEqual(scored[-1]['score'],0)
    def test_coverage_fail_closed(self):
        with self.assertRaises(ValueError):
            score_themes([{'n':1}],{},None)
    def test_missing_date(self):
        with self.assertRaises(ValueError):
            concept_page(html.fromstring('<html><table></table></html>'))
    def test_stock_wrong_layout(self):
        with self.assertRaises(ValueError):
            stock_page(html.fromstring('<html><table></table></html>'),'5day')
if __name__=='__main__':unittest.main()
