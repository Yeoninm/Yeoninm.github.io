### 美国行业组合历史输入

- 采用 [Kenneth R. French Data Library 的 49 个行业组合](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/Data_Library/det_49_ind_port.html)，原始文件署名 © 2026 Eugene F. Fama and Kenneth R. French。复现时使用 [HowardLiYH/RISP 冻结镜像](https://github.com/HowardLiYH/RISP/blob/973fa98ea7cf2446ffdb20d0ae13d946db53809d/data/french/49_Industry_Portfolios_Daily.csv)，Git blob SHA 为 `61f6f6fe963510ebf092b92b515086ed8c967873`，文件头为 202605 CRSP 版。官网会继续更新，将来下载的版本可能不同。
- 组合按每年 6 月底的四位 SIC 代码分类 NYSE、AMEX、NASDAQ 股票，优先采用上一日历年结束的财年 Compustat 分类，缺失时采用当年 6 月 CRSP 分类。7 月至次年 6 月计算收益。
- 取 1990-01-02 至 2026-05-29 两个日频区块，原始百分数除以 100 转为简单收益小数，日期转 ISO。市值加权为 `us.csv`，等权为 `us_equal.csv`。各 9,169 日 × 49 行业，日期严格递增、无重复，两表交易日一致，各 449,281 条收益，无 -99.99、-999 缺失标记。未补值。以美股交易日为单位，节假日不补零。
- 此为固定历史修订版本。可验证行业收益信号的时间因果，无法验证当年可得的逐日数据版本。该研究库有发布延迟，不能充当盘后实时源。行业不等于细分主题，等权与市值加权的差异仅为参与度或规模结构的代理，不能据此还原个股上涨家数。仅用于研究，分发时保留来源和派生统计，按上游许可处理原始数据。
- 转换文件 SHA256 分别为 `e1b1db25732872ba1443950517e2aadef11a1306a5a358026264b94c85575fd6` 与 `84ba715f6d29b7475a91e5b75b3ade1c365071dc3d94c09980a2d0725b7bbb11`。
