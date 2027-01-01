# Generational Opportunity v1.2
纯计算模块。冻结已有 v1 市场 A/B 双闸门、v1.1 独立机会及 v1.2 所有价格研究层级。价格回放和财务证据评分分开，不调整阈值。代码不下载数据、不推送、不交易、不自动发布网页；输出并非投资指令。

## 运行
Python 3.10+，仅标准库：
```sh
python3 -B -m unittest discover -s scripts -p test_generational_opportunity.py
python3 -B scripts/generational_opportunity.py --input /private/path/input.json
# 也可从 stdin 输入 --input -
```
输入和输出私有保存。输出 schema 为 generational-opportunity/1.2（计算层），不是主页的展示数据 schema。需要上游单独执行真实数据取证、版本同步和提醒去重；本程序总是设置 publish=false、notification=false。

## 输入与时间
顶层字段：
- decision_at：判定截止时间，ISO 8601 带明确时区；此前所有可用数据才可参与。可选 previous_decision_at，只标识本轮新到达指标，不能证明状态跨越。
- mode：point_in_time（默认）或 retrospective。后者仅用于历史价格重放；不能冒充当时实际可见、实际成交或发送提醒。
- assets：按 NDX/SPX/SOX/NVDA/GOOGL/MSFT/AMZN/META/AVGO/TSM/159558/BTC/ETH 分开，每个资产有可选 price 和 evidence。
- price：source（数据地址或来源标识）、revision（输入文件摘要或发布版本）、basis 和按日排序的 bars。指数为 price_index，个股 split_adjusted_close，ETF adjusted_etf_close，BTC/ETH fixed_daily_reference。每条 bar 有 date、close；点时模式另需原始 available_at（时间不能早于闭市、不能晚于 decision_at、顺序不能倒置），可提供 closed_at 作为经核验的特殊闭市时间。使用相同供应商与价格口径，禁止混入总回报、资产净值或事后调价口径。股票点时模式必须提供经过独立验证的 calendar（合法交易日列表）；缺失交易日切断周期。回放也可提供该日历；不给日历则执行已冻结 >8 自然天（股票）/>3 自然天（加密）的断点口径。禁止前填、乱序、重复、负价。上游需先剔除交易所假日的异常观测。Crypto 必须统一供应商日值截点，不允许混合瞬时及滚动24h报价。固定日值的显式 closed_at 可为当地日或下一日；须由来源保证一致。原始历史行情修订并非当时可得。
- evidence：每个指标必须是 {asset, value, as_of, available_at, source, revision}，其中 asset 必须与评估资产一致，as_of 为指标数据日期，available_at 为该版本实际可用时点，必须 <= decision_at，且不能早于数据日期。可标 proxy:true；严格V/F与A/B均不使用代理。value 只接受数字、布尔或 null。上游确认来源、财务期间、同供应商固定口径与具体披露；程序不会从链接推断真实性。所有输出证据保留其原始日期，旧快照不得重写为本轮新值。
- overall_evidence：结构同上，asset 固定为 NDX（表示 v1 全球科技研究口径；实际宏观指标来源写在 source）。涉及其它指数的 EPS 代理必须标 proxy:true。严格得分永远不被代理覆盖。
- paper_replay：true 仅允许 retrospective，生成已有 P1、P2、P3、25/25/50、25×4 价格预算分段研究。P3+BAA10Y 研究信用对照没有输入序列时不实现，不影响正式规则。

最小例（演示缺数据，没有真实信号）：
```json
{"decision_at":"2027-01-02T04:00:00+00:00","mode":"point_in_time","assets":{"NDX":{"evidence":{}}},"overall_evidence":{}}
```
初次无前次判定 `baseline_only`；有前次时 `newly_available_metrics` 只标记真实可用时点落在两次判定之间的指标。重复数据留在原日期，即使重新运行也不发新警报。跨越、实际发信、初始状态、旧状态降级须由上游版本化日志对照认定。

