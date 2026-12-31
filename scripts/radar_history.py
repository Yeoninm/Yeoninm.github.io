"""Build only the public, normalized L6 timeline. Never read account data or send alerts."""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from radar_core import sessions
from radar_forward import matrix, POOLS
from radar_reconcile import percentile, pick, private, tdx

# Frozen before replay in #2 comment 8243412852. Coefficients here only describe stages.
VERSION = 'r5-raw/life-1'
MARKETS = {'CN':('tdx','2026-01-05'), 'US':('us','2025-05-30'),
           'CRYPTO':('crypto','2025-05-24')}
US_NAMES = dict(zip(
    'Agric Food Soda Beer Smoke Toys Fun Books Hshld Clths Hlth MedEq Drugs Chems Rubbr Txtls BldMt Cnstr Steel FabPr Mach ElcEq Autos Aero Ships Guns Gold Mines Coal Oil Util Telcm PerSv BusSv Hardw Softw Chips LabEq Paper Boxes Trans Whlsl Rtail Meals Banks Insur RlEst Fin Other'.split(),
    '农业 食品 饮料 酒类 烟草 玩具 娱乐 出版 家居 服装 医疗服务 医疗设备 制药 化工 橡胶塑料 纺织 建材 建筑 钢铁 金属制品 机械 电气设备 汽车 航空 船舶 国防 黄金 矿业 煤炭 石油 公用事业 通信 个人服务 商业服务 计算机硬件 软件 电子元件 实验设备 纸品 包装 运输 批发 零售 餐旅 银行 保险 房地产 金融 其他'.split()))


def inputs(folder, market):
    key, first = MARKETS[market]
    if market=='CN':
        frames,names = tdx(folder/'tdx.csv')
        prices = frames['close']
        daily = prices.pct_change(fill_method=None)
    else:
        # Work from a checked daily panel, not from a downloaded or current watchlist.
        prices = matrix(folder,key)
        daily = pd.read_csv(folder/(key+'.csv'),index_col=0,parse_dates=True).loc[prices.index,prices.columns]
        names = US_NAMES if market=='US' else {symbol:symbol for symbol in daily.columns}
        if market=='US':
            dates = daily.loc['2025-01-01':].index.strftime('%Y-%m-%d').tolist()
            if dates!=list(sessions('US',dates[-1])):
                raise ValueError('US session mismatch')
        if set(prices.columns) != set(names):
            raise ValueError('unexpected universe')
    # Use exactly the reference engine's working dates. Cooldown starts before the display window.
    daily = daily.loc['2023-10-01':]
    return prices.loc[daily.index],daily,names,daily.index.get_loc(pd.Timestamp(first)),POOLS[key][1]


def signals(daily,k):
    if (daily<=-1).any().any() or np.isinf(daily.values).any():
        raise ValueError('invalid return')
    log = np.log1p(daily)
    valid = log.rolling(20).count().eq(20)
    r5 = np.expm1(log.rolling(5).sum()).where(valid)
    r3 = np.expm1(log.rolling(3).sum())
    return pick(r5,valid,k),percentile(r5).values,r3.values


def tracks(selected,rank,r3):
    """Causal state transitions. 'end' is known at the second weak close only."""
    active = {}
    episodes = []
    for t in range(len(rank)):
        for j,event in list(active.items()):
            level = rank[t,j]
            if not np.isfinite(level):
                event['reason'] = 'gap'
                del active[j]
                continue
            event['last'] = t
            if level<.60 and rank[t-1,j]<.60:
                event['changes'].append((t,'end'))
                event['reason'] = 'ended'
                del active[j]
            elif r3[t,j]<0 or level<.80:
                if event['changes'][-1][1]!='split':
                    event['changes'].append((t,'split'))
            elif t>=5 and level>=.90 and rank[t-5,j]>=.80 and r3[t,j]>=0:
                if event['changes'][-1][1]!='rise':
                    event['changes'].append((t,'rise'))
        for j in np.flatnonzero(selected[t]):
            if j in active or not np.isfinite(rank[t,j]):
                continue
            event = dict(col=int(j),first=t,last=t,changes=[(t,'start')],reason='open')
            active[j] = event
            episodes.append(event)
    return episodes


def bp(x):
    return int(round(10000*float(x)))


def drawdown(x):
    return bp((x/np.maximum.accumulate(x)-1).min())


def measure(values,j,start,end):
    # At each horizon use the same-start complete cross section. No forward-filled rows.
    path = values[start:end+1,:]
    valid = np.logical_and.accumulate(np.isfinite(path),axis=0)
    if not valid[-1,j]:
        raise ValueError('incomplete episode')
    returns = np.where(valid,path/path[0]-1,np.nan)
    relative = returns[:,j]-np.nanmedian(returns,axis=1)
    return returns[:,j],relative,drawdown(path[:,j])


def after(values,j,t,horizon):
    if t+horizon>=len(values):
        return None
    if not np.isfinite(values[t:t+horizon+1,j]).all():
        return 'gap'
    move,rel,dd = measure(values,j,t,t+horizon)
    return [bp(move[-1]),bp(rel[-1]),dd]


def summarize(values,event,lo,codes):
    j = event['col']
    first,last = max(lo,event['first']),event['last']
    changes = [(t-first,stage) for t,stage in event['changes'] if t>=first]
    if event['first']<lo:
        changes.insert(0,(0,'carry'))
    steps = []
    for index,(i,stage) in enumerate(changes):
        stop = changes[index+1][0] if index+1<len(changes) else last-first
        if stop>i:
            part = values[first+i:first+stop+1,j]
            steps.append([i,stage,bp(part[-1]/part[0]-1),drawdown(part)])
        else:
            steps.append([i,stage,None,None])
    move,relative,dd = measure(values,j,first,last)
    ended = event['reason']=='ended'
    # The high is computed only after the lifecycle is fixed, and only on the shown part.
    return dict(code=codes[j],at=first-lo,reason=event['reason'],steps=steps,
                rel=[bp(x) for x in relative],move=[bp(x) for x in move],dd=dd,
                high=int(move.argmax()) if ended else None,
                post=[after(values,j,last,n) for n in (5,10,20)] if ended else [])


def build(market,price,daily,names,lo,k):
    if (not price.index.is_monotonic_increasing or not price.index.is_unique or
            not price.columns.is_unique or not price.columns.is_monotonic_increasing or
            not price.index.equals(daily.index) or not price.columns.equals(daily.columns) or
            (price<=0).any().any() or np.isinf(price.values).any() or not 0<=lo<len(price)):
        raise ValueError('bad panel')
    selected,rank,r3 = signals(daily,k)
    events = []
    for e in tracks(selected,rank,r3):
        if e['last']>=lo:
            events.append(summarize(price.values,e,lo,price.columns))
    events.sort(key=lambda e:(-e['at'],e['code']))
    labels = {e['code']:names[e['code']] for e in events}
    return dict(schema=VERSION,market=market,k=k,size=price.shape[1],
                dates=price.index[lo:].strftime('%Y-%m-%d').tolist(),
                names=labels,events=events)


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--inputs',required=True,type=Path)
    parser.add_argument('--output',required=True,type=Path)
    opts = parser.parse_args()
    folder = private(opts.inputs)
    dest = private(opts.output)
    dest.mkdir(parents=True,exist_ok=False)
    for market in MARKETS:
        summary = build(market,*inputs(folder,market))
        file = dest/('radar-history-'+market.lower()+'.json')
        file.write_text(json.dumps(summary,ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n',
                        encoding='utf-8')
        print(market,summary['dates'][0],summary['dates'][-1],len(summary['dates']),file.stat().st_size)
