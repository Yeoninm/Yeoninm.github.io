"""V1 source clocks only. Price and publication gates remain independent."""
import json
from unittest import TestCase
from lxml import html
from radar_core import sessions
from radar_source_dates import detail


class Clocks(TestCase):
    day='2026-12-31'

    def sample(self,end=None,visible=None,skip=False):
        axis=list(sessions('CN',self.day)[-22:])
        axis[-1]=end or self.day
        if skip:
            del axis[-7]
        chart=dict.fromkeys(('close','up','down','pct','inflow'),[1]*len(axis))
        chart.update(dates=axis)
        return html.fromstring(f"""
          <html><head><link rel="canonical" href="https://www.tetegu.cn/concept/VPN/"></head>
          <body><p>板块涨跌幅（{visible or self.day}）</p><p>数据区间 2026-01-01 ~ {visible or self.day}</p>
          <script>var S = {json.dumps(chart)}; throw new Error("not data");</script></body></html>""")

    def test_three_clocks_and_intermediate_gap(self):
        self.assertEqual(detail(self.sample(),self.day),('/concept/VPN/',self.day,[]))
        self.assertEqual(detail(self.sample(skip=True),self.day)[2],['window'])
        flags=detail(self.sample('2027-01-01','2027-01-01'),self.day)[2]
        self.assertEqual(set(flags),{'headline','visible_end','series_end','missing_session','window'})
        self.assertIn('series_end',detail(self.sample('2027-01-01'),self.day)[2])

    def test_duplicate_time_series_and_wrong_identity(self):
        d=self.sample()
        s=d.xpath('//script')[0]
        s.text=s.text.replace('{"close"','{"dates": [], "close"')
        with self.assertRaisesRegex(ValueError,'duplicate'):
            detail(d,self.day)
        d=self.sample()
        d.xpath('//link')[0].set('href','https://example.org/concept/VPN/')
        with self.assertRaisesRegex(ValueError,'canonical'):
            detail(d,self.day)