## 价格层级
滚动高点含当天，股票252个交易日、加密365同截点日值。NDX/SPX P1 20%、SOX/重点个股/159558 30%、BTC40%、ETH50%；P0-D独立股票早期阈值15%/25%，无加密P0-D。首次跨越每独立周期仅一次；股票回撤低于半阈值连续20日、加密连续30日重置。P0-R/P2分别需要已进入对应周期，股票MA20、距周期低点10交易日，Crypto P2 MA30、距低点14自然日，且仍达到半阈值。P1时冻结高点H，D1/D2为P1阈值+10/+20个百分点，允许同日跳级。P3在P2之后需MA50/MA60以上、20交易日/28自然日未创新低且仍达到半阈值。P4在P2后需MA200以上、相同低点时间条件，不要求继续达到半阈值。每轮各层只一次，同日按一组 events 返回。P2后跌破周期低点标 breach；原规则“明显恶化”没有冻结数字，程序不新增阈值或假装确认失效。价格不自动等于 BUY-R。

paper outcome 使用P1下一可得日收盘作为统一本金1的开始，各触发按下一可得日收盘投入单个机会预算，未触发保留现金；6/12/36月分别以126/252/756交易日或182/365/1095日值窗口代理（从共同起始收盘再走上述周期），末尾或跨段未满输出 null，不前填；MAE为本金相对最不利变化非峰谷回撤。无手续费、利息、分红和真实成交模拟。

## V / F / 风险字段（evidence 的键名）
数字百分数用百分点（如 -20 表示同比 -20%），信用利差用 bp，收益率/PE分位为百分数。可比/审定字段为实际证据确认的布尔值；不以缺项填 false。

- V：ntm_pe、historical_pe_mean、historical_pe_years (5或10)、pe_comparable；或 pe_percentile_10y (0–100)、percentile_comparable。正式门槛PE/历史均值≤0.8或同口径10年分位≤30；P0-V初筛分别≤0.9或≤40且有真实F证据，PE≤0.8且F未知也可研究。均值非分位；valuation_conflict=true 时不确认。恢复到历史均值以上撤销P0-V。个股另一条路径 fcf_yield_pct、local_10y_yield_pct、fcf_yield_same_currency、fcf_sustainable，差≥2个百分点且现金流可持续。
- 个股F：ttm_operating_profit、ttm_fcf、ttm_operating_cash_flow、fcf_margin_improved_two_quarters、quarter_operating_profit_yoy_pct（同比≥-20）；guidance_revision_pct 若已知同比预期/指引下降≥5%就否决。正经营利润、正FCF或正经营现金流且两季FCF率改善。
- 指数/ETF F：actual_eps_yoy_pct、actual_eps_same_basket；或 ntm_eps_4w_change_pct、eps_same_basket_horizon。指数的 mixed_disclosed_weight_pct≥90%、mixed_eps_yoy_pct>0、mixed_same_basket 可支持 BUY-R-P（不是完整实际盈利F；若已知严格F不满足不能升格）。无同资产数据不使用其它指数代理。
- BTC/ETH：mvrv_30d_min≤1；sopr_7d_mean>1；spot_etf_exists=true 时 spot_etf_5d_net_flow>0；ETF确未成立时不套用ETF流量门槛。ETH还需 fee_revenue_30d_change_pct≥0、value_capture_ok=true。ETF/链上缺项不确认。
- 风险：structural_ok、debt_crisis。美股 hy_oas_bp≥450且 hy_oas_20d_change_bp≥50 则禁止BUY-R；风险资料缺失，不能将其当安全。A股ETF local_risk_ok、orders_profit_collection_ok 同资产真实核查。Crypto crypto_risk_ok（杠杆、监管、流动性）。明确恶化统一否决（local_risk_ok=false 或 crypto_risk_ok=false 直接 veto；缺项仍为 unknown）。正式BUY-R需真V+F+风险已核，不要求价格层级。BUY-R-P为近完整指数财报证据的初步研究；P0-V不代表BUY-R。F缺失/价格跌不少，均不能自动交易。P0、P1、P2、BUY-R是否新进入由调用方对比原状态。

