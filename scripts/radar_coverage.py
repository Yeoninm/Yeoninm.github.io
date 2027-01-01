"""L8. Join dated evidence to archived candidate windows, never to alert delivery."""
from collections import Counter
import hashlib
import json
from pathlib import Path

import pandas as pd

from radar_core import sessions
from radar_history import build, inputs
from radar_reconcile import check

DATA = Path(__file__).resolve().parents[1]/'assets'/'data'
REPLAY = ('https://github.com/Yeoninm/Yeoninm.github.io/blob/'
          '4f75efec12cc46f86904751fdef184938b81d237/assets/data/radar-history-cn.json')
SW = 'https://github.com/zl1990118-design/sw-index-data/tree/c7eb02d6bedbcfd8ee87890816c1d82daf46b07e'
PIN = {
    'sw/850818.json': '51c20111d225b1a3e6e8c08e46fd4b2e77d5b483519c077116a244907ca43051',
    'sw/801081.json': 'c2b9fb619e52d60cbe2ce12cf42119fbee6a05d2f71aa37175899c884c76af35',
    'delta/2026-09.json': '942d8be06daa7ba8d682c17fc0975534a9685db6134e4c771fa13531c7d6e4d6',
    'delta/2026-10.json': '5bad4ffaa84656e467a14da1cb851fd9ece3270886c044f9569e08ff79d5d7e6',
    'delta/2026-11.json': 'e536bb9018fd88d710ff3050f2656cee2743bdde7c6fd2e9afe53b277515a453',
    'delta/2026-12.json': '6b53015c7f1411dcdecf2f3f7b3e50a7e9ec71c8d3a3b4a3732484d0cc6ac0f9',
}
MISSING = ['2026-09-30','2026-10-15','2026-11-26','2026-11-27','2026-11-30']
BARS = {
    'sz000636':'43fea4b9632ea6500a3863ec8b3e9b7650d33c3793c33d67de909690ba712527',
    'sh000300':'aeb260720c7a6fda05947e4f406610521053fdfeb5e19811704b0c0cab725ec7',
}


def sw_series(folder, calendar):
    raw = {}
    for name,digest in PIN.items():
        path = folder/'l8sw'/name
        check(path,digest)
        raw[name] = json.loads(path.read_bytes())
    result = {}
    for code,name,level in [('850818','半导体设备','L3'),('801081','半导体','L2')]:
        series = raw['sw/'+code+'.json']
        if (series['code'],series['name'],series['level']) != (code,name,level):
            raise ValueError('SW classification')
        prices = {}
        for row in series['day']+[v for n,d in raw.items() if n.startswith('delta/') for v in d[code]]:
            stamp,op,hi,lo,close = row
            if not 20251231<=stamp<=20261230:
                continue
            if not 0<lo<=min(op,close)<=max(op,close)<=hi or prices.setdefault(stamp,row)!=row:
                raise ValueError('conflicting daily bars')
        result[code] = {pd.to_datetime(str(day)):v[-1] for day,v in prices.items()}
    dates = pd.to_datetime(['2025-12-31']+calendar)
    frame = pd.DataFrame(result).sort_index()
    if not frame.index.isin(dates).all():
        raise ValueError('SW non-session')
    frame = frame.reindex(dates)
    for code in result:
        if frame.index[frame[code].isna()].strftime('%Y-%m-%d').tolist()!=MISSING:
            raise ValueError('SW coverage changed')
    return frame


def example(folder):
    values = {}
    dates = [d for d in sessions('CN','2026-06-12') if d>='2026-02-02']
    for ticker,expected in BARS.items():
        raw = json.loads((folder/('cn8-'+ticker+'.json')).read_bytes())
        rows = raw['data'][ticker]['day']
        digest = hashlib.sha256(json.dumps(rows,separators=(',',':')).encode()).hexdigest()
        if raw['code']!=0 or digest!=expected or [r[0] for r in rows]!=dates:
            raise ValueError('representative bars changed')
        values[ticker] = [float(r[2]) for r in rows]
    return pd.DataFrame(values,index=pd.to_datetime(dates))


def scan(folder):
    # Check every path and transition before selecting any examples. Do not retune R5.
    price,daily,names,lo,k = inputs(folder,'CN')
    archive = build('CN',price,daily,names,lo,k)
    if archive!=json.loads((DATA/'radar-history-cn.json').read_bytes()):
        raise ValueError('candidate archive mismatch')
    dates = archive['dates']
    months = Counter(dates[e['at']][5:7] for e in archive['events'])
    coverage = dict(pool=archive['size'],monthly=[months[f'{m:02}'] for m in range(1,13)],
                    missingSW=MISSING,firstMLCC=price.loc['2026':,'880588'].first_valid_index().date().isoformat())
    if coverage['firstMLCC']!='2026-06-05':
        raise ValueError('MLCC vintage changed')
    return price,names,archive,coverage


