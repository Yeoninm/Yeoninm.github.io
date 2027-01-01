# 市场主线雷达

## 线上与交接

线上使用 Limin’Log 的默认模板。当前主线、历史观察、候选回放与 V1 公开快照独立读取。V1 榜单仅作折叠证据。5 日和 20 日涨幅沿用提供方口径，存在交易日缺口。快照日期或结构无法核对时显示错误。没有数据时不从研究报告填值。

Dot 按 main 的 V1 方法维护每日快照，并独占美股和 Crypto 的 current 数据更新。#2 不写这三份生产数据。[独立审计](https://github.com/Yeoninm/Yeoninm.github.io/issues/5) 的缺陷由 Dot 转交工程。当前判断与历史展示按已授权的版本单独发布，不替换日更脚本。每次启动、续接、交接前后检查 [总入口](https://github.com/Yeoninm/Yeoninm.github.io/issues/1)、[工程](https://github.com/Yeoninm/Yeoninm.github.io/issues/2)、[运行](https://github.com/Yeoninm/Yeoninm.github.io/issues/3)、[研究](https://github.com/Yeoninm/Yeoninm.github.io/issues/4) 及最新评论。只在 #2 记录认领、阻塞和验收状态变化。私有数据和报告留在仓库外。

## 本地影子运行

Python 3.9+ 需要 lxml 和系统时区数据。使用独立的私有工作目录，上海收盘后指定最近的完整交易日。保留前一份有效文件，遇到异常停止。以下步骤不会改变线上 V1。

```sh
python3 -B -m unittest discover -s scripts
python3 -B scripts/market_radar.py --expected-date YYYY-MM-DD --output "$HOME/.radar/shadow.json"
```

可选参数 `--crypto-scan PATH` 接受已授权的本地 v4 扫描，只处理市场合约池内的字段。历史回放、修订、个股案例和旧信号均不触发新提醒。

## 影子文件

- `schema: 2` 仅用于本机验证，与线上 `schema: 1` 分开保存。版本变更时不比较旧名次。
- `markets.CN` 与 `markets.US` 各自存储 date、各周期的基准日期 from、benchmark 和 rows。日期按当地最后一个已收盘交易日计算。在上海收盘时美股通常还是上一个交易日。无单独美股定时任务。只在同版本、同池、连续交易日才显示 delta。history 保存最近 250 次记录的两个股票市场排名和触发 ID。同一美股日期可能跨多个上海快照，通知须按市场、日期及 ID 去重。
- `broad` 保留特特股全市场单日搜索范围，排除重名链接和异常广度，仅保存 20 行摘要。供应方多日字段不参与排行。多日榜按严格 5 日超额排序，不再依赖旧综合分数。按交易日历检查起点和终点。
- `stock` 为中财网复权个股日榜、5 日榜和近月榜。近月不等于 20 个交易日。`leaders` 对 5 日相对强度前三板块，核对特特股有日期的详情、板块代码及东方财富可见成分代码交集，再与中财网 5 日榜核对代码和期末价。列表可能截断，交集小于 3、身份不符或接口中断时该附加栏不可用，不替代成分，不参与历史回测。实时成分表并非历史成员名册。必要行情校验失败会终止整次刷新。
- `markets.crypto` 单独列明 UTC 时间、BTC 涨幅和公开合约相对强弱。不发布完整原始行情、扫描文件、账户、个人资料或密钥。

## 交易日与数据来源

