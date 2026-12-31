# 让旧加密跟踪器继续工作

旧程序只需向本地目录导出 CSV 或 JSON。接入器只读这些文件，不联网，无需密钥。未取得用户旧程序的实际接口，以下是可运行的兼容约定，已用测试夹具接通回测引擎。不要提交私有导出、个人仓位或凭证。

## 方式一　原始日线

在项目根目录执行，适用于 macOS、Linux 和 WSL。安装项目依赖后使用 Python 3.10 或更新版本。每行一条已收盘的 UTC 日线。列顺序不影响结果。

```csv
date,symbol,close,volume_usd,closed
2026-12-29,BTC,90000,1200000000,true
2026-12-29,ETH,3000,450000000,true
```

上面是虚构的字段示例，实际输入要覆盖至少 52 个完整连续自然日和两个标的。用于主线研究时宜保留至少 10 个标的和一年历史。日线应为同一标的集合的可比美元现货收盘价和美元成交额。不要用成交币数、滚动 24 小时量、合约持仓量或资金费率替代。接入器不能自动识别字段单位、漏掉整个币种、交易对重复敞口或事后挑选的幸存币池。

```bash
python -m engine.bridge private/legacy.csv --mode bars --out private/bridge &&
python -m engine.radar --root "$(python -c 'from pathlib import Path; print(Path("private/bridge/current").resolve())')" --out results/local crypto
```

如果旧程序导出自定义列名，可显式映射。以下示例直接读取程序输出的不可变版本路径。

```bash
python -m engine.bridge private/legacy.json --mode bars --out private/bridge \
  --rows-key data.candles --date-col open_time --symbol-col pair \
  --close-col last --volume-col quote_usd --closed-col is_closed \
  > private/receipt.json &&
snapshot=$(python -c "import json; print(json.load(open('private/receipt.json'))['root'])") &&
python -m engine.radar --root "$snapshot" --out results/local crypto
```

第一天收盘作基准。输出 crypto.csv 存日简单收益，0.01 表示 1%，crypto_volume.csv 存同日美元成交额。日期和币种次序一致。引擎以 2024-01-01 为最早评估日，需至少 25 个预热收益日、20 个评估日和 6 个尾部观测日。固定篮子研究须单独记录选币规则和起点，不能把结果外推给全部上架或退市币。

## 方式二　只有排行

支持 CSV、JSON 数组、含 rows、data、items、rankings 的对象。更深一层可用 --rows-key data.items。每行的 date 优先，JSON 顶层 date 可作默认日期。排行模式只接收同一天的记录。默认 rank 为正整数。只有分数时指定 --score-col，按分数降序排列，同分按币种名称排序。

```json
{"date":"2026-12-30","rankings":[{"ticker":"BTC","strength":82},{"ticker":"ETH","strength":75}]}
```

```bash
python -m engine.bridge private/leaders.json --out private/bridge-watch \
  --mode rank --symbol-col ticker --score-col strength
```

输出 current/watch.json，含 schema、mode、through、scoreable=false 和 items。网站可将它显示为“外部排行 · 仅观察”。保留历史快照以积累未来可检验证据。没有完整价格路径时禁止补造收益、合并回测或计算胜率。自动模式发现 close 列会按日线校验，缺成交额时报错。如果旧排行同时包含当前报价，请明确选用 --mode rank。

## 日期、失败与批处理

- date 为 YYYY-MM-DD，或含时区的 ISO 时间、10 位秒或 13 位毫秒时间戳。转为 UTC 后须落在 00:00:00 或 23:59:59。零点表示本日开盘标签。把次日零点作为收盘时间的旧程序应先转成前一日日期。默认要求导出中的最大日期对应最近完整 UTC 日。北京时间 08:00 后可采集前一日数据，先等待上游确认收盘。
- closed 可选，有该列则必须全部为 true、1 或 yes。其他列名需配置 --closed-col。没有收盘标志时仅能依据日期判定。历史重放可加 --as-of 2026-12-31T00:10:00Z，结果标注 historical_replay=true，写入独立目录。生产监控不要传此参数。
- 无效字段、重复键、日线缺口、成分不齐、非正价格或成交额、数据陈旧、未收盘、日期回退均拒绝发布。不要补零或回填未来价格。程序取得写锁，在 versions 下完成整个版本，再原子切换 current 符号链接。失败时旧版保留。历史版本暂不自动清理。
- 任务只在退出码为 0 且 manifest.json 日期合格后读取该批次。失败时记录数据异常、停止新信号，不能把旧版继续当作今日数据。并发任务请用回执 root 固定一次读取的两份宽表。建议把日线和外部排行放在两个目录。
- 日线输入和排行只代表旧程序的导出。接入器不订阅交易所、不创建定时任务、不执行交易。运行 python -m unittest discover -s tests 可验证跨时区、拒绝坏数据、回滚保护、排行隔离和端到端回测。
