# Friday-close research

For immediate offline use, open friday/web/index.html in your browser. For a local server, run `npm run dev` and open http://127.0.0.1:5173. The server uses Python's standard library. The production data and Plotly are included locally; npm install is unnecessary. Pick an entry rule, click a point on the account chart, then click a stock's timeline marker. Index, symbol and year filters apply to the timeline and ledgers. Trade outcome applies to closed trades. Download either filtered table as CSV.

## Rebuild

Use Python 3.11+ with pandas, numpy, plotly and pandas_market_calendars (the supplied run used 5.4.0). Put the original Stock_Data.csv in the project root, then run `python friday/run.py`. Each run creates a new subfolder of friday/runs, with CSV comparison, orders, trade history, purchase lots, daily account balances, symbol coverage, calendar comparison and duplicate-date audit. The dashboard loads the published JSON independently of Python calculations. Run the checks with `python friday/test_friday.py`.

## Method

Fixed snapshot study, retrospectively applied. Constituent tables sourced from NSE-file lists reproduced at https://www.ansaar.in/equities/indices/nifty-smallcap-100 (27 Nov 2026) and https://www.ansaar.in/equities/indices/nifty-midcap-100 (4 Dec 2026). Retrospective selection introduces survivorship and membership bias. Exact symbols only. Late listings enter the signal universe once they have a valid weekly EMA and prior comparison; missing week-end quotes cannot generate fills. Held shares are valued at the most recent observed positive-volume close when a daily quote is missing.

The supplied NIFTY 50 reference series exhibits a one-calendar-day offset before July 13, 2026. Apply +1 day to those early rows, retaining the later record at the July 13 overlap. This is an inferred feed-level correction, checked against the NSE calendar and independently published index closes around the cutover, not a vendor certification of every symbol. The calendar audit lists dates present in either source. Exceptions include election holidays and special trading sessions. Use the last observed benchmark weekday session in a completed Friday week; a Friday holiday uses the preceding weekday session. Weekend special sessions may update portfolio marks. The last partial week contributes valuations only.

Use first-close seeded 40-week EMA, recursive weight 2/41. A fresh crossover arms a cycle and a strict close below EMA ends it. First threshold close at or above EMA x 1.10 qualifies, including the crossover close. Confirm signals and simulate fills at the same close. Simultaneous orders process exits first, then alphabetically by symbol, initial before add for each name. Unfunded orders expire. S2 can open on confirmation. S3 can add only to an existing purchase. Require full tranche cash before rounding down to whole shares. No fees, slippage, separate dividends, or leverage. Reported OHLC adjustment basis is unverified. A fill at a known official close is a modeling assumption.

Cases 1 through 7 start at INR 12 lakh. S1/S2 cap holdings at ten. S3 shares cash across names without reservation or a position limit. Profits become spendable, so average invested cost divided by original capital can exceed 100%. The total value includes cash and open holdings. Win rate counts closed cycles only; two tranches in the same stock cycle count once.


Independent data check: run `python friday/verify.py` to reconcile the published portfolios to source quotes and purchase lots.

Stock sectors use the sector column in the two constituent sources above, matched by exact NSE symbol. The sector selector filters the holding timeline, trade ledger, allocation history and their CSV exports. Pinned session balances and holdings cover the full account.

## Position sizing cases
Case 1 sizes entries against starting capital. Case 2 sizes full entries at 10% of total portfolio equity (cash plus marked holdings) on the execution close. For S3, each qualifying close sizes its own tranche at 2% or 8% of equity. Positions retain their share quantities until another qualifying order. Cash availability, whole shares and FCFS apply in both cases. Use the Position sizing selector on the dashboard. The compounding subfolder of each new run contains the second case exports.

Case 3 uses the same fixed allocation as Case 1 and removes the ten-stock limit on full entries. There is no borrowing or partial funding of a requested tranche. Realized proceeds can fund additional stocks. The uncapped run folder contains all three entry rules. S3 already had no count limit in Case 1.

Case 4 starts with INR 12 lakh and a fixed INR 50,000 full allocation, with no holdings limit. S3 uses INR 10,000 initially and INR 40,000 at confirmation. All other entry, exit and cash rules carry over. The fixed50k folder contains the ledgers and comparison.

Case 5 uses INR 1,00,000 per full entry without a stock-count limit. S3 buys INR 20,000 initially and INR 80,000 on confirmation from the shared cash pool. Starting capital is INR 12 lakh. The fixed100k folder contains the exported results.

Cases 6 and 7 use fixed stock budgets of INR 1,10,000 and INR 1,30,000, respectively, with no holdings limit. S3 splits these into INR 22,000 + 88,000 and INR 26,000 + 1,04,000. Each account starts with INR 12 lakh and requires sufficient available cash for each order. Exports are in fixed110k and fixed130k.

Case 8A starts at INR 25 lakh with a fixed INR 1 lakh budget per stock and no holdings limit. S3 uses INR 20,000 initially and INR 80,000 on confirmation. Each order requires sufficient available cash. Exports are in fixed100k25L.

Case 8B starts at INR 24 lakh with INR 12 lakh per stock and no holdings limit. S3 buys INR 2.4 lakh initially and INR 9.6 lakh on confirmation, subject to available cash. Exports are in fixed12L24L.
## More strategies

Open More strategies in the sidebar and choose Stock + sector EMA. The stock-only comparison uses the same dates, cash constraints and entry-cycle handling as the sector-filtered portfolio. Select a trade or click the stock and sector charts to inspect a weekly signal. To rebuild after publishing the main backtest, run python friday/sector_strategy.py with the original Stock_Data.csv in the project root and the included sector_xpert inputs in place.

On the Stock + sector EMA page, Allocation case switches between fixed 10% and 5% of the INR 24 lakh starting capital. Both accounts use the same weekly stock and sector entry signals. Run python friday/sector_strategy.py to generate both saved portfolios, then python friday/audit_sector.py and python friday/publish_checks.py to refresh the checks.
Case 3 invests 10% of cash plus the current marked value of open holdings per new stock. The budget is computed once before orders on each session. Exits release cash first and each buy requires the full budget in cash. Open positions retain their share quantities until exit.

## StockScans-only portfolios

Run `python friday/stockscans_backtest.py` from the project root to replay the 10% compounded portfolio from ₹25 lakh, using the fixed StockScans allowlist in `stockscans_46_index_allowlist.txt`. A new run writes to `friday/stockscans/compounding/` and does not replace the fixed ₹1 lakh Case 8A outputs in `friday/stockscans/`. Open `friday/web/stockscans.html` from the local server to view the dashboard and compare both StockScans runs.

The supplied data supports a partial mapped-universe result through 1 December 2026. The dashboard lists the exact allowlist symbols without price data or Sector-Xpert mappings and shows the last sector-history date. Do not interpret this mapped subset as a complete 343-stock result.
