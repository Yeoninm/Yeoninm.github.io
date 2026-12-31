# Market Radar — development and daily refresh
The personal homepage links to `market-radar.html`, which reads the last verified closing snapshot from `assets/data/market-radar.json`.

- Development (local Codex): change `scripts/market_radar.py`, `scripts/test_market_radar.py` and `market-radar.html`; run tests and review the schema. Do not check in local raw HTML, credentials, or holdings. Use a separate branch for substantial changes and update the daily task only if the schema or cadence changes.
- Scheduled Dot: obtain the latest files from the repository, run the tests and refresh script using the last published JSON. Write **only** the snapshot file, with the current blob SHA; on a conflict fetch again, verify dates and rerun. Never overwrite newer or unvalidated data. No changes to homepage or logic during daily refresh.
- Install `lxml` in the development environment if not already available. Python 3.9+.
- Tests (from repository root): `python -m unittest discover -s scripts -p test_market_radar.py`.
- Refresh after close: `python scripts/market_radar.py --expected-date YYYY-MM-DD` (Shanghai trading date). The script refuses mixed dates, incomplete page ranks, excessive ambiguous IDs, inadequate scoring coverage, unsorted stock lists and non-close stock quotes. Network/access errors preserve the previous file.
- Source window caveat: board vendor labels 1/5/20-day metrics; historical series can omit trading sessions. They are **screening proxies**, not verified strictly identical trading-day windows. The individual-stock source supplies dated start/end. The public JSON stores limited computed rankings and derived ranks, not all raw data.
- New-start rules and weights are documented on the page; treat observations as a research shortlist, never orders or trade recommendations. Compare out-of-sample opportunity capture (first appearance date, 5/10/20-session returns, drawdown, transaction costs, false positives) before declaring a validated signal.
- No API key or login is needed for the current public sources. Respect source access controls; if blocked, retain the previous dated snapshot. Do not assume publication rights to paid or private vendor data.
