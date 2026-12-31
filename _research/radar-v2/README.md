# 市场主线雷达 · V2 研究分支

这是一套只读的历史研究工具。保留网站 V1、原快照和更新任务。当前分支没有自动部署、自动推送或交易权限。不上传行情原文、持仓、令牌、快照或回测输出。

先读 [研究口径](docs/method.md) 和 [运行与协作](docs/operations.md)。原加密程序通过 [CSV / JSON 适配器](docs/bridge.md) 加入。另有 [A 股时点概念源](docs/ts_source.md)、[固定成分实验](docs/cn_theme_source.md)、[美国行业](docs/us_source.md)、[加密归档](docs/crypto_source.md)。

## 本地复现

在仓库的 `_research/radar-v2` 下运行。Python 3.10+，推荐 macOS 或 Linux。研究归档需联网，数据保留在本地。建议每一批次使用独立目录。历史归档脚本固定来源版本，不能充当生产增量更新脚本。

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python fetch_indexes.py --out private
python fetch_us.py --out private
python fetch_crypto.py --out private --cache private/crypto_raw
python fetch_cn_theme.py --out private --cache private/concept_tmp
python -m engine.radar --root private --out results tdx cn_theme sw2 sw3 us crypto
python -m engine.audit --root private --out results
python -m engine.stress --root private --out results
python -m engine.leaders --cache private/concept_tmp --out results
python -m engine.report --root private --results results --dest preview.html
node tests/report_smoke.cjs preview.html
python -m engine.snapshot tdx --root private --expected 2026-12-30 --out private/tdx-shadow.json
python -m engine.handoff tdx --results results > private/queue.jsonl
```

只复现主实验可用 `python fetch_indexes.py tdx --out private`，随后 `python -m engine.radar --root private tdx`。冒烟测试用 Node.js，研究引擎无需 Node。下载脚本依赖第三方归档持续可访问。如上游不可用，使用有权访问的相同版本，缺失日期不得跨日拼接。生成的 HTML 需在支持 JavaScript 的本地浏览器打开。

可选的个股小组回放使用自备 cases.csv 与 cases_early.csv，在生成页面前运行 `python -m engine.cases --root private`。字段 date、group、name、adj_close，日期 ISO、唯一键为日期与名字，每日包含一行 group=基准。扩展表只取电力与网络安全，主表取其余分组。缺失停牌不填。fetch_cn_cases.py 只能交叉检查三只个股，不能重建全部小组。

## 输出

- *_events.csv 逐次强势事件和各算法的首次入选日，*_audit.csv 另含窗口开始前、确认后补报与宽名单。
- *_scores.csv 提供覆盖率、误报、前瞻表现与按月配对重采样区间。*_alerts.csv.gz 是全部成熟候选，*_picks.csv 含尾部尚未结算记录。预警的未来收益以小数存，scores 的比率是百分数。
- sensitivity.csv 对比阈值和提醒数量，*_null.csv 为随机对照。它们及 cluster_summary.csv 的比例均为小数。leaders.csv 检查触发主题后选股的增量。conditional.csv 可选。
- engine.snapshot 只读历史输入，按交易日校验并生成单市场 shadow JSON。engine.handoff 仅输出供审核的研究请求，不写 GitHub。HTML 是离线研究模板，直接打开空模板不会展示真实研究结果。

版本控制建议使用只包含代码、合成测试与规则说明的提交。对现行网站的改动需要独立发布决策。
