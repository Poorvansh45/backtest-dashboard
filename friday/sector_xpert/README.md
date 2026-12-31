Sector-Xpert custom sector proxy dataset

sector_series.csv is the full all-cap daily chart source, copied verbatim from data/processed/sector_series.csv. The weighted level column is the main chart. level_ew is its equal-weight alternative. The builder uses snapshot classifications and market-cap inputs, which may incorporate information unavailable historically. These are custom indices, not official Nifty prices.

stock_mapping.csv joins the 200-stock snapshot universe by exact symbol. weekly_ema40.csv takes the weighted level on the source date underlying each backtest week-end benchmark session. The existing session convention adds one day before 2026-07-13 and keeps the later record at overlap. Alignment assumes the same date convention for sector levels; source dates are retained because underlying feeds may differ. EMA uses span 40, adjust=False, blank during warmup. No forward fill beyond coverage.
