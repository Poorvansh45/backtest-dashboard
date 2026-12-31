# Weekly 40 EMA research

The revised Friday-close NIFTY Smallcap 100 and Midcap 100 study is in **friday/**. Run `npm run dev` or open `friday/web/index.html`. See [the revised study guide](friday/README.md). The Streamlit commands below open the earlier research.

## Shared portfolio (default view)

Each scenario gets one INR 12,00,000 account across all market caps. A new stock reserves a full INR 1,20,000 slot. Unspent tranche money and share-rounding cash stay reserved until the exit fills. Realized gains join free cash. Losses can leave too little to open another full slot. The maximum remains ten stocks. At a shared open, exits execute first. Competing orders use the oldest signal then alphabetical symbol. Missed signals expire for that cycle. Returns include the marked value of open holdings.

Run `python portfolio.py --capital 1200000 --slots 10` to update the portfolio using saved weekly signals. New full runs also create it automatically. The latest portfolio folder is named in `portfolio_current.txt` inside the published run. It contains summary.csv, trades.csv, purchases.csv, equity.csv and skipped.csv. The original workbook, PDF and per-stock outputs describe the independent stock study. Choose **My portfolio** for shared-account results. Each scenario is an alternative use of the same starting cash.

## Open the dashboard

Extract the project if you received it as a ZIP. Open PowerShell in the folder containing `dashboard.py`. The included completed run is ready to explore immediately after installation.

```powershell
python -m pip install -r requirements.txt
streamlit run dashboard.py
```

If Streamlit is outside your PATH, use `python -m streamlit run dashboard.py`. Open the local URL printed in the terminal. Ctrl+C stops the server. Tested with Python 3.13.

The overview covers every eligible stock and all three independent scenarios. Choose a market-cap tab, search a symbol, and switch scenarios. The trade table filters by stock or cohort, selected scenario, exit year and outcome. CSV export uses exactly those rows. Full-period metrics retain their four-year scope. Interactive charts support zoom, hover and legend toggles.

## Reproduce or change the run

The dashboard reads saved outputs and never imports the strategy engine. To generate a new run, place your original `Stock_Data.csv` alongside the source files. Its columns are symbol, date, open, high, low, close and volume. The distributable includes all results and the historical classification lookup. The original price file remains in your project folder.

```powershell
python -m unittest -v test_strategy
python backtest.py --capital 100000 --threshold 0.10
python verify_results.py
```

`--input`, `--classifications` and `--output` accept alternate paths. The default dashboard reads `outputs/latest.json`. Each engine run writes to its own directory and publishes that pointer after all exports succeed. Refresh the page after publishing another run. An interrupted run leaves the previous publication available. Repeated runs retain their own output directories.

## Study design

- The testing window ends on the most recent source date and starts four calendar years earlier. The example allocation is INR 100,000 per stock in each independent scenario. Cash stays inside its stock account. Each purchase uses its fixed original budget or remaining cash, whichever is lower. Gains above the original budget remain in cash.
- Every Sunday belongs to the upcoming Monday–Friday week, as requested. Rare Saturday observations stay with the preceding Friday. The source dates remain intact in chart labels and trade histories. No blanket one-day shift is applied. The final partial week contributes to closing valuations. It cannot generate a weekly signal.
- Weekly OHLCV uses the first open, maximum high, minimum low, last close and summed volume among positive-volume records. Short weeks use their last observed close. The 40-week EMA uses a first-close seed, recursive weighting of 2/41, and a minimum of 40 completed warm-up bars before testing.
- All accounts start flat. A fresh close above the EMA following a close at or below it arms the cycle. S1 buys its full budget. S2 waits for a close at least 10% above the current EMA. S3 buys 20% on crossover and 80% on confirmation. Both tranches can qualify on the same close. A close strictly below the EMA exits all shares and cancels the cycle. An order fills only at the next positive-volume source opening price. Quantities are rounded down to whole shares.
- Market caps use AMFI's January–June 2022 classification, the latest half-year ending before the test start. Cohorts stay fixed. The bundled lookup contains exact NSE-symbol matches parsed from the published table. Ambiguous duplicate symbols, malformed entries and unverified renames remain unmatched. Company names reflect the source, which abbreviates some names. [AMFI historical classifications](https://www.amfiindia.com/otherdata/categorisation-of-stocks)
- Eligibility requires a classified equity, valid OHLCV, unique dates, warm-up history, positive-volume data at both endpoints and at least one positive-volume observation in every test week. Gaps on individual dates remain visible in the validation report. Missing-source-date counts compare against all distinct dates in the supplied file within the symbol's span. This is a surviving, historically classifiable cohort. Delistings, late listings and unmatched names affect representativeness.
- The CSV has one OHLC basis. There is no separate adjusted close, unadjusted open, split factor or dividend series. Recorded opens are execution proxies. Historical share quantities, dividend treatment and NSE session labels cannot be independently reconstructed from these columns. No fees, slippage, tax or interest are applied. Stock buy-and-hold uses the identical window, whole shares and supplied price basis. The included ^NSEI series is an index price series with no verified TRI designation. The study omits a NIFTY TRI comparison.

## Reading the metrics

Equity = cash + closing market value. Unrealized P&L = closing market value minus the remaining purchase cost. Total return uses the initial allocation. CAGR uses elapsed calendar days divided by 365.2425. Maximum drawdown is the deepest daily percentage decline from the previous high, including initial capital. Duration is the longest observed number of calendar days below a high. Weekly volatility is the standard deviation of weekly account returns. The annualized Sharpe estimate uses a zero risk-free rate and 52 weeks.

Capital utilization is mean invested purchase cost divided by the initial allocation. Return on average deployed capital divides total P&L by mean invested cost over all observed sessions, including flat periods. Time invested is the fraction of observations with a position. Average idle cash includes realized gains. Win rate counts profitable completed cycles divided by completed cycles. Breakevens belong in the denominator. Stocks without exits have an undefined win rate and are omitted from the mean win rate.

Category and overall summaries average individual stock metrics equally. The best scenario is the one with the highest arithmetic mean total stock return. Average drawdown is the mean of each stock account's own drawdown. The cumulative category curve averages account values after aligning weekly endpoints. Annual returns use the previous year-end equity as the starting balance. Boundary years are partial.

## Output files

| File | Contents |
|---|---|
| backtest_summary.xlsx | Overall results, category cohorts, stock metrics, risk and year-wise returns |
| final_research_report.pdf | Quantitative conclusions, rankings, methodology and limitations |
| data_validation_report.csv | Every input symbol, coverage checks and exclusion reasons |
| trade_log.csv | One row per executed purchase tranche, including open lots |
| completed_trades.csv | One row per closed stock/scenario cycle, weighted entry and realized P&L |
| equity_curve.csv | Daily cash, purchase cost, market value, realized/unrealized P&L and equity |
| stock_metrics.csv, yearly.csv | Full-period stock metrics and calendar-year results |
| weekly.parquet, weekly_equity.parquet | Signal and equity data optimized for dashboard reads |
| charts/ | Offline PNG comparisons and an example stock's annotated trades for each scenario |

`strategy.py` implements candles, orders and metrics. `backtest.py` validates inputs and runs accounts. `reports.py` generates the workbook, charts and PDF. `dashboard.py` displays published results.

#   b a c k t e s t - d a s h b o a r d  
 