## v1 总体评分
- A1 ndx_ath_drawdown_pct 20/30/40=5/10/15。这里是**全历史ATH**，与价格独立周期滚动高点不同，须上游核实完整历史。
- A2 ndx_pe_percentile_10y、ndx_percentile_comparable、ndx_valuation_conflict：≤40=7.5、≤20=15。估值相对均值折价不能用于A2。
- A3 hy_oas_60d_peak_bp：450/600=5/10；A4 vix_20d_peak：30/40=5/10。
- B1 hy_oas_peak_fall_bp：50/100=5/10；信用重新扩张的复核仍由调用方按原规则审定，不添加未经冻结的定量档位。B2 eps_4w_change_pct、eps_previous_4w_change_pct、eps_positive_two_periods、eps_comparable：4周下调较前4周收窄7.5，4周上调且两期确认15。比较固定财务口径。
- B3 ai_gap_narrowed、ai_fcf_stable、ai_fcf_improved、ai_long_term_demand_ok：缺口收窄且 FCF 独立确认改善、长期需求未坍塌才为10；缺口收窄或 FCF 企稳/改善为5（仅企稳绝不等于改善），均不改善0。缺关键证据N/A；未核验改善不计满分。B4 ndx_above_ma20、ndx_no_new_low_10d、ndx_above_ma50、ndx_breadth_50d_delta_20d_pp：MA20上、10日无新低5；MA50上、广度较20个交易日前上升≥10pp为10（两种路径）。B5 real_rate_noncrisis_easing、nfci_noncrisis_easing，其一2.5、两者5、均无0。
- 各50分，缺项不重加权，输出已测分、可测满分、覆盖率和完整上下限。A≥20 L1、A≥30 L2；L3 A≥30/B≥25、A1≥10、A2≥7.5、双方覆盖≥80%、long_term_economics_ok=true。L4 A≥40/B≥35/A2=15且上次有效L4候选相隔至少5个交易日（上游提供经确认的 prior_l4_confirmation_sessions，不可以仅凭任意日期推断）。先前阶段或未来数据不能补足缺项。代理评分另列，不认定正式 L3/L4。

## 复算公开价格（已完成移植校验，不是新的阈值研究）
FRED CSV 可直接从 [NASDAQ100](https://fred.stlouisfed.org/graph/fredgraph.csv?id=NASDAQ100)、[SP500](https://fred.stlouisfed.org/graph/fredgraph.csv?id=SP500)、[NASDAQSOX](https://fred.stlouisfed.org/graph/fredgraph.csv?id=NASDAQSOX)、[CBBTCUSD](https://fred.stlouisfed.org/graph/fredgraph.csv?id=CBBTCUSD)、[CBETHUSD](https://fred.stlouisfed.org/graph/fredgraph.csv?id=CBETHUSD) 获取。下载文件仅私下持有，用 revision 保存 SHA256；过滤非数值和非交易日、NDX已知异常 1998-07-03/2001-01-01/2019-04-19，设置下列起止后用 retrospective。SOX 2008-05–10断点不可跨越。其他财务/宏观公开依据如 [FRED HY OAS](https://fred.stlouisfed.org/series/BAMLH0A0HYM2)、[VIX](https://fred.stlouisfed.org/series/VIXCLS)、[实际利率](https://fred.stlouisfed.org/series/DFII10)、[NFCI](https://fred.stlouisfed.org/series/NFCI)、[Nasdaq指数资料](https://indexes.nasdaq.com/) 和企业原始公告；需另收集具真实公布日、固定篮子及期别的点时记录，不能从当前数据外推历史。

迁移核对（2027-01-02取得，后续可修订；不包含财务回测）：

| 价格系列 | 区间 | 合法日值数 | P1/P2周期数 |
|---|---|---:|---:|
| NDX |1995-02-21–2026-12-31|8018|7/7|
| SPX |2017-01-03–2026-12-30|2512|2/2|
| SOX |2004-09-02–2026-12-31|5491|6/6|
| BTC |2014-12-01–2026-12-31|4379|5/5|
| ETH |2016-05-18–2026-12-31|3877|6/6|

上述26轮均复现既有P1/P2首次日期。NDX早期15%共15轮，最后一轮P0-D 2026-11-19、P0-R 12-17。收盘12/31 27,264.36，252日高31,224.69，回撤12.6833%。原始FRED全CSV SHA256: NDX 1af014d00f974ff75d0b984d7f89f50bf618f15852976480a92ffcfbd3e82ff2；SPX 6686c47da520991157b448878908571ee13990fa20b525d1da696994ec4521b4；SOX a5536719359687786953c5a9c4865750b18d284de99dbf4523fd770108603965；BTC a85d39c5b790d82a75c9a0e111f9342d83f688b53f291df962cea7408869f2e8；ETH d5f023095d0ed4fe1a554dc9084f0d440fbcbd48d9085c0a89af90f23b255d8d。无历史完整点时V/F，不声称BUY-R或A/B已完整回测，不从26轮相关历史推导样本外或实际收益。代码只复现公开价格规则，其他历史条件需独立研究。
