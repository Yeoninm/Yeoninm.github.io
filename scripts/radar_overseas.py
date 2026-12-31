"""Partial dated observations. No inferred real-time records or estimated end dates."""
import argparse

import json
from pathlib import Path

import numpy as np
import pandas as pd

from radar_core import sessions
from radar_history import bp, inputs
from radar_narratives import fact, wave
from radar_reconcile import private

DESK='https://www.coindesk.com/markets/2026/'
SAMPLES={
    'US':[
        ('原油供应冲击','Oil',[
            fact('2026-03-02','burst','油价跳升，埃克森美孚、雪佛龙等能源股领涨。',
                 'https://sherwood.news/markets/market-wrap-2026-03-02-sp500-qqq/'),
            fact('2026-03-10','pullback','能源板块回调，能源 ETF（XLE）下跌。',
                 'https://finance.yahoo.com/news/sector-energy-stocks-fall-tuesday-200809184.html')])],
    'CRYPTO':[
        ('以太坊与 ETF 资金','ETH',[
            fact('2026-03-16','burst','现货 ETF 需求升温，ETH 涨势超过 BTC。',
                 DESK+'03/16/ether-surges-10-leading-crypto-rebound-as-etf-demand-bitmine-buying-pick-up'),
            fact('2026-03-19','pullback','以太坊 ETF 净流入中断，ETH 随市场回落。',
                 'https://www.theblock.co/news/markets/2026-03-19-bitcoin-ether-etfs-snap-week-long-inflow-streaks-with-219-million-usd-outflow-394323')]),
        ('XRP 与 ETF 交易升温','XRP',[
            fact('2026-01-05','burst','XRP 放量突破，领涨主流币。',
                 DESK+'01/05/xrp-s-9-surge-leads-crypto-as-bitcoin-climbs-to-6-week-high-near-usd95-000'),
            fact('2026-01-06','rise','XRP 相关 ETF 交易活跃，币价盘中冲高。',
                 DESK+'01/06/xrp-rockets-11-to-nearly-usd2-40-as-ripple-linked-etfs-see-highest-trading-volumes'),
            fact('2026-01-08','pullback','XRP 回落，跌幅大于多数主流币。',
                 DESK+'01/08/bitcoin-ether-ease-after-early-january-pop-as-markets-price-fed-cuts')])]
}


def memory(folder):
    # Four names from contemporaneous coverage, not a historical investable portfolio.
    facts=[fact('2026-01-06','burst','存储需求预期升温，闪迪、美光、西部数据、希捷集体大涨。',
                'https://www.nasdaq.com/articles/stock-market-today-jan-6-micron-technology-surges-ai-memory-demand',
                'https://virginiabusiness.com/chip-stocks-jump-on-ai-optimism-dow-ends-at-record-high/'),
           fact('2026-01-08','pullback','希捷、西部数据和闪迪从高位回落。',
                'https://au.investing.com/news/stock-market-news/wall-st-futures-dip-defense-firms-climb-as-trump-calls-for-higher-budget-4197185')]
    days=tuple(d for d in sessions('US','2026-01-16') if d>='2025-12-24')
    close=[]
    for symbol in ('SNDK','MU','WDC','STX','SPY'):
        raw=(folder/('jan-'+symbol+'.json')).read_bytes()
        quote='us'+symbol+('.AM' if symbol=='SPY' else '.OQ')
        payload=json.loads(raw)
        if payload['code']!=0 or list(payload['data'])!=[quote]:
            raise ValueError('unexpected symbol')
        bars=payload['data'][quote]['day']
        if tuple(r[0] for r in bars)!=days:
            raise ValueError('US sessions')
        for row in bars:
            op,cl,hi,lo,vol=map(float,row[1:6])
            if not (0<lo<=min(op,cl)<=max(op,cl)<=hi and vol>0 and np.isfinite([hi,vol]).all()):
                raise ValueError('bad quote')
        close.append([float(r[2]) for r in bars])
    values=np.array(close).T
    daily=(values[1:,:-1]/values[:-1,:-1]).mean(axis=1)
    level=np.r_[1,np.cumprod(daily)]
    panel=pd.DataFrame({'memory':level},index=pd.to_datetime(days))
    w=wave(panel,'memory',facts,calendar=days)
    anchor=days.index(w['dates'][0])
    start,end=days.index(w['start']),days.index(w['last'])
    def relative(i,j):
        return bp(level[j]/level[i]-values[j,-1]/values[i,-1])
    w['rel']=[relative(anchor,days.index(d)) for d in w['dates']]
    w['sinceBurst']['excess']=relative(start,end)
    return dict(name='AI 存储需求',code='SNDK / MU / WDC / STX',proxy='四股每日等权',benchmark='SPY',waves=[w])


def build(folder,market,quotes):
    prices,_,names,_,_=inputs(folder,market)
    calendar=prices.index.strftime('%Y-%m-%d').tolist()
    stories=[]
    for name,code,facts in SAMPLES[market]:
        w=wave(prices,code,facts,calendar=calendar)
        stories.append(dict(name=name,code=code,proxy=names[code],waves=[w]))
    if market=='US':
        stories.append(memory(quotes))
    return dict(schema='observations/1',market=market,year=2026,through=calendar[-1],stories=stories)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--inputs',required=True,type=Path)
    parser.add_argument('--quotes',required=True,type=Path)
    parser.add_argument('--output',required=True,type=Path)
    opts=parser.parse_args()
    dest=private(opts.output)
    dest.mkdir(parents=True,exist_ok=False)
    for market in SAMPLES:
        data=build(private(opts.inputs),market,private(opts.quotes))
        with (dest/('radar-narratives-'+market.lower()+'.json')).open('x',encoding='utf-8') as file:
            json.dump(data,file,ensure_ascii=False,allow_nan=False,indent=2)
            file.write('\n')
