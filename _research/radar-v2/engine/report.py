"""Build one private offline replay with no external assets."""
import argparse,json
from pathlib import Path
import pandas as pd
from engine.snapshot import generate
from engine.radar import inputs
M={'tdx':'A 股 · 行业与概念','cn_theme':'A 股 · 固定概念','sw2':'申万二级','sw3':'申万三级','us':'美国行业','crypto':'加密资产'}
CAVEATS={'tdx':'第三方归档的通达信代码板块，行业与概念混合，存在交叉。无逐日原始版本。',
'cn_theme':'6 月末固定成分的等权代理。沪深主板与创业板，缺科创板、北交所与 ST，未完整复权。',
'sw2':'二级行业指数，期间有效数从 127 到 120。对后续缺价的预警按未确认计。',
'sw3':'三级行业指数。2025 年中以前及 2026 年 9 月末以后的断档区间已截去。',
'us':'Kenneth French 49 个市值加权行业。归档截至 2026 年 5 月，存在发布延迟。',
'crypto':'11 个有连续记录的币。固定样本漏掉失败币和新发行币。自然日计时。'}
def make(a):
    bundle={}
    for m,title in M.items():
        r,names,_=inputs(a.root,m)
        r=r.loc['2023-10-01':]
        scores=pd.read_csv(a.results/(m+'_scores.csv')).set_index('rule')
        scores=scores.loc[[k for k in scores.index if not k.endswith('_early')]]
        e=pd.read_csv(a.results/(m+'_audit.csv'),keep_default_na=False).sort_values('date',ascending=False)
        ev=e.reindex(columns=['date','name','ret10','excess10','watch_hit','track_hit','quiet_hit','track_late'],fill_value='')
        z=pd.read_csv(a.results/(m+'_null.csv')).recall.mean()*100
        bundle[m]=dict(title=title,caveat=CAVEATS[m],size=len(r.columns),random=round(z,1),
          scores=json.loads(scores.to_json(orient='index')),events=json.loads(ev.to_json(orient='values',double_precision=5)),
          dates=generate(r,names,m)[-245:])
    extra={}
    for f in ['monthly','sensitivity','conditional']:
        if (a.results/(f+'.csv')).is_file():
            x=pd.read_csv(a.results/(f+'.csv'))
            if f=='conditional':x=x[x.selected]
            extra[f]=json.loads(x.to_json(orient='records',double_precision=5))
    src=Path(__file__).parent.parent/'web'/'template.html'
    template=src.read_text(encoding='utf8')
    obj=json.dumps(dict(markets=bundle,**extra),ensure_ascii=False,allow_nan=False,separators=(',',':')).replace('<','\\u003c')
    a.dest.write_text(template.replace('/*RADAR_DATA*/null',obj),encoding='utf8')

if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('--root',type=Path,default=Path('private'))
    a.add_argument('--results',type=Path,default=Path('results'))
    a.add_argument('--dest',type=Path,default=Path('preview.html'))
    make(a.parse_args())