- [上海证券交易所 2025](https://www.sse.com.cn/disclosure/announcement/general/c/c_20241223_10767108.shtml)、[2026](https://www.sse.com.cn/disclosure/dealinstruc/closed/c/c_20251222_10802510.shtml)、[2027](https://www.sse.com.cn/disclosure/dealinstruc/closed/c/c_20261224_10842072.shtml)。[纽交所 2025](https://www.nyse.com/publicdocs/ICE_NYSE_2025_Yearly_Trading_Calendar.pdf)、[2025-01-09 临时休市](https://www.nyse.com/publicdocs/nyse/markets/american-options/rule-interpretations/2025/National_Day_of_Mourning_20250102.pdf)、[2026–2027](https://www.nyse.com/trade/hours-calendars)。周末调休不开市。未配置年份直接失败，每年和临时休市时由开发者更新。
- A 股使用[东方财富](https://quote.eastmoney.com/center/boardlist.html)板块价格指数和沪深 300，案例个股用前复权行情。美股使用[腾讯行情](https://gu.qq.com/)的 [11 只行业 ETF](https://www.ssga.com/us/en/intermediary/capabilities/equities/sector-investing/select-sector-etfs) 与 SPY 的收盘价格，不含现金分红。样本从 2025-12-08 起，避开 [12 月拆股](https://www.ssga.com/library-content/products/fund-docs/etfs/us/information-schedules/ap-notice/notice-to-aps-stock-splits-11-21-25.pdf)。单日异常跳变触发人工检查，新增拆股必须复核。
- 1/5/20/60/120 日一律用 T 与 T−N 收盘价计算，须完整覆盖 N+1 个交易日。不前填、不向前找更早的价格。拒绝跨日期、缺失、重复、乱序和非法价格。个股遇停牌时相关窗口空缺。供应商修订和事后复权仍可能影响历史结果。

## 复算研究

在本地使用独立缓存和输出路径，勿在公开仓库保存源文件。空缓存会取公开日线，复用相同截止日缓存可离线重算。省略可选参数时报告只含股票市场。若要复现币圈统计，需有相同时段的原始历史扫描。

```sh
python3 -B scripts/radar_study.py --cache /tmp/radar-20261230 --output /tmp/radar-study.json
```

- 研究期间为 2026-01-01 至 2026-12-30，A 股另以 2025 年 3 至 12 月复核。26 个板块取自收集时取得完整日线的固定研究池，已去掉重复的电子化学品三级序列。其余部分请求断连。11 只美股 ETF 覆盖标普 500 行业。固定池存在事后选样、分类调整和幸存者偏差。板块可重叠，未构造历史全市场含退市股票的成分面板。个股案例不计入板块捕获率。
- 信号只能使用当日及此前的价格。5 日涨幅至少 2%，5 日超额至少 1.5 个百分点，至少 3 天上涨。触发后静默 10 个交易日。标签单独计算，10 日涨幅至少 8% 且跑赢基准至少 5 个百分点的首次跨越为 T，间隔需超过 20 个交易日。区间开始前看 T−14 至 T−10，达标前看 T−10 至 T−1，两者不能相加。对照为各标的所有可评估日期的信号覆盖率，按达标次数加权。
- 提醒后 10 日内没有新达标事件即误报。样本末尾不足 10 日者单列。收益从次日开盘到第 5/10/20 日收盘，按终值扣 0.2% 往返假设成本，回撤为开盘入场至逐日收盘的峰谷跌幅。没有模拟涨跌停排队、流动性或组合净值，指数不可直接成交。命中不等于赚钱。
- 币圈用当次可见的公开合约池，每隔至少 24 小时取首条完整记录，按 24 小时相对 BTC 涨幅取前 10%。观察 24 至 30 小时内首次复查，涨幅至少 5% 且跑赢 BTC 至少 5 个百分点记为强势。窗口缺失、币种缺价与未结算数单列。未计资金费、手续费或滑点，稀疏扫描回撤属于低估。所用样本可能受 BTC 下跌触发机制影响。

## L2 影子接口 radar.signal/1

运行 `python3 -B -m unittest discover -s scripts -p test_radar_contract.py`。合成文件 [radar-example.json](radar-example.json) 模拟已收盘的正式数据，所有代码、数量、时间和判定都仅供测试。用 [radar_contract.py](radar_contract.py) 的 `accept(previous, doc, scope, decision_at)` 做影子验收。返回保留的快照、可用的新 ID 及原因。没有任何通知、文件覆盖或联网操作。

| 字段 | 约定 |
| --- | --- |
| schema | 固定字符串 radar.signal/1 |
| market、universe_id、benchmark_id、rule_version | 共同组成调用端预先批准的 scope，按市场、当时可见的池版本、基准和规则隔离状态。禁止从待验文件反推授权 |
| session | YYYY-MM-DD，对应最近完整交易日。CN 上海 15 时，US 纽约保守按 16 时，休市回退。CRYPTO 为完整 UTC 自然日，次日零点结束。零散 24 小时扫描单列 |
| available_at | 该修订实际首次可读时间，含 UTC 偏移量。不得早于收盘或晚于独立传入的 decision_at。无当时证据的历史数据仅可回放 |
| source_revision | 每个 session 从正整数开始的来源修订号。已采纳的同日修订另存审计，不重发或更改当日结果 |
| data_status | official 正式、replay 回放、stale 过期、missing 缺失。只有通过全部校验的正式版本才可更新影子状态 |
| expected_count、observed_count | 上游先按每个来源的批准名单核对身份与日期，写入应有和实际有效的不同标的数。两者须相等且为正，计数本身不能代替名单核实 |
| signals | 当日新信号列表，元素含稳定的 code 和 signal_id。用 signal_id(doc, code) 对 schema、scope 四字段、session、code 的紧凑 JSON 数组取 SHA-256 前 32 位十六进制。重复、缺失、错码都保留上次有效状态。合法空数组表示无提醒 |

`replay` 只接收本地固定池 rs-1 结果，拒绝名单变化，不升级为正式数据。保留首次观察、首次重点入选和实际送达各自的时间与版本。任何显示记录均不能推断已发通知。G2-01 的 `choose` 在同主题与当时成分证据均吻合时共享冷却，迟到修订不回写，证据不足标待核。按代码的主实验保持独立。

## 本机定时读取（L8）

L9 兼容了 P0 和 RADAR-ACCEPT-01。工程提交（engineering-ready）单独记录，不能据此认定 Dot 正在验收。所有者退回（reviewed-fail / implementation-ready）后，旧提交从当前待办移入历史，修复按新派单跟踪。遇到同一明确输入版本则重新打开该版本。范围限制可单独成单，后续范围澄清只附加评论编号。Dot 自行认领尚在排队的任务后，本地不再重复列为待办。以实际 Issue 最新结论为准。

经用户授权，开发期使用 macOS 用户级 LaunchAgent `io.github.yeoninm.radar-inbox`。登录后和每 7200 秒以系统 Python 隔离运行本机审核过的 `radar_watch.py --immediate` 副本。只读固定 GitHub 仓库 #1–4，按 #2 所有者派单和回执整理本机待办。模型调用、执行、发信、写入 GitHub 和部署均不在定时任务中。只有工程会话核实输入与权限后才实际签收。睡眠、未登录或网络故障会推迟检查。

- 只认所有者数字 ID、登录名、OWNER 身份及指定 Issue。支持 L8-COVERAGE 等多段编号和优先级补充。版本可在独立一行注明 `input=完整40位小写提交号`，无版本时按评论 ID 和更新时间区分。明确版本的重复派单合并，修订待复核，优先补充不重复建单。未提交 ready 的 claimed 或 blocked 超过两小时重新列为待检查。已替代的三条早期派单仅按旧评论号登记。
- 状态在用户 Application Support 下的专用 watch.sqlite。只保存工单计数和摘要、编号、版本、状态与时间。任何分页缺失、错仓、重定向或失败均保留前一份状态。失败延迟从 5 分钟递增到 2 小时，上限后仍按原定周期重试，无高频后台重试。状态中的 last_success 为上次成功时间，latest 依次记录尝试时间、结果、连续失败数及最早下次普通检查时间，均为 Unix 秒。
- 下列命令依次提供源码测试、读取已安装状态和手动检查。暂停用 bootout，恢复用 bootstrap。不要因仓库中脚本更新就自动换入本机副本。重装需核对源文件和显式授权。部署本机服务时，用户目录中的专用副本权限为 600，启动参数为 /usr/bin/python3 -I -B、脚本绝对路径和 --immediate，RunAtLoad 为真，StartInterval 为 7200。无需 GitHub 令牌。

```sh
python3 -B -m unittest discover -s scripts -p test_radar_watch.py
label=io.github.yeoninm.radar-inbox
watcher="$HOME/Library/Application Support/$label/radar_watch.py"
/usr/bin/python3 -I -B "$watcher" --status
/usr/bin/python3 -I -B "$watcher" --immediate
```

```sh
launchctl bootout "gui/$(id -u)/$label"
launchctl bootstrap "gui/$(id -u)" "$HOME/Library/LaunchAgents/$label.plist"
```

## L4 本地接单器试运行（隔离模拟，不用于定时读取）

```sh
python3 -B -m unittest discover -s scripts -p test_radar_inbox.py
python3 -B scripts/radar_inbox.py --dry-run --immediate
python3 -B scripts/radar_inbox.py --dry-run
python3 -B scripts/radar_inbox.py --dry-run --pause
python3 -B scripts/radar_inbox.py --dry-run --resume
```

每次执行只检查一次。启动或交接用 --immediate，仍尊重失败退避。普通调用按距上次检查的时间判断是否到期，默认开发期 2 小时。仅集中联调用 --phase integration 10 分钟，结束恢复默认。Dot 在 #1 明确稳定阶段后用 --phase stable 6 小时。此程序不安装调度器，不唤醒模型，不执行工单中的命令，也不写 GitHub。实际认领仍由当前工程会话在 #2 留言。后台与实际执行需另行确认。

只读指定仓库四单，核对 origin、当前工程分支、本机已知输入提交、#2 所有者身份、派单 ID、评论 ID 和未变更时间。未知任务及修订留待人工核准登记，不能从 Issue 扩权。已有人回执的任务跳过。仅在本地模拟一次固定校验，模拟 ready 不代表工程完成。试运行状态保存在仓库外的 ~/.radar-inbox/dry.sqlite，可用 --state 指定独立私有目录。记录仅含时间、任务与版本、状态、次数和下次时间。SQLite 写锁串行去重，进程中止自动回滚未完成的模拟。离线与权限错误 5 分钟起指数退避，连续 5 次暂停，单任务失败 3 次暂停。--resume 手动恢复。定时读取若启用还需可用的本机环境与网络。

## D2 复核与 L5-R1 影子页

`accept` 只检查结构。集成时必须通过 `admit`，调用方从批准的独立目录提供 manifest（市场、池版本、有效起止日、首次可得时间、完整代码），从只读接收日志提供 observation（scope、日期、修订、状态、received_at、实际代码和触发代码）。禁止从待验文件抄出凭证。缺日志、伪造计数、未知代码及迟到身份均不接收。真实来源未获证明时继续用 replay。

```sh
python3 -B scripts/radar_shadow.py --output "$HOME/radar-preview.html"
python3 -B -m unittest discover -s scripts -p 'test_radar_*.py'
```

输出路径须在仓库外且尚不存在。L5-R1 仅引用当前 V1 的收盘日期、核对时间、已展示榜单、名次与有来源的当日领涨股。原板块 ID 保留在表格中。默认只给出一次判断或明确证据不足，依据可展开。严格 5/20 期、历史身份、板块业务关系、可信催化和独立主线判定尚待补齐。测试提供合成单一结论插槽，命令行不生成或接收推断结论，不连生产。G4 方法另验。

## L3 冻结研究复现与 FWD-01

以下仅在仓库外保留输入与输出。依赖 Python 3.10+、numpy 1.26 至 2.x、pandas 2.2 至 2.x。先在独立目录取得并复核 [冻结版本](https://github.com/Yeoninm/Yeoninm.github.io/tree/91d7dd63fc6efe0e92a4cc3b0609df4c34109d10/_research/radar-v2) 的程序。将 REF 设为该目录，LAB 设为独立的新建私有目录。脚本核对输入 SHA-256，原实验只加载审阅过且指纹匹配的冻结引擎。使用新的输出路径避免覆盖旧账。

```sh
python3 -B "$REF/fetch_indexes.py" tdx --out "$LAB/inputs"
python3 -B "$REF/fetch_us.py" --out "$LAB/inputs"
python3 -B "$REF/fetch_crypto.py" --out "$LAB/inputs" --cache "$LAB/crypto_raw"
python3 -B scripts/radar_reconcile.py --inputs "$LAB/inputs" --engine "$REF/engine/radar.py" --output "$LAB/reconciliation.json"
python3 -B scripts/verify_forward.py
python3 -B scripts/radar_forward.py --inputs "$LAB/inputs" --market tdx --output "$LAB/tdx-new"
```

复现先独立重建原实验所有 TDX 规则，核对事件、成熟预警、尾部未成熟、预热候选、首次入选日期与命中。差异非空时退出失败。原法可能与强势窗口重叠。新实验完全不读取旧结果，输出仅供私下核查的 summary.json、alerts.csv、events.csv。用 --group restart 在新目录单独复算再启动，使用 --market us 或 crypto 切换市场。不得合并不同市场或池的分母。

- TDX 按代码排序，预热自 2025-10-10，计分从 2026-01-05 至 2026-12-08，标签截至 2026-12-30。美股按 49 个市值加权行业，从 2014 年预热，2015 年起计分。加密使用 2021 年底可确定的连续有价子集，自 2022 年 1 月预热，2 月起计分。均留最后 16 期结算。美股沿用定版日历，币种使用 UTC 连续日。供应商修订、代码存续和缺少首次可见证据会造成偏差。历史数据均为代理回放，无独立未见样本，不训练、不调参。后续独立验证须清除跨界标签，至少隔离 16 期。
- H 和 K 分别为 A 股 8 个百分点与 3 席、美股 6 与 2、加密 15 与 1。每天使用同池所有完整有效区间的中位数和平均并列百分位。按收盘端点计算，窗口内不能有缺价。R10 至少 H/2、超额至少 H 且百分位大于 90% 为突破。过去 20 个判定日含当日，均须具备完整 10 期窗口。R5、X10 均低于 H/2，R10、R20 均低于 H，且近 20 日无突破才进入新启动组。有突破单列再启动。历史不足单列。
- 从最早有资格日起独立冷却 5 期，同分代码升序。3/5/20 日榜与 pulse 共用资格和名额。pulse 为 50% 的 R3 排名、30% 的 R5 排名和 20% 的近 5 日跑赢日中位数频率排名。另抽 100 组均匀随机分数，种子 20261231。
- t+1 到 t+11 收盘满足全新突破，t+12 至 t+16 至少 3 天相对 t+1 的累计超额达 H/2。完整结算才评价。t 到 t+1 另记。仅在计分期内扫描合资格窗口，按同代码首日起 20 期内归组，边界不续期。只有自身窗口合格的提醒可归组。主指标为每 100 个预算席位的独立命中，另列窗口命中、重复、落空、空缺、失联、区间外未到期。按首次命中月与 R5 配对重采样 3000 次，种子 728，列差值的 95% 区间及最弱月。
- 敏感性按事件首日和代码排序，按最近三期内组首事件、截至前一日 60 期日收益相关至少 0.8 且共同观察至少 30 期合并，仅用于检验主题重叠。后续 5/10/20 期表现从 t+1 收盘计，最大回撤含起始收盘。行业指数和合约代理不等同成交，未计费用。历史本地 24 小时扫描与这份加密日线分开评估。

## L5-R2 三市场预览

沿用 L5-R1 的生成命令。若有本机 rs-1 的研究文件，附加 `--study "$LAB/display.json"`，仅取美股行业 ETF 截止日、数量和加密扫描的 UTC 截止时间。省略时相应市场明确标记缺失。上海收盘、纽约收盘、完整 UTC 日和滚动 24 小时窗口相互隔离。若输出文件旁已有私有 radar-audit.html，则按市场链接至 tdx、us、crypto 三个锚点。除非链接目标已存在，否则不生成回测链接。

默认只解释可用证据及不足。G4-R2 通过前，命令行不接收叙事结论。合成测试通过 reviewed 参数检查独立市场的首要结论、次级结论、业务证据组、批准版本、首次可见时间与稳定身份。没有有效核心结论时不提拔次级结论；已有结论保留上游顺序，相同 ID、相同名称或证据组交叉的内容不能占用第二席，最多三条。阶段和失效条件随结论提供。该入口仅用于测试界面，不能替代上游方法和数据验收。L6 生命周期标记等待 G4-R1 定义，不从历史价格倒推。

## L5-RELEASE-02 与 L6 初版

按 [发布工作单](https://github.com/Yeoninm/Yeoninm.github.io/issues/2#issuecomment-8243185023) 分离三种时间。盘中观察由有时点及公开出处的独立正文提供。V1 收盘快照由 Dot 维护，读取失败不影响盘中正文。历史回放按市场展开时才读取 `assets/data/radar-history-{cn,us,crypto}.json`。这三份派生摘要不加入每日任务。更新收盘文件不能改写盘中观察时间或重建历史。现有观测不代表自动识别。美股与加密只有旧版历史代理时，实时栏仍标记待接入。

先按 L3 段落复现冻结的三个输入文件。运行以下命令，输出目录必须在仓库外且尚未创建。仅核对程序生成的三个公开摘要，禁止复制原始输入、私有报告或生活资料。公开输入版本、日期与标的覆盖见 [冻结方法](https://github.com/Yeoninm/Yeoninm.github.io/blob/91d7dd63fc6efe0e92a4cc3b0609df4c34109d10/_research/radar-v2/docs/method.md)。新版规则须单独验收。

```sh
python3 -B scripts/radar_history.py --inputs "$LAB/inputs" --output "$LAB/display-only"
python3 -B scripts/verify_history.py
node --check assets/radar-history.js
```

- 前端链接支持 #replay-cn、#replay-us、#replay-crypto。固定池分别使用通达信 401 板块、美股市值加权 49 行业及 Coin Metrics 11 种现货。日历分别为沪市交易日、纽约交易日和 UTC 自然日。预热及冷却计入展示前的真实输入。美股与币种的归档更早截止，不能替代当日信号。
- r5-raw/life-1 沿用 91d7dd63 的 R5_raw 入选规则。冻结的[阶段映射](https://github.com/Yeoninm/Yeoninm.github.io/issues/2#issuecomment-8243412852)用于首版展示，独立于 FWD-01。未跟踪时首次入选记启动。增强、分化和结束按当期及过去的可见数据判定，其余日期保留上一阶段。跟踪中再次入选不重置起点，缺失中断，不用新名册回填。保留未结束、未成熟、负收益及期初存续区间。里程碑只表示代理代码在回放中触发规则，同一产业链可重叠。
- dates 为真实日期，names 为入选代码名称。at 为区间起点在 dates 的零基位置。steps 依次记录相对日期位置、阶段、到下一阶段或截点的涨跌和最大回撤。move 为归一化区间累计涨跌，rel 为它减去同时段完整横截面中位数。dd 含期初收盘。high 只在结束后回看区间最高收盘，post 按 5/10/20 期依次给出结束后涨跌、相对强弱和最大回撤。null 为未成熟，gap 表示数据中断。涨跌与差值用基点整数存储。所有指标以未舍入的计算值独立取整。只输出衍生曲线与展示所需字段。

## L6-R2 年度主线与首屏（旧版，A 股现用 L8）

[工作单](https://github.com/Yeoninm/Yeoninm.github.io/issues/2#issuecomment-8245947078)及[时间修订](https://github.com/Yeoninm/Yeoninm.github.io/issues/2#issuecomment-8245954162)只调整展示。原网址及 #CN、#US、#CRYPTO、#replay-cn、#replay-us、#replay-crypto 继续可用。后面三个锚点落在年度视图。候选工具默认收起，展开时才读取对应的 radar-history-*。单点区间需手选，仅显示日期与数据未满。美股和 Crypto 没有核实的年度叙事时只列历史代理截止日。

- A 股年度观察文件为 `assets/data/radar-narratives-cn.json`，版本 `observations/1`。首屏和年表共用同一组观察。若文件异常，保留 HTML 内带日期的上次核实正文，年表允许重试。V1 日更任务及三份候选回放的输入、输出和调用方式均不变。切勿用新的收盘时间或系统时间自动推进人工观察。
- asOf 表示盘面截点，through 表示已校验的最后收盘日。core.first 为首次公开人工主线记录，record 为出处。回放入选日、真实首次候选、提醒送达需独立证据。review 保留研判时点、方法、主观方向、接下来五个交易日及核验结果，空结果为待复核。正式区间待 #4 验收。
- stories 每个独立叙事一行，按最新观察倒序，waves 可多波，允许跨叙事重叠。facts 是带报道链接的行情日期，次日回顾按行情发生日展示。条带从已核实的本轮集中爆发起算。early 仅作前期证据，live 截到观察日且包括盘中。end 表示当时报道已见本波集中退潮。仅个股回撤或分化的用 unknown，末次观察不等同于结束。days 含首尾，lag 是实际记录日减爆发日的交易日差，未上线时为空。
- code 与 proxy 是用于比较的通达信板块。dates、move 与 rel 延用上节的交易日和基点口径，首条证据之前取 5 个交易日预热，末条证据之后最多补 5 个交易日，冻结于原始归档截止日。板块和叙事范围有差异。人工观察有选择偏差，不作为自动识别命中、发信或全市场分母。

在独立开发分支用已核对的 L3 输入重建，输出到新的仓库外目录。只比对归一化结果，不提交原始行情。新核实的材料需先核验日期和出处，随同更新首屏降级正文、版本及测试。研究与生成脚本仅留开发分支。

```sh
python3 -B scripts/radar_narratives.py --inputs "$LAB/inputs" --output "$LAB/display-year"
cmp "$LAB/display-year/radar-narratives-cn.json" assets/data/radar-narratives-cn.json
python3 -B scripts/verify_narratives.py
python3 -B scripts/verify_history.py
node --check assets/radar-history.js
```

## L7 P0 三市场当前判断

[工作单](https://github.com/Yeoninm/Yeoninm.github.io/issues/2#issuecomment-8247065603)。每个市场单独读取 `assets/data/radar-current-{cn,us,crypto}.json`。L6-R2 的年表继续用于历史观察，首页不再依赖年表或 HTML 内的人工正文。Dot 的 V1 日更、发信和回放均不写当前判断。没有启动新定时器。

- `radar.current/1` 以 market、zone 和只追加的 records 组成。上海、纽约、UTC 分别记录真实的 asOf、issuedAt 和 validUntil。前两者分别为证据截点、生成判断时间，均不代指送达。日线以下个计划收盘为过期基准，盘中用当次收盘，加密滚动观察用下个 UTC 零点。美股允许提前到期或最多一小时发布宽限。纽约常规收盘为 16 时，提前收盘按 radar_observations.us_close 的 13 时核对。
- 服务端与浏览器分别按 radar_core 日历重算 days 和 lag。days 为爆发日至观察日的交易日数（含首尾），lag 为首次记录日相对爆发日的交易日差，早发现为负。加密按 UTC 自然日。更新交易所日历时同步 assets/radar-current.js 的 closed 和 early，运行 test_radar_product.py 逐日比对。本次只修时间校验，格式、调用和数据写入职责不变。
- review.window 沿用五个严格递增的有效日期，首日须晚于研判时间 review.at 所在的市场本地日期，最后一次收盘须晚于记录生成时点 issuedAt。美股按当地实际收盘，加密日截至次日 UTC 零点。已结束的历史窗口不再显示为当前预测，缓存也要重新验证。过期、当日开始、休市或倒序的错误窗口拒收，保留最近有效记录。窗口不代表预计剩余时间。
- `archive/1` 仅保留 b04ab5e 的午间原始判断与提交时间供核对。新数据为 `manual/1`，需有可核实的市场证据与出处。主线最多 3 条，按编辑核实的优先级排序，最多 2 条独立早期观察。相同 id 或同名不重复。尚无 G4 模型结论。产业核心核实主营，资金龙头按连板表现，未推断净流入。首次人工核心记录、预警送达与候选回放分开。首次无比较基线时 change 为空，后续仅与上条真实记录的 issuedAt 匹配才允许写变化。
- 公开依据来自[沪深行情](https://gu.qq.com/)与文中所列公告和市场报道、[美股收盘](https://finance.eastmoney.com/a/202612313968510162.html)、[币安公开现货接口](https://developers.binance.com/docs/binance-spot-api-docs/faqs/market_data_only)及同期报道。滚动 24 小时按接口实际截止时间展示，仅核对可验证样本。原始响应及非公开跟踪池均留在本机。
- 工程端只在独立目录更新已核实的一份公开摘要。先复制该市场已发布文件，新增条目可参考最后一条记录，省略 issuedAt、validUntil，脚本自动填写。失败、过期、同一观察重复或时间倒退均拒绝写入。浏览器按市场保留最近验证成功的公开数据，失败显示旧时点与重试；从未读到时显示缺口。禁止将原始行情、私有设置或告警数据作为条目。

```sh
python3 -B scripts/radar_current.py --market CN --entry "$LAB/new-public-entry.json" --directory "$LAB/current"
python3 -B -m unittest discover -s scripts -p test_radar_current.py
node --check assets/radar-current.js
```

## L7 P1 价格区间与历史观察

- `radar-basket-cn.json` 是独立的归一化价格参照，与当前判断的市场、叙事 ID、代表名单、爆发日、首次实际记录和观察日期逐项匹配。日期不符或价格未齐时停止显示这条曲线，保留判断。12 月 31 日的代表股来自[当天午报](https://www.cls.cn/detail/2578201)。以未复权收盘价计算每日等权价格指数，比较沪深 300 收盘表现。名单在爆发后才确定，历史表现包含事后选择，涨停时也可能无法成交，不能作投资组合实绩。
- 预热、爆发和发现有三个不同起点。图从预热首日归零。sinceBurst 用已核实爆发日收盘，sinceRecord 用不早于首次人工记录的首个市场收盘。实际预警另属 Dot，未核实时不生成预警后收益。各段分别重置累计收益与历史高点。最大回撤为区间内收盘价格相对截至当日最高收盘的最小变化。至少需要两个收盘点，单点时数值为 null。首次记录当日的收盘只能确定基点。
- `radar-narratives-{cn,us,crypto}.json` 的每个观察区间增加 sinceBurst。计算截止日取末次有证据的观察和价格归档中的较早一日，剔除前后参考点。以基点整数存储涨跌、最大回撤及相对固定基准的差值。中国板块、美股行业和加密资产分别对照同期完整的通达信板块、Fama/French 49 个行业及 11 种现货的中位数。美股存储例外，SNDK、MU、WDC、STX 每日等权对照 SPY。现货日线来自 Coin Metrics（CC BY-NC 4.0），US 与 Crypto 原始归档分别截至 2026-05-29 和 2026-05-23。当前人工观察有独立的新时点，不能拿旧代理数据补齐实时区间。
- 2026 年视图默认最新在上，近 3 月对应本版年度最后三个月。各市场只列有当时出处且能重建价格的部分观察。没有发现证据的历史观察不填写首次雷达记录、提前量或送达。空白月份没有覆盖。当时的 12 条叙事、13 个观察区间不构成命中率分母。

在仓库外使用已核验的 L3 输入及只读的腾讯公开行情缓存。以下为本版固定观察窗口的离线复核，不能作为定时日更。原始行情与新目录均留在本机。

```sh
python3 -B scripts/radar_basket.py --inputs "$LAB/quotes" --output "$LAB/basket-check.json"
python3 -B scripts/radar_narratives.py --inputs "$LAB/inputs" --output "$LAB/year-cn-check"
python3 -B scripts/radar_overseas.py --inputs "$LAB/inputs" --quotes "$LAB/quotes" --output "$LAB/year-overseas-check"
python3 -B scripts/verify_prices.py
```

价格缓存采用 [腾讯日线](https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param=sz002212,day,2026-11-16,2027-01-01,70,)的未复权响应。A 股文件名为 bar-代码.json，含 sz002212、sz002912、sz003029、sh000300。会同该日收盘后独立获取的 [cn-quotes](https://qt.gtimg.cn/q=sz002912,sz003029,sz002212,sh000300) 核对昨收与收盘价。实时响应随时间滚动，时点不符时保留已有摘要。美股存储用 jan-代码.json，四股使用 .OQ，SPY 用 .AM，查询自 2025-12-24 至 2026-01-17 的 60 条上限日线。未公开原始缓存时可直接用公开摘要和合成边界测试核对日期、重定基准、回撤与缺口。

## L8-COVERAGE 年度历史补录

[任务与验收例](https://github.com/Yeoninm/Yeoninm.github.io/issues/2#issuecomment-8269443110)。仅 A 股年表切换为 `observations/2`。L7 当前判断、V1、海外年表、原始候选文件和日更命令不变。只把页面、历史脚本、样式与 A 股归一化年表一起发布。历史页失败单独重试。以下生成器留在开发分支，不接入每日发布。

- 用冻结的 R5、401 个通达信板块全量重建 635 段，逐点核对原归档。coverage.monthly 统计各月显示起点数量（1 月含期初延续）。再以同期报道人工配对 16 个主题、29 段，跨月背景放在 logic，重叠代理保留独立的 code、proxy 和曲线。单行按末次观察排序，摘要取持续最长的一段，同长取最近。近三月保留相交区间的完整起止。每段可点开，完整候选仍在折叠层。
- 无 basis 沿用 L7 的 burst 与 sinceBurst。basis 为 r5 时 selected 和 exit 对应原始入选和规则退出。evidence 的 sample 到末次资料日仅为有价格的观察区间。两者都使用 result，不填写实际发现、爆发或确认结束日期。区间内有报道的个股爆发另标。以起点收盘为基准，days 含首尾。每段重新计算回撤、同日相对涨跌，预热不计入摘要。规则回放、事后叙事、实际人工记录和真实送达各自独立。年末回顾仅用于查找缺项，不能用人工选例计算召回率。
- 除 L3 原始 tdx.csv 之外，从[冻结申万归档](https://github.com/zl1990118-design/sw-index-data/tree/c7eb02d6bedbcfd8ee87890816c1d82daf46b07e)将 sw/850818.json、sw/801081.json 及 delta/2026-09.json 至 2026-12.json 按原路径放在 `$LAB/inputs/l8sw/`。按文件摘要、分类、冲突重复行和[交易日历](https://www.sse.com.cn/disclosure/announcement/general/c/c_20251222_10802507.shtml)核验。用申万三级半导体设备收盘点位对照二级半导体，不进行个股复权。至 12 月 30 日仅 236/241 日有数据，缺 9/30、10/15、11/26、11/27、11/30。仅取连续窗口，原研究 9 月 29 日截止线不变。
- 通达信 880588 在本归档内的 2026 年首笔为 6 月 5 日。二、五月不具备板块判定条件。另存[风华高科](https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param=sz000636,day,2026-02-02,2026-06-12,120,)和[沪深 300](https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param=sh000300,day,2026-02-02,2026-06-12,120,)响应为 `$LAB/inputs/cn8-sz000636.json`、`cn8-sh000300.json`。仅核对 85 个交易日的未复权 day 数组指纹，不依赖浮动报价字段。单股示例不可推算板块。创新药两段均使用 880652，9 月保留同期观察。任何输入缺失或版本变化均停止生成。

```sh
python3 -B scripts/radar_narratives.py --inputs "$LAB/inputs" --output "$LAB/coverage-check"
cmp "$LAB/coverage-check/radar-narratives-cn.json" assets/data/radar-narratives-cn.json
python3 -B scripts/verify_narratives.py
python3 -B scripts/verify_prices.py
node --check assets/radar-history.js
```

## L8 独立验证，禁止接入发布

### V1 跨日窗口

[日期错位与正反对照](https://github.com/Yeoninm/Yeoninm.github.io/issues/2#issuecomment-8251649152)。只读核验，保持生产 V1 原样。观察日和滚动期分别取证，跨日相等仅记入 audit。主表写了新日期，或同一数据页稍后改变，都不能证明滚动期已更新。旧快照和失败样本由 Dot 隔离保存。不得把月榜当 20 个交易日，也不得用另一个指数证实同名主题。

```sh
python3 -B scripts/radar_v1_guard.py --previous assets/data/market-radar.json --candidate "$LAB/candidate.json" --evidence "$LAB/board-proof.json" --at "$DECISION_AT"
python3 -B -m unittest discover -s scripts -p test_radar_v1_guard.py
```

证据映射以稳定板块 ID 为键。每个板块包含原 row、id、source、basis=same-board-close、detail_day、chart_end、up、down 和连续 21 个交易日的 bars。每条日线保留 day、close、available_at。fields 下的 r1、breadth、r5、r20 和 flow5 各有 period_start、period_end、available_at、source_revision 和 value。收益从前 N 个收盘起算，广度取当日，净流入按含当天的 5 日计算。流量单位固定为亿元，仅接受已独立核实的同口径合计 verified-total，或已验证可相加且有逐日 net 的 additive。输入须来自可信的独立采集，程序不能从表头推断字段时点，也不能鉴别伪造来源。

按上一版名次分三层，每层用 ID 摘要固定选两项。入榜变化不能替换抽样。再核对全体被评分对象、代表股明细、股票榜单和覆盖率。缺证据、日期冲突或覆盖变化超过 10% 返回 hold 和退出码 2。相同交易日 unchanged。验证成功也仅为 verified-shadow，所有结果 publish=false。生产方尚未提供完整逐字段到达日志，禁止启用部分发布。

### 海外市场独立观察

每类证据单独采集到仓库外未使用的目录。仅美股读取 xlsx 需要 openpyxl。无需账户。失败时保留历史，重试另用新的采集目录。对同一缓存重放时省略 --fetch。命令逐条独立运行，不能因一条失败中断其他市场。

```sh
python3 -B scripts/radar_observations.py --kind us-close --inputs "$LAB/us-$RUN" --state "$LAB/observations" --fetch
python3 -B scripts/radar_observations.py --kind crypto-day --inputs "$LAB/day-$RUN" --state "$LAB/observations" --fetch
python3 -B scripts/radar_observations.py --kind crypto-rolling --inputs "$LAB/rolling-$RUN" --state "$LAB/observations" --fetch
python3 -B -m unittest discover -s scripts -p test_radar_observations.py
```

- 美股按[交易所日历和提前收市安排](https://ir.theice.com/press/news-details/2024/NYSE-Group-Announces-2025-2026-and-2027-Holiday-and-Early-Closings-Calendar/default.aspx)确定最近完整纽约收盘。用 [SPY 公开持仓](https://www.ssga.com/library-content/products/fund-data/etfs/us/holdings-daily-us-en-spy.xlsx)与[11 只行业基金](https://www.ssga.com/us/en/intermediary/capabilities/equities/sector-investing/select-sector-etfs)股票逐项交叉。日期须一致且在含观察日的最近三个交易日内。使用[腾讯行情](https://qt.gtimg.cn/q=usSPY)收盘与昨收，校验时间、最高最低、显示精度及 SPY 日线。仅是标普大盘股截面，不代表全部美股。持仓发布日期与实际抓取分开，不倒填历史成分。
- 加密资产按 [Binance 现货](https://developers.binance.com/docs/binance-spot-api-docs/rest-api/market-data-endpoints)的 USDT 交易对扫描滚动 24 小时。逐币核对开始和结束时间与 BTC 完全相同，窗尾不晚于原始文件落盘，落盘不晚于决策。旧缓存落盘时间仅供排错，复制后的时间不能证明原始到达。错窗只计诊断，固定分类中同窗少于 10 种则 hold-alignment，退出码 2，不落候选。完整 UTC 日单独读取 BTC 与预先列明的 53 个公开资产样本，检查 7 根连续日线，只比较相邻已收盘日。两类均需成交额至少 100 万 USDT、成交至少 100 笔。用 [Gate](https://www.gate.com/docs/developers/apiv4/en/spot/) 现货 BTC 独立核对两个端点，滚动取端点前最后一根已完成分钟线，差异达到 1% 则保留旧记录。10 组研究分类固定在 GROUPS 中，只看已映射样本，未映射的交易对不参与主题判断。未使用账户或自选信息。
- 观察筛选仅供影子试验。每组至少 2 个、覆盖至少 80%，涨跌中位数为正且跑赢同窗基准至少 1 个百分点，至少三分之二成分跑赢基准。仅生成候选和广度等摘要，不生成当前判断。少于阈值或资料空缺均不能推断市场没有主线。无预估寿命、真实提醒或历史召回率结论。未接盘前数据，也不自动更新首屏。后续需更多时点和完整分类检验。
- 每类独立留存 observation/1、period_start、period_end、available_at、source_revision、evidence_digest、覆盖与候选。以采集后核验时间保守记录可用时间。相同时点相同证据不刷新时间，有差异需复核。新窗口只标相邻、缺口或重叠，不能据此确认主线。当前人工判断契约不放宽。原始缓存只存私有目录，远端内容可变，复核需保存对应版本。现阶段不启动海外后台任务，不发送消息。

### L9 影子交接

[实现单](https://github.com/Yeoninm/Yeoninm.github.io/issues/2#issuecomment-8283242354) 与 [G5 v1 假设](https://github.com/Yeoninm/Yeoninm.github.io/issues/4#issuecomment-8283307215)。仅在独立开发分支验证。线上 L8、原 FWD-01、Dot 的报价和实际提醒仍各自独立。展示、事件、采集、正式通知分开验收。

#### 日线与回放

指定仓库外的私有 LAB，使用前文 L3 冻结输入、pandas 和 Python 3.9+。回放目录按实验版本隔离。保留原始输入和 SQLite，禁止将产物、私有回测、名单或缓存提交到仓库。

```sh
python3 -B -m unittest discover -s scripts
for market in CN US CRYPTO
do
  for mode in shadow replay
  do
    python3 -B scripts/radar_replay.py --market "$market" --mode "$mode" --fixture "$LAB/inputs" --out "$LAB/life"
  done
done
python3 -B scripts/radar_preview.py --out "$LAB/life"
```

- 逐市场核对两种模式打印的完整事件摘要。internal-regression.html 只用于工程日志检查，默认折叠测试输入，无产品展示资格，不得复制到发布目录或提供给用户作为预览。冻结测试使用 401 个板块、49 个行业组合、11 种资产，按固定顺序合成组，模拟收盘后 1 秒可见、2 秒判定。前两组缺逐日成交额。用途限于排错。现有观察源的 401 个板块、11 个行业、53 个分类资产与此不同，也不能代表全市场和当时成分。
- 自备独立时点流可将 --fixture 替换为 --frames "$LAB/frames.jsonl" --scope "版本化样本名称"。每行一个交易日，按市场和收盘时钟分库存放。市场为 CN、US、CRYPTO，clock 分别为 close、close、utc-day。session 为交易所本地日或 UTC 日，source_time 等于该期收盘，available_at 为最后一项数据到达，decided_at 为判定。都需含时区，按上述顺序单调，延迟满一天即拒绝。delivered_at 只能空，真实送达需另有通知凭证。交易日历未知时停止。
- data_version、pool_size、prices、turnover、updates 必填。价格和成交额按稳定主体 ID 映射，提供方需先锁定可见口径与交易状态。多源合并提供逐主体 quote_clocks，每项含 source_time 与 available_at。只有全表共用一个收盘时点的批次才可省略。缺成交额用空对象，缺全期行情必须显式附 missing 原因并留空两表。blocked 列出当期封板、停牌等无法模拟成交的主体。报价覆盖不完整时停算同窗基准，不能用剩余样本代替全池。
- updates 为当时已知的产业新增或版本更新，含 id、name、aliases、version、members、evidence、source_time、available_at 和可选 catalyst（support 或 denied）。同一主体不能用多个证券代码凑数。复用同一 ID 的别名与冷却。成分变动重新预热，确认时锁定退出成分和前 20 期成交额中位数最高的三家。原始逐主体价格与成交额保留在日志 raw，event 存指纹和派生值。重读旧记录校验一致，修订冲突整批回滚。重复导入同一批次幂等。原始来源的真实性和当时成员仍需独立取证。
- radar.life/1 保存首次观察、早提醒、确认、增强、分化、撤退预警、明确退出、重启及未满足条件。席位仅影响展示。G4 快慢通道各用 5/20、60/120 期，短窗前一成、两窗超额为正、广度至少六成且不少于五主体。QQ 确认，FFF 单列对照。X1 两票预警，连续两期退出，严重破坏直接退出。缺测清连续计数并保留状态。无成交额或缺领先组时退出无法完整评估。
- radar.replay/1 由已提交日志生成。比较价格加速、扩散与放量同时成立的 E1、去掉放量的 PD、R5 和 G4 首次达标。每市场每日 1/2/3 席，全池与共同可评子集分列，前 5 期冷却。爆发锚只事后计算，前 1–5 期一对一匹配，未走完 t+8 及缺资料单列，锚的五个机会都成熟后才算漏报。未确认与未提前命中分别记录。错误、空席和静默期不删除。
- outcomes 只在引擎之后运行。确认后同一入场对比 X1 与 FFF，保留被挤出波次。按下一可得且未标记受阻的收盘价模拟，缺实际停牌或封板信息只作代理，不能证明实际成交。等权逐日再平衡。单边成本假设 0、10、30 基点，仅扣入场和离场，20 期内退出后持现金。另存 5/10/20 期收益、超额、最大回撤、最大不利变动、峰值回吐、退出后收益、5 期内重启。无法成交或观察不足留空。
- 已看样本不能裁决策略优劣。首个完整时点月起连续 6 个月前推，留至少 21 期隔离并排除未成熟标签。后续由 #4 做同预算逐月配对、误报最不利界、独立盲标及置信界。真实命中率、剩余寿命、改进结论均待验证。

#### A1 历史边界核对

[A1 固定诊断](https://github.com/Yeoninm/Yeoninm.github.io/issues/5#issuecomment-8283624691) 锁定 516d247f 的两份派生文件。以原始代码、第一日和最后一日对账，汇总 635 段中持续至少 20 日、涨幅至少 10%、超额至少 10 个百分点的区间。在开发分支展示全部匹配段，另列同一工业气体板块其他波次和粮食概念。原 16 主题放入折叠的同期观察。报道、行业节点、规则交易日与实际提醒独立。旧筛选只供诊断，不加入 G5。

```sh
python3 -B scripts/radar_audit.py
python3 -B scripts/radar_audit.py --prices "$LAB/audit"
python3 -B scripts/radar_preview.py --out "$LAB/life" --prices "$LAB/audit" --wafer "$LAB/wafer.json"
```

后两条可选，价格缓存与硅片记录可独立省略。无独立缓存不画外部价格曲线。以下缓存以日线列摘要校验，数据更新后保留原版本，不能放宽摘要。

- 使用[腾讯前复权日线](https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param=sh688146,day,2026-03-02,2026-09-30,200,qfq)，同参替换为 sh688549 和 sh000300，依次存为 sh688146.json、sh688549.json、sh000300.json。依据[中船特气问答](https://dataclouds.cninfo.com.cn/shgonggao/investor/2026/20260423/e49327a7ae3b4b1fab617334827c404e.PDF)、[中巨芯披露](https://static.cninfo.com.cn/finalpage/2026-06-09/1225358583.PDF)及[复牌公告](https://static.cninfo.com.cn/finalpage/2026-06-26/1225388710.PDF)分别从披露后交易日取证，双股等权于停牌前后分开，不填价。双股与单股仅作事后对照。9 月业绩会仅为产业节点。
- [中证商业航天资料](https://oss-ch.csindex.com.cn/static/html/csindex/public/uploads/indices/detail/files/zh_CN/932720factsheet.pdf)核对发布日期。[中证 932720](https://www.csindex.com.cn/csindex-home/perf/index-perf?indexCode=932720&startDate=20261026&endDate=20261230)保存为 space-csi.json，[沪深 300](https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param=sh000300,day,2026-10-26,2026-12-30,68,)保存为 space-sh000300.json。不得将发布前回溯值当成当时已有指数，也不能用航空或卫星导航替换商业航天。

#### 半导体硅片涨价

[候选定义及公开出处](https://github.com/Yeoninm/Yeoninm.github.io/issues/4#issuecomment-8283440029)。用 radar_wafer.candidate(available_at, records) 生成独立 CN_SEMI_WAFER_PRICE 更新对象，写入私有观察池，可放到次个可见交易日的 updates。2027 年 1 月 1 日是人工研究登记。三家直接主体为立昂微、西安奕材和沪硅产业。光伏、设备、存储和间接持股不占该组席位。当前契约仅观察。

- contracts、operations、earnings 各为列表，空列表表示暂无可核实指标。每条记录保留 issuer、metric、value、unit、basis、period_start、period_end、revision、url、source_kind、status。事件时间 event_at、披露时间 disclosed_at 与实际到达 available_at 分开。仅知日期时改用 event_on 和 disclosed_on，保守按上海当日结束后可用。实际到达不可倒填。优先交易所与公司披露。
- 长协与 ASP 按尺寸、掺杂和产品分开，谈判、签署和生效分开，生效需 effective_at。产能、利用率、出货、扩张计划不混算。利润只接受单季度扣非归母值，同环比须同口径，累计报表先核实可差分才可入库。媒体预期不作为实际兑现。示例字段见 test_radar_audit.py。

#### 依赖及运行边界

V1 的候选证据增加独立采集的 stock_ids.day、5day、month 和各板块 leader_ids 有序列表。榜单需 kind、ranked_page_size、rows，日榜 from 为空。每行需 code、name、date、source_time、available_at。榜单另有 period、from、provider_rank、ret，代表股需 board_id、r1。缺任一真实证据保留旧值，所有结果仍为 publish=false。旧生产快照不回写这些字段。

盘中设计暂不运行。按[上交所交易规则](https://www.sse.com.cn/lawandrules/sselawsrules2025/stocks/exchange/c/c_20260424_10816482.shtml)扣除午休，按[纽约交易所日历](https://www.nyse.com/markets/hours-calendars)处理时区、休市和提前收市。盘前和正常时段分流。每 60 个开市分钟单独取证，以同进度累计成交额对比前 20 个相同窗口，逐主体按同分钟价格比较。币以固定 UTC 整点和已完成 UTC 日分流，滚动窗只观察。按市场、时段、窗口、版本和产业去重，重叠不得连续确认。现有公开收盘、持仓与现货接口缺少连续盘中到达档案。未验证源权限、节流和可得延迟前不接生产。失败保留最后有效证据，缺口不投票。没有 30–60 分钟实测承诺。

L4 本机仅两小时只读检查。test_radar_offline_plan.py 是离线状态模拟，无执行入口。将来如获单独授权，最小权限方案是本地预审任务 ID、评论 ID、不可变提交和输入摘要白名单。独占锁与持久唯一键同时限制并发，先预留预算和次数再启动单个无网络、无写仓权限的固定测试。版本冲突、预算不足、异常或超时立即停止。人核实提交、测试和 GitHub 真实回执 ID 后才结束，评论内容不得作为命令。未改变已安装的检查器，未调用模型或增加权限。

### RADAR-ACCEPT-01 与 L9-PRODUCT-01

[五项结果与四项交付门槛](https://github.com/Yeoninm/Yeoninm.github.io/issues/1)同时适用。A1 同预算早发现且命中不下降，A2 降低退出回吐并核算错失和成本，A3 独立复核历史，A4 五秒能读懂真实主线及撤退判断，A5 至少三次真实无人值守从发现到通知。前两项优先。每次按条款向 #2 说明 pass、fail 或 blocked，标明真实版本和下一位。工程测试只报 engineering-ready。#5 负责独立抽样，Dot 在 #3 作最终裁定，生产发布另需用户批准。

保持原 market-radar.html 入口。首屏显示最新人工记录，按来源展示阶段、首次记录、爆发、持续期和复核窗口。未单独确认撤退时不推断卖点，复核窗口不当寿命预测。价格、来源与判断时间可展开。实站和开发分支 current 可能不同，验收时必须以同一已记录的主分支 SHA 取三份只读数据副本，并核对线上字节。不得覆盖 Dot 的文件。实际网址截图与本地候选渲染分别标注。

#### 可执行发布检查

Python 3.9+ 及 Node.js 18+。在受信任工程检出中执行，DATA 目录须有三份 radar-current-*.json，SITE 为准备部署的完整 Jekyll 构建目录。检查脚本不会发布，只读数据或构建失败时非零退出。未指定 --site 只能说明数据通过。以下步骤中任一失败必须停在上传之前。

```sh
set -e
python3 -B -m unittest discover -s scripts -p 'test_radar_product.py'
python3 -B scripts/radar_product.py --data "$DATA"
python3 -B scripts/radar_product.py --data "$DATA" --site "$SITE"
```

- Python 验证最新数据及前序记录，Node 直接加载与浏览器相同的 check。正式来源类型只接受 verified 的 manual/1，archive/1 仅限无主题的首个锚点。来源主机白名单见 radar_current.py 和 radar-current.js，GitHub 限本仓库提交和工作单记录。新增证据域需同时验证两处。仅凭主机和字段校验不能证明业务事实，由独立审计逐项查证。拒绝错标为人工的合成主题、测试 ID、伪装域、模拟时钟或额外字段，缓存也须通过同一渲染校验。有效期须晚于实际判定，允许滚动观察提前结束，美股沿用已核收盘数据最长一小时发布宽限。
- 验证最终站点中三个 JSON 的字节和四个浏览器脚本。扫描全部输出，包含未链接页面，拒绝脚本源目录、测试文件、内部日志、模拟回放及本地数据库。工程测试包含被污染的 CLI 非零退出、真实输入成功及隐藏文件误入反例。禁止把整个开发工作区直接作为站点。
- 现状见 [Pages 构建记录](https://github.com/Yeoninm/Yeoninm.github.io/actions/runs/53159553924)。main 使用 GitHub 动态 Pages 流程，现有 scripts/test_market_radar.py 被静态提供。普通检查不会自动拦截直接发布。以下为待批准方案，尚未改权限或生产流程。先从 Jekyll 产物排除 scripts 及所有内部资源。若使用[自定义发布工作流](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site)，无发布权的检查任务须冻结提交和产物、核对三份真实数据及实际构建目录。仅检查成功才能上传同一份产物，部署任务按同一提交和摘要发布。旧直发通道须停用。保留分支发布时需配合[必需检查和受保护分支](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches)，核实不能旁路，另行兼容 Dot 的日常更新。未验证污染提交被实际阻断前 A4 保持未通过。

#### 审计与研究边界

- 使用 python3 -B scripts/radar_audit.py --inputs "$LAB/inputs" 从冻结 tdx.csv 原池重建并比对全部 635 段。商业航天 880548 在 401 个原始板块内。213 个有事件的代码不能表示完整分类。相同日期必须同时满足代码一致和 basis=r5 才能记作规则覆盖。
- panel-2 版在日志冻结本期主体集合摘要，逐窗记录 eligible、expected 和 status。同数量换员、缺资料或预热不足均不输出未标记的交集基准。成交额比较同样要求同组身份。批次可用时间覆盖全部成员和基本面披露到达时点，早于判定。换版本须新建私有日志目录。旧观察终止与再发现规则待 #4 冻结，未据此评判历史提前量。
- 两小时检查器的分支版可识别 RADAR-ACCEPT-01 与 P0 派单，engineering-ready 保持开放。只读轮询不计作 A5 真实信号到达。未自动安装或授权执行。

## L10 真实历史复跑（仅限本地研究）

基准保留 f9ba6a34 的 FWD-01。用原有三个输入文件及 crypto_volume.csv，分别运行 tdx、us、crypto 的 new 和 restart。所有目标目录必须新建在仓库外。原件和明细不提交。只验证旧开发样本，时间不等同于历史数据到达时刻。

```sh
python3 -B scripts/radar_forward.py --inputs "$LAB/inputs" --output "$LAB/cn-baseline" --market tdx --group new
python3 -B scripts/radar_l10_panel.py --inputs "$LAB/inputs" --source "$LAB/L10-20270102/sources" --dest "$LAB/L10-20270102/extension"
python3 -B -m unittest discover -s scripts -p test_radar_l10_panel.py
```

- 来源目录中的 french.zip 为 [Kenneth French 49 行业日收益](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/49_Industry_Portfolios_Daily_CSV.zip) 的 CRSP 202610 版。只读市值加权表。历史数值存在修订，单独全段复跑，禁止把修订差异记为算法增益。原始归档与新文件各自锁定，版本不符先停。
- [Coin Metrics](https://community-api.coinmetrics.io/v4/timeseries/asset-metrics?assets=btc&metrics=PriceUSD,volume_reported_spot_usd_1d&start_time=2026-05-01&end_time=2026-12-31&page_size=1000) 仅将 assets 改为原池小写代码，按每个代码保存为 btc-daily.json 等。按列名排序拼接原始响应核摘要。按 UTC 核对 23 天重叠期、22 个相邻价格收益和成交额，再用原始最后一日作衔接。停更、缺失、重复、翻页或版本变化一律拦截。
- coverage.json 保存起止时间、版本摘要和覆盖。各市场各状态分开统计。alerts.csv 是逐条发信模拟，events.csv 是去重事件。misses.csv 按首个合格窗口当日的冷却和名次标注漏报，归因只针对该日。attribution.csv 将落空提醒按绝对涨幅、超额、同池名次、持续性顺序记首个失败条件。FWD-01 命中不能等同于 G5 爆发前命中。板块、行业组合和单币均是代理，不能当成逐日真实成员。

### L10 板块价格复核

在仓库外保存 [通达信日线归档](https://data.tdx.com.cn/vipdoc/hsjday.zip) ETag `6b375cb8-2151a96b` 的三个字节段。central 取 558049915–558999914，boards1 取 213520262–231100093，boards2 取 231100094–249039136。首尾均含，正文和响应头分别用 .bin 与 .hdr。须同一发布版，校验目录摘要、每个文件名、长度和 CRC。旧版本已更替时须有原归档，否则停止。

```sh
python3 -B scripts/radar_l10_tdx.py --inputs "$LAB/inputs" --source "$LAB/L10-20270102/sources" --out "$LAB/L10-20270102/cn-end-tails"
```

核对历史重叠的每个值和缺口后再延长板块基准。另复核 #5 选出的三个已知案例，按从入选日起连续可比的全池累计收益中位数算相对回撤，连续两期至少 H/2 后次期收盘退出。delta_pp 复核原档案的入选及结束日，proxy_delta_bp_cost 统一改为入选、结束信号次期收盘并按双边成本计算差额。next_r5 只记录下一次原 R5 入选。该诊断没有这些板块的时点成分、领先组与成员成交额，不能代替 X1，也不反推新规则。

### V1 来源日期复核

只读核验旧榜预选的分层样本。将取数主表首屏和六个预定板块明细保存在独立目录，允许另加固定检查对象。运行 `python3 -B scripts/radar_source_dates.py --previous "$OLD" --main "$MAIN_HTML" --details "$PRIVATE"/detail-*.html --at "$CHECKED_AT"`。核对主表日期、详情标题、图表区间、JSON 序列末日与最近 21 个完整交易日，按 canonical 去重。缺项、休市日或伪日期保留旧数据并返回 2。dates-only 只表示日期抽查通过，不能替代全池、滚动收益、流量、个股与到达时点证明，始终 publish=false。脚本不运行网页代码，也不写入网站。