def extend(folder,stories,fact,wave,px,names,d):
    dates = d['dates']
    by_code = {s['code']:s for s in stories}

    def f(day,*args):
        return fact('2026-'+day,*args)

    def period(code,start,*notes):
        # Boundaries come from the frozen candidate archive. Neither date is a news alert.
        start = '2026-'+start
        e, = (e for e in d['events'] if e['code']==code and dates[e['at']]==start)
        end = dates[e['at']+len(e['move'])-1]
        if e['steps'][0][1]!='start' or e['reason']!='ended' or not notes:
            raise ValueError('unverified candidate window')
        begin = fact(start,'selected','五日相对强度回放入选。',REPLAY)
        if notes[0]['day']==start:
            begin['detail'] = notes[0]['detail']
            begin['links'] = notes[0]['links']+[REPLAY]
            notes = notes[1:]
        facts = [begin,*notes,fact(end,'exit','满足回放退出条件，产业逻辑仍需另行判断。',REPLAY)]
        out = wave(px,code,facts,basis='r5')
        if out['result']!=dict(until=end,change=e['move'][-1],excess=e['rel'][-1],dd=e['dd']):
            raise ValueError('replay results drifted')
        return dict(out,code=code,proxy=names[code])

    def add(name,code,logic,waves,**extra):
        stories.append(dict(name=name,code=code,proxy=names.get(code,name),logic=logic,waves=waves,**extra))

    # Keep the May stock episode inside the broader storage wave with all its original sources.
    memory = by_code['880672']
    may = memory['waves'].pop()
    memory['logic'] = '存储涨价与企业级 SSD 订单分阶段发酵。5 月个股爆发位于 4 月开始的板块波段内。'
    memory['waves'].extend([
        period('880672','04-13',*may['facts']),
        period('880672','01-16',f('01-16','rise','兆易创新、通富微电等涨停。',
            'https://finance.sina.com.cn/stock/bxjj/2026-01-16/doc-inhhnqnx5594996.shtml'))])
    huawei = by_code['880689']
    huawei['name'] = '国产算力与华为链'
    huawei['logic'] = '春季芯片业绩和年末华为产业链分别观察。春季用宽口径半导体作背景，无法单独衡量 AI 芯片。'
    huawei['waves'].append(period('880491','04-10',
        f('04-30','rise','寒武纪、芯原股份涨停，国产算力公司一季报受到关注。','202604303726606118')))
    by_code['880491']['logic'] = '有研硅、沪硅产业等是硅片观察对象。下方使用宽口径半导体板块，仅作市场背景。'
    add('PCB 与铜箔','880550','AI 互联材料。PCB 与复合铜箔共用一条产业叙事，上下两轨分别计价。复合铜箔还涉及电池材料。',[
        period('880550','04-13',
            f('05-13','rise','板材供需与价格受到关注，PCB 个股延续上涨。','202605133735694412'),
            f('05-26','again','生益电子等多只 PCB 个股涨停。','202605263749559119'),
            f('06-24','again','PCB 与光通信板块盘中反弹。','202606243781195232')),
        period('880646','04-15',
            f('04-27','rise','覆铜板上游材料提价，铜箔股多数走高。','202604273719788198'),
            f('04-29','again','铜冠铜箔涨停并刷新股价高点。','202604293724320744')),
        period('880550','08-06',
            f('08-07','again','PCB 反弹，景旺电子两连板，宝鼎科技等涨停。',
              'https://www.nbd.com.cn/articles/2026-08-07/4534996.html'))],paired=True)
    add('先进封装','880635','封装产能扩张和算力芯片互联需求受到关注。',[
        period('880635','04-08',
            f('05-11','rise','先进封装集体上行，天承科技、盛合晶微领涨。','202605113732885737'),
            f('05-26','again','长电科技连续两日涨停。','202605263749588515'))])
    add('CPO 与光通信','880656','高速光模块需求多次带动板块反弹。6 月和 9 月的回放区间也有亏损，12 月再度回落。',[
        period('880656','04-08',f('04-08','rise','中际旭创、新易盛股价创新高。','202604083698383871')),
        period('880656','05-11',f('06-03','again','光模块龙头领涨，CPO 集中走强。','202606033758800366')),
        period('880656','06-18',f('06-24','again','光通信和 PCB 同步反弹。','202606243781195232')),
        period('880656','08-06',f('08-14','again','量产消息带动 CPO 个股集体反弹。','202608143841858179')),
        period('880656','09-16',f('09-16','again','高速光模块采购预期上调，长芯博创、光迅科技等领涨。','202609163875895763')),
        period('880656','11-27',f('12-07','pullback','新易盛、中际旭创等盘中下挫。','202612073948752041'))])

    add('创新药','880652','授权合作与行业政策受到关注。7 月入选后走弱，9 月只有同期观察。两段均采用通达信创新药指数。',[
        period('880652','07-16',f('07-16','rise','创新药连续活跃，多只个股盘中上行。',
            'https://www.nbd.com.cn/articles/2026-07-16/4474978.html')),
        wave(px,'880652',[
            f('09-21','sample','创新药板块走强，恒瑞医药收涨。','202609213879663624',
              'https://finance.sina.com.cn/stock/aiassist/ggsp/2026-09-21/doc-inisqkzx2170468.shtml'),
            f('09-29','rise','对外授权再受关注，创新药相关基金盘中走强。','202609293886229666')
        ],basis='evidence')])
    add('石油开采','880311','两次油价波动期间，上游开采企业相对走强。',[
        period('880311','07-08',f('07-14','rise','国际油价上行，中国石油、中国海油走高。','202607143805496858')),
        period('880311','09-28',f('10-14','rise','中国海油、中国石油等股价创阶段新高。','202610143895259549'))])
    add('银行与红利','880471','7 月银行集中派息。以银行板块价格作防御性对照，不计入现金分红。',[
        period('880471','07-10',f('07-10','notice','中国银行、交通银行、招商银行等六家银行集中派息。','202607103801882352'))])
    equipment = sw_series(folder,dates)
    if equipment.loc['2026-04-09':'2026-08-04','850818'].idxmax()!=pd.Timestamp('2026-07-09'):
        raise ValueError('equipment high date')
    eq = wave(equipment,'850818',[
        f('04-09','sample','中微公司等厂商集中发布国产刻蚀、沉积和离子注入设备。',
          'https://www.caiwennews.com/article/1431705.shtml'),
        f('06-17','rise','盛美上海、拓荆科技领涨，设备链集中走强。','202606173774399934'),
        f('07-09','peak','所示区间内设备指数收盘最高点，事后确认。',SW+'/sw/850818.json'),
        f('08-04','again','经历回撤后，长川科技、华峰测控等反弹。',
          'https://m.21jingji.com/article/20260804/herald/9c8d5faf79576dd1f735f5cee3ace97a.html')
    ],basis='evidence',benchmark='801081')
    add('半导体设备国产替代','850818','国产设备新品与晶圆厂扩产带动关注。4 月至 8 月是一段有资料的观察期，包含 7 月高点之后的回撤。',[eq],benchmark='申万半导体',source=SW)
    stories[-1]['proxy'] = '申万半导体设备'
    # 880588 has no 2026 prints before June 5. A named company is illustrative only.
    sample = example(folder)
    def ceramic(*facts):
        return wave(sample,'sz000636',facts,basis='evidence',benchmark='sh000300')
    add('MLCC · 被动元件','000636','AI 服务器用量与元件提价。880588 年内首笔行情为 6 月 5 日，前两段仅对照风华高科，无法评估板块入选率。',[
        ceramic(f('02-24','sample','开市首日风华高科涨停，市场关注高容产品需求。',
                  'https://finance.sina.com.cn/roll/2026-02-24/doc-inhnwrqw3250981.shtml'),
                f('02-27','rise','供应链走访反映高规格产品现货价格回升。',
                  'https://finance.sina.com.cn/roll/2026-02-27/doc-inhphkey9825802.shtml')),
        ceramic(f('04-15','sample','需求与龙头厂商提价引起市场关注。','202604153705678869'),
                f('05-26','rise','厂商提价，风华高科、三环集团等股价走强。',
                  'https://finance.sina.com.cn/jjxw/2026-05-26/doc-inhzffsp2286654.shtml'),
                f('05-28','again','鸿远电子、风华高科、火炬电子等盘中涨停。','202605283752551338'))
    ],benchmark='沪深 300')
    stories[-1]['proxy'] = '风华高科（单股示例）'
    for s in stories:
        s['waves'].sort(key=lambda w:w['last'],reverse=True)
    stories.sort(key=lambda s:s['waves'][0]['last'],reverse=True)
