"""L6-R2. Date-stamped public observations, independent of the R5 selection and V1."""
import argparse
import json
from pathlib import Path

from radar_core import sessions
from radar_coverage import extend, scan
from radar_history import bp, measure
from radar_reconcile import private

YEAR = 2026
AS_OF = '2026-12-31T11:30:00+08:00'  # end of the morning session, not report publication
DAYS = sessions('CN', AS_OF[:10])
FIRST = '2026-12-31'
ARCHIVE = 'https://github.com/Yeoninm/Yeoninm.github.io/'
CORE = {
    'name': '网络安全 / AI 安全',
    'stage': '高位延续 · 再次扩散',
    'first': FIRST,
    'record': ARCHIVE+'commit/c3dcc980c2009fd851076ed220e715c43f793c18',
    'review': {
        'at': '2026-12-31T14:03:21+08:00',
        'method': '人工研判 v1',
        'outlook': '节后首周有望接力',
        'window': list(s for s in sessions('CN','2027-01-08') if s > AS_OF[:10]),
        'source': ARCHIVE+'issues/2#issuecomment-8245947078',
        'result': None,
    },
}


def fact(date, kind, detail, source, other=None):
    def link(s):
        return 'https://finance.eastmoney.com/a/'+s+'.html' if s.isdigit() else s
    return dict(day=date, kind=kind, detail=detail, links=[link(source)]+([link(other)] if other else []))


# Each group is one narrative, each tuple one independent observation window.
# Only broad retreat described at the time marks the end of that particular wave.
# A final split or rise is NOT a confirmed end, nor evidence of ongoing strength.
OBSERVATIONS = [
    (CORE['name'], '880901', [
        (fact('2026-11-30','early','早盘三未信安、格尔软件涨停。','202611303942635726'),
         fact('2026-12-17','burst','午间 AI 安全领涨，收盘有 10 只网络安全相关个股涨停。','202612173957819763',
              'https://finance.sina.com.cn/stock/s/2026-12-17/doc-inkemyvf1508532.shtml'),
         fact('2026-12-21','again','午间十余股涨停，海能达、太极股份双双 3 连板。','202612213960116077'),
         fact('2026-12-29','rise','多股涨停，天融信 10 天 6 板。','202612303967267439'),
         fact('2026-12-30','split','中新赛克、吉大正元双双 2 连板，部分个股开板。','https://m.jrj.com.cn/madapter/stock/2026/12/30120159710181.shtml'),
         fact('2026-12-31','again','午间十余股涨停，中新赛克、吉大正元 3 连板，天融信 12 天 7 板。',
              'https://www.cls.cn/detail/2578201','https://api3.cls.cn/share/article/2578016?app=&os=CailianpressWeb&sv=827'))]),
    ('国产算力 · 华为链', '880689', [
        (fact('2026-11-27','burst','华为产业链多股涨停，润和软件、拓维信息在列。','202611273941563948'),
         fact('2026-11-30','rise','常山北明、拓维信息双双 3 连板，见次日早评。','202612013943843455'),
         fact('2026-12-02','rise','两股均延续到 5 连板，见次日市场回顾。','202612033945820467'),
         fact('2026-12-11','end','华为链集中退潮，拓维信息跌停，常山北明走低。','202612113953511449'))]),
    ('粮食与种业', '880626', [
        (fact('2026-09-01','burst','神农种业、隆平高科、敦煌种业等多股涨停。','202609013861308614'),
         fact('2026-09-07','rise','亚盛集团 3 连板，敦煌种业 7 天 4 板。','202609073866509720'),
         fact('2026-09-10','end','粮食股大面积退潮，本轮集中上涨告一段落。','202609103870638654'))]),
    ('存储芯片与企业级 SSD', '880672', [
        (fact('2026-08-27','burst','大普微披露企业级 SSD 订单，和联瑞新材双双涨停。','202608273856293954','202608273856325192'),
         fact('2026-09-04','split','存储板块回落，仍有少数个股上涨。','202609043865457549')),
        (fact('2026-05-06','burst','大普微、江波龙、朗科科技均涨停。','https://finance.sina.com.cn/wm/2026-05-06/doc-inhwxtam3393926.shtml'),
         fact('2026-05-21','notice','大普微宣布次日复牌，提示交易过热风险。','https://finance.sina.com.cn/roll/2026-05-21/doc-inhysnxi8102555.shtml'),
         fact('2026-05-26','split','大普微、朗科科技跌逾一成，见次日市场回顾。','202605273750083562'))]),
    ('半导体硅片', '880491', [
        (fact('2026-06-09','burst','沪硅产业、有研硅、立昂微等集体走高。','202606093764894463'),
         fact('2026-06-15','rise','有研硅盘中领涨半导体材料。','202606153771482358'),
         fact('2026-06-26','again','有研硅盘中触及涨停，立昂微、沪硅产业跟涨。','202606263784584579'))]),
    ('电子特气与六氟化钨', '880734', [
        (fact('2026-06-04','burst','六氟化钨相关个股领涨，中船特气、和远气体涨停。','202606043760508993'),
         fact('2026-06-10','rise','中船特气盘中涨逾一成，和远气体涨停。','https://m.thepaper.cn/newsDetail_forward_33349030'),
         fact('2026-06-12','pullback','中船特气、华特气体、金宏气体等集体回落。','https://www.stcn.com/article/detail/3958548.html'))]),
    ('电力与算电协同', '880305', [
        (fact('2026-03-10','early','绿发电力、华电能源等涨停。','202603103667505089'),
         fact('2026-03-12','burst','算电协同受到关注，多只绿电股涨停。','202603123670272326'),
         fact('2026-03-20','rise','华电辽能 5 连板，韶能股份 3 连板。','202603203678537312'),
         fact('2026-03-24','again','电力股十余只涨停，华电辽能 7 连板。','202603243682598811'),
         fact('2026-03-30','pullback','华电辽能、华电能源、豫能控股集体跌停。','202603303688906257'))]),
    ('商业航天', '880548', [
        (fact('2026-01-08','burst','金风科技、航天电子等二十余股涨停。','https://finance.sina.com.cn/roll/2026-01-08/doc-inhfqtyt1329840.shtml'),
         fact('2026-01-13','end','板块集中退潮，航天电子、北斗星通等跌停。','202601133617363520'))]),
]


