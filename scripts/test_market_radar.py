"""Offline tests. All prices here are fixtures, never used in a published snapshot."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from lxml import html

import market_radar as radar
from radar_core import (BENCH, PANELS, VERSION, current, parse_series, sessions, trailing,
                        triggers, us_prices, window_dates)
from radar_crypto import public_scan, public_table, DAY
from radar_study import events, forward, match, summarize

END = '2026-12-30'
NOW = datetime(2026, 12, 30, 17, 0, tzinfo=radar.TZ)


def flat(n):
    return [(100,100)]*n


def panel(market, end):
    days = sessions(market, end)
    return days, {key:{'name':key, 'bars':flat(len(days))} for key in [*PANELS[market],BENCH[market]]}


class CalendarTests(unittest.TestCase):
    def test_holidays_and_unknown_year(self):
        self.assertNotIn('2026-02-16', sessions('CN',END))
        self.assertNotIn('2026-02-28', sessions('CN',END))
        self.assertNotIn('2025-01-09', sessions('US',END))
        self.assertNotIn('2027-02-12', sessions('CN','2027-02-15'))
        self.assertEqual(sessions('CN','2027-01-03')[-1], '2026-12-31')
        with self.assertRaises(ValueError):
            sessions('US','2028-01-01')

    def test_windows_by_exchange(self):
        self.assertEqual(window_dates(sessions('CN',END)), {
            '1':'2026-12-29','5':'2026-12-23','20':'2026-12-02','60':'2026-09-30','120':'2026-07-07'})
        self.assertEqual(window_dates(sessions('US',END))['5'],'2026-12-22')

    def test_asynchronous_closes(self):
        self.assertEqual(radar.closed_day('CN', NOW), END)
        self.assertEqual(radar.closed_day('US', NOW), '2026-12-29')
        self.assertEqual(radar.closed_day('CN',NOW.replace(hour=14)), '2026-12-29')
        with self.assertRaisesRegex(ValueError,'not the most recent'):
            radar.refresh({}, END, NOW.replace(hour=13))

    def test_exact_intervals_no_fill(self):
        bars=[(v,v) for v in range(100,221)]
        for n in [1,5,20,60,120]:
            self.assertAlmostEqual(trailing(bars,120,n),(220/(220-n)-1)*100)
        bars[-3]=None
        self.assertIsNone(trailing(bars,120,5))
        self.assertIsNone(trailing(bars,119,120))
        self.assertIsNotNone(trailing(bars,120,1))


class SourceTests(unittest.TestCase):
    def test_missing_date_and_layout(self):
        empty=html.fromstring('<html><table></table></html>')
        with self.assertRaises(ValueError):
            radar.concept_page(empty)
        with self.assertRaises(ValueError):
            radar.stock_page(empty,'5day')

    def test_daily_never_accepts_intraday(self):
        doc=html.fromstring('<div>日涨跌榜 - 复权计算(2026年12月30日 14:59)<table id="tabData"></table></div>')
        with self.assertRaisesRegex(ValueError,'closing'):
            radar.stock_page(doc,'day')

    def test_stock_date_from_provider(self):
        with patch.object(radar,'fetch',return_value=None), patch.object(radar,'stock_page',
                side_effect=[([END],[]),(['2026-12-15',END],[])]):
            with self.assertRaisesRegex(ValueError,'wrong stock dates'):
                radar.stock_ranks(END,{'5':'2026-12-23'})

    def test_bad_bars_fail_closed(self):
        days=sessions('CN',END)[-6:]
        bars=[d+',100,100,101,99,1000,100,0,0,0,0' for d in days]
        def parse(rows):
            return parse_series(json.dumps({'rc':0,'data':{'market':90,'code':'BK0655','name':'test',
                                                            'klines':rows}}),'90.BK0655',days)
        self.assertEqual(parse(bars)['bars'],flat(6))
        for bad in [bars[1:], bars[:2]+bars[3:], bars+bars[-1:], bars[::-1],
                    bars+[bars[0].replace(days[0],'2026-12-31')],
                    [bars[0].replace('100','NaN',1)]+bars[1:],
                    bars[:5]+[bars[-1].replace('100,101','101,101')]]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                parse(bad)

    def test_us_ticker_or_split(self):
        days=sessions('US', END)[-2:]
        raw=json.dumps({'code':0,'data':{'usXLB.AM':{'day':[
            [days[0],100,100,100,100,1],[days[1],50,50,50,50,1]]}}})
        with self.assertRaisesRegex(ValueError,'split'):
            us_prices(raw,'XLB',days)
        with self.assertRaisesRegex(ValueError,'missing'):
            us_prices(raw,'XLK',days)

    def test_member_id_and_intersection(self):
        doc=html.fromstring('<div><div class="badge">概念 ｜ BK0655</div>板块涨跌幅（'+END+'）'
            '<div>板块涨跌幅（'+END+'）</div><table><tr><th>股票</th><th>涨跌幅</th></tr>'+
            ''.join(f'<tr><td>1</td><td>X 00000{i}</td><td>x</td><td>1</td><td>10</td>'
                    '<td>0</td><td>0</td><td>0</td></tr>' for i in range(5))+'</table></div>')
        members={'data':{'diff':[{'f12':'00000'+str(i)} for i in range(1,5)]}}
        stocks=[{'code':'000000','end':10},{'code':'000001','end':10},{'code':'000002','end':20}]
        out=radar.constituents(doc,END,'90.BK0655',members,stocks)
        self.assertEqual(out['stocks'],stocks[1:2])
        with self.assertRaises(ValueError):
            radar.constituents(doc,END,'90.BK0656',members,stocks)


class ReplayTests(unittest.TestCase):
    def test_signal_prefix_and_cooldown(self):
        bars=[(100+i,100+i) for i in range(100)]
        sig=triggers(bars,flat(len(bars)))
        self.assertEqual(sig[:3],[5,16,27])
        for stop in range(1,100):
            self.assertEqual(triggers(bars[:stop],flat(stop)),[i for i in sig if i<stop])

    def test_same_day_or_stale_does_not_count(self):
        self.assertIsNone(match([9,20,21],20))
        self.assertEqual(match([10,20],20),10)

    def test_next_open_with_drawdown(self):
        bars=[(5,10),(20,25),(25,20)]
        gain,dd=forward(bars,0,2)
        self.assertAlmostEqual(gain,-.2)
        self.assertAlmostEqual(dd,-20)
        self.assertIsNone(forward(bars,1,2))
        self.assertIsNone(forward([bars[0],None,bars[2]],0,2))

    def test_event_cooldown_and_unfinished(self):
        bars=flat(25)+[(100,110)]*2+flat(8)+[(100,112)]*5+flat(11)+[(100,115)]*10
        self.assertEqual(events(bars,flat(len(bars))), [25,51])
        days=sessions('CN',END)[-len(bars):]
        pool={BENCH['CN']:{'bars':flat(len(bars))},'x':{'name':'x','bars':bars}}
        with patch('radar_study.triggers',return_value=[15,51]):
            result=summarize(days,pool,'CN',['x'])
        self.assertEqual((result['hits'],result['earlyHits'],result['pending']), (1,1,1))
        self.assertEqual(result['forward']['10']['count'],1)

    def test_report_reconciles(self):
        # Use a complete artificial panel so tests never depend on a private report.
        for m in PANELS:
            days=sessions(m,END)[-160:]
            panel={k:{'name':k, 'bars':flat(130)+[(109,109)]*30} for k in PANELS[m]}
            panel[BENCH[m]]={'name':'benchmark','bars':flat(160)}
            rows=current(m,days,panel)['rows']
            self.assertEqual(set(PANELS[m]),{r['id'] for r in rows})
            for r in rows:
                self.assertEqual(r['trace'][-1],r['r20'])
            s=summarize(days,panel,m,PANELS[m])
            self.assertGreater(s['events'],0)
            self.assertEqual(len(s['episodes']),s['events'])
            self.assertEqual(sum(bool(x['signal']) for x in s['episodes']),s['hits'])
            self.assertEqual(sum(bool(x['early']) for x in s['episodes']),s['earlyHits'])
            self.assertTrue(all(x['early']<=x['base'] for x in s['episodes'] if x['early']))
            self.assertTrue(all(x['signal']<x['date'] for x in s['episodes'] if x['signal']))


class PublishTests(unittest.TestCase):
    def test_crypto_public_only(self):
        t=1798654200000
        obj={'version':4,'window':{'start':t-DAY,'end':t,'lastTime':t,'startPrice':100,
                                  'lastPrice':100,'drop':0}, 'cutoff':'2026-12-30T18:15:00.000Z',
             'marketSymbols':[f'M{i}USDT' for i in range(20)], 'watchlist':['PRIVATE']}
        obj['rows']=[{'symbol':s,'lastPrice':1,'change':5,'excess':5,'maxDrawdown':-1}
                     for s in obj['marketSymbols']+['PRIVATE']]
        table=public_table(public_scan(obj))
        self.assertNotIn('PRIVATE',json.dumps(table))
        self.assertEqual(table['count'],20)
        obj['rows']=obj['rows'][1:]
        self.assertIsNone(public_scan(obj))

    def test_idempotent(self):
        with patch.object(radar,'load_panel') as network:
            self.assertIsNone(radar.refresh({'schema':1,'date':END},END,NOW))
            network.assert_not_called()

    def test_failure_preserves_bytes(self):
        with tempfile.TemporaryDirectory() as folder:
            out=Path(folder)/'snapshot.json'
            before=b'{"schema":1,"date":"2026-12-29"}'
            out.write_bytes(before)
            args=argparse.Namespace(output=out,expected_date=END,crypto_scan=None)
            with patch.object(radar,'closed_day',return_value=END), patch.object(radar,'load_panel',side_effect=OSError):
                with self.assertRaises(OSError):
                    radar.main(args)
            self.assertEqual(out.read_bytes(),before)

    def test_migration_and_history(self):
        old={'schema':1,'date':'2026-12-29','history':[{'date':'2026-12-29'}]}
        with patch.object(radar,'load_panel',side_effect=panel), patch.object(radar,'broad_market',return_value={}), \
             patch.object(radar,'stock_ranks',return_value={'5day':{'rows':[]}}), \
             patch.object(radar,'verify_candidates',return_value=[]):
            result=radar.refresh(old,END,NOW)
        self.assertEqual(result['schema'],2)
        self.assertEqual(len(result['history']),2)
        self.assertEqual(result['markets']['US']['date'],'2026-12-29')
        self.assertNotIn('delta',result['markets']['CN']['rows'][0])
        self.assertEqual(len(old['history']),1)


if __name__ == '__main__':
    unittest.main()
