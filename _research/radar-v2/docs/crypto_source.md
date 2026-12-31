# 加密货币历史面板

**样本与处理**　2022-01-01 至 2026-05-23，1,604 个连续自然日 × 11 币，17,644 个有效日收益。以 [CoinMarketCap 2021-12-31 的市值前 20 快照](https://coinmarketcap.com/historical/20211231/) 为起点，剔除 USDT、USDC、BUSD 和与 BTC 重复的 WBTC。其余 16 个候选中，SOL、LUNA、AVAX、SHIB、MATIC 在本次归档中没有 PriceUSD 列，实际覆盖 11/16（68.75%）。未用事后涨幅挑选。排除了包括 LUNA 在内的失败标的，且没有纳入新发行资产，因此存在覆盖与存续偏差。该实验只能说明该固定币池的强弱轮动，无法估计全市场或细分叙事的捕获率。

**行情来源**　[Coin Metrics Community CSV 归档](https://github.com/coinmetrics/data)，路径 csv/币种小写.csv，遵循 [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/)。本次对原始数据进行了裁剪、收益转换和宽表拼接，仅限非商业研究。各文件版本见下表。归档可能包含后续修订，未取得每日首次发布版本。

- crypto.csv 每行对应源数据的一个自然日，按日终后可用处理。日简单收益 = 当日 PriceUSD / 前日 PriceUSD − 1，0.01 表示 1%。起算基准是 2021-12-31。未填充缺失值，未把 2026-05-24 只有参考价的行当成完整交易日。信号需在该日结束且数据实际抵达后才可使用。
- crypto_volume.csv 同期同列的 volume_reported_spot_usd_1d，单位美元。该值来自多交易场所报告，不直接代表净流入或可执行深度。不能用此估计永续合约的资金费率、基差、交易成本或实际成交回报。
- 已核对日历、列数、缺失值与正价。日简单收益区间为 −26.52% 至 +72.70%。

| 币种 | Coin Metrics Git blob SHA |
|---|---|
| BTC | 5e50f336d268e1f3a38e9885b5aaef36de529700 |
| ETH | d8e4f389b37626f432a923805e5cc5fa2ad5490b |
| BNB | 5fffb1443017de390fcaeaa84adcf60ad5537f2d |
| ADA | e130c84706e3e5a4b3b321451a12e08d601545f0 |
| XRP | ff631cbb32ee5700f0c54101f471309689ea977d |
| DOT | 1ec005ca4aa13df05dc99d90dbdd12378bc68d74 |
| DOGE | fad7d9b69ae2022a41ed41ffd1c4a212a447eb72 |
| CRO | 31bb5d662445c824d6d297fd0da4e3937f5dba58 |
| UNI | 793af855e2ef44cab441c13140d8c250ce3f6f28 |
| ALGO | cdcde9c656997556fd5630a64d3f9756599c7dae |
| LTC | 0b4a6a71889fdb16791afc82709c5a84114c7261 |

宽表 SHA-256 校验值

- crypto.csv `5283b1d0fd1d22e3a90841da3c03cefbad3e1ed2857b0f3d77a76a1c2ea0f44a`
- crypto_volume.csv `51242d408362aa391c68c46795bebaa38d40dad00a4606aa9475e2fbb1760160`