def wave(prices, code, facts, first=None,calendar=DAYS,*,basis='burst',benchmark=None):
    dates = [f['day'] for f in facts]
    if (dates != sorted(set(dates)) or any(d not in calendar or int(d[:4]) != YEAR for d in dates)
            or any(not link.startswith('https://') for f in facts for link in f['links'])):
        raise ValueError('bad observation')
    anchor = {'burst':'burst','r5':'selected','evidence':'sample'}[basis]
    start, = (f['day'] for f in facts if f['kind']==anchor)
    if basis!='burst' and (first or start!=dates[0] or (basis=='r5')!=(facts[-1]['kind']=='exit')):
        raise ValueError('bad interval')
    last = dates[-1]
    if any(f['kind']=='end' for f in facts[:-1]) or (first and (first > last or last != AS_OF[:10])):
        raise ValueError('bad boundary')
    state = 'ended' if facts[-1]['kind']=='end' else ('live' if first else 'unknown')
    lag = calendar.index(first)-calendar.index(start) if first else None
    # Include warm-up before the earliest source and follow-up only up to the archive cut.
    lo = max(0, prices.index.searchsorted(dates[0])-5)
    hi = min(len(prices), prices.index.searchsorted(last,side='right')+5)
    chart_dates = prices.index[lo:hi].strftime('%Y-%m-%d').tolist()
    if len(chart_dates)<2 or start not in chart_dates:
        raise ValueError('missing history')
    col=prices.columns.get_loc(code)
    if chart_dates!=[s for s in calendar if chart_dates[0]<=s<=chart_dates[-1]]:
        raise ValueError('missing sessions')
    def path(a,b):
        gain,extra,dd = measure(prices.values,col,a,b)
        if benchmark:
            ref = prices[benchmark].iloc[a:b+1]
            if ref.isna().any() or (ref<=0).any():
                raise ValueError('invalid benchmark')
            extra = gain-(ref.values/ref.iloc[0]-1)
        return gain,extra,dd
    move,rel,_ = path(lo,hi-1)
    # Rebase at the documented anchor and exclude follow-up.
    left=lo+chart_dates.index(start)
    right=min(hi-1,prices.index.searchsorted(last,side='right')-1)
    outcome=None
    if right>left:
        gain,extra,dd=path(left,right)
        outcome=dict(until=chart_dates[right-lo],change=bp(gain[-1]),excess=bp(extra[-1]),dd=dd)
    stats = dict(sinceBurst=outcome) if basis=='burst' else dict(basis=basis,result=outcome)
    return dict(start=start, last=last, days=calendar.index(last)-calendar.index(start)+1,
                state=state, first=first, lag=lag, facts=facts, dates=chart_dates,
                move=[bp(v) for v in move], rel=[bp(v) for v in rel],**stats)


def build(folder):
    prices,names,archive,coverage = scan(folder)
    stories = []
    for name,code,groups in OBSERVATIONS:
        waves = [wave(prices,code,facts,FIRST if name==CORE['name'] and i==0 else None)
                 for i,facts in enumerate(groups)]
        stories.append(dict(name=name, proxy=names[code], code=code, waves=waves))
    extend(folder,stories,fact,wave,prices,names,archive)
    return dict(coverage=coverage,schema='observations/2',market='CN',year=YEAR,asOf=AS_OF,
                through=prices.index[-1].date().isoformat(), core=CORE, stories=stories)


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--inputs',required=True,type=Path)
    parser.add_argument('--output',required=True,type=Path)
    opts = parser.parse_args()
    report = build(private(opts.inputs))
    dest = private(opts.output)
    dest.mkdir(parents=True,exist_ok=False)
    file = dest/'radar-narratives-cn.json'
    file.write_text(json.dumps(report,ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n',
                    encoding='utf-8')
    print(file.name, report['through'],len(report['stories']),file.stat().st_size)
