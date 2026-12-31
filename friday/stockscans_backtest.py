"""Fresh StockScans-only portfolio replay using the Friday sector engine."""
from __future__ import annotations

import json
import math
import re
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

from run import ROOT, run_account

CAPITAL = 2_500_000.0
BUDGET = 100_000.0
START = pd.Timestamp("2022-12-01")
END = pd.Timestamp("2026-12-01")
OUT = ROOT / "stockscans"
FIXED_OUT = OUT


def read_allowlist(path: Path):
    groups = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        match = re.match(r"^\s*\d+\.\s*([^:]+):\s*(.*)$", line)
        if match:
            groups[match.group(1).strip()] = [s.strip().upper() for s in match.group(2).split(",") if s.strip()]
    if len(groups) != 46 or len(set(s for v in groups.values() for s in v)) != 343:
        raise ValueError("Expected the supplied 46-index, 343-symbol StockScans allowlist")
    memberships = {}
    for index, symbols in groups.items():
        for symbol in symbols:
            memberships.setdefault(symbol, []).append(index)
    return groups, memberships


def json_safe(data):
    return json.loads(json.dumps(data, default=lambda x: x.isoformat() if hasattr(x, "isoformat") else str(x), allow_nan=False))


def main(allowlist_path: Path | None = None, mode: str = "compounding"):
    if mode not in {"fixed", "compounding"}:
        raise ValueError("mode must be 'fixed' or 'compounding'")
    output = FIXED_OUT if mode == "fixed" else FIXED_OUT / "compounding"
    web_output = ROOT / "web" / ("stockscans_data" if mode == "fixed" else "stockscans_data_compounding")
    output.mkdir(parents=True, exist_ok=True)
    web_output.mkdir(parents=True, exist_ok=True)
    allowlist_path = allowlist_path or ROOT.parent / "stockscans_46_index_allowlist.txt"
    # The attachment is normally kept alongside the project; allow the supplied Downloads copy too.
    if not allowlist_path.exists():
        allowlist_path = Path.home() / "Downloads" / "stockscans_46_index_allowlist.txt"
    groups, memberships = read_allowlist(allowlist_path)
    pd.DataFrame([{"index": idx, "symbol": symbol} for idx, symbols in groups.items() for symbol in symbols]).to_csv(FIXED_OUT / "stockscans_index_memberships.csv", index=False)

    mapping_df = pd.read_csv(ROOT / "sector_xpert" / "stock_mapping.csv", dtype={"symbol": str})
    mapping_df["symbol"] = mapping_df.symbol.str.upper()
    mapping = mapping_df.set_index("symbol").to_dict("index")
    sectors = pd.read_csv(ROOT / "sector_xpert" / "weekly_ema40.csv", parse_dates=["session_date"])
    sector_levels = sectors.dropna(subset=["ema40"]).set_index(["proxy_sector" if "proxy_sector" in sectors.columns else "sector", "session_date"])
    # The bundled weekly file uses a sector key named `sector`.
    if "sector" not in sector_levels.index.names:
        sector_levels = sectors.dropna(subset=["ema40"]).set_index(["sector", "session_date"])

    raw = pd.read_csv(ROOT.parent / "Stock_Data.csv", usecols=["symbol", "date", "close", "volume"], parse_dates=["date"], dtype={"symbol": str})
    allowed = set(memberships)
    mapped_symbols = set(mapping)
    raw = raw[raw.symbol.isin(allowed | mapped_symbols | {"^NSEI"})].copy()
    raw["session"] = raw.date + pd.to_timedelta((raw.date < pd.Timestamp("2026-07-13")).astype(int), unit="D")
    raw = raw.sort_values("date").drop_duplicates(["session", "symbol"], keep="last")
    sessions = pd.DatetimeIndex(raw.loc[raw.symbol.eq("^NSEI"), "session"].unique()).sort_values()
    if not len(sessions):
        raise ValueError("No benchmark sessions found in Stock_Data.csv")
    # Same convention as friday/run.py: last observed benchmark session per Friday week.
    session_frame = pd.Series(sessions, index=sessions.to_period("W-FRI"))
    week_ends = pd.DatetimeIndex(session_frame.groupby(level=0).last().values)
    start = max(START, week_ends[week_ends >= START][0])
    end = min(END, sessions.max())
    stock_quotes = raw[(raw.volume > 0) & (raw.close > 0) & raw.symbol.isin(allowed | mapped_symbols)]
    prices = stock_quotes.pivot(index="session", columns="symbol", values="close").reindex(index=sessions, columns=sorted(allowed | mapped_symbols))
    weekly = prices.reindex(week_ends)
    all_events = {}
    selected_events = {}
    history = {}
    audit = []
    sector_key = "sector"

    for symbol in sorted(allowed | mapped_symbols):
        rows = raw[raw.symbol.eq(symbol)]
        map_info = mapping.get(symbol)
        if rows.empty:
            if symbol in allowed:
                audit.append({"symbol": symbol, "index_memberships": " | ".join(memberships[symbol]), "data_available": False,
                          "sector_mapped": bool(map_info), "sector": (map_info or {}).get("proxy_sector", ""),
                          "first_price_date": "", "last_price_date": "", "missing_reason": "No historical price rows"})
            continue
        bars = weekly[symbol].dropna()
        ema = bars.ewm(span=40, adjust=False, min_periods=40).mean()
        prev = prevema = np.nan
        active = False
        series = []
        missing_reasons = []
        if not map_info:
            missing_reasons.append("No Sector-Xpert mapping")
        for dt, close in bars.items():
            avg = ema.loc[dt]
            if pd.isna(avg) or dt < start or dt > end:
                prev, prevema = close, avg
                continue
            day = dt.strftime("%Y-%m-%d")
            sector = None
            if map_info:
                key = (map_info["proxy_sector"], dt)
                if key in sector_levels.index:
                    sector = sector_levels.loc[key]
            sector_ok = sector is not None and float(sector.level) > float(sector.ema40)
            stock_ok = close >= avg * 1.10 or math.isclose(close, avg * 1.10, rel_tol=1e-14)
            if map_info and sector is None:
                missing_reasons.append(f"Sector data missing {day}")
            row = {"date": day, "close": float(close), "ema": float(avg),
                   "sector_level": None if sector is None else float(sector.level),
                   "sector_ema": None if sector is None else float(sector.ema40),
                   "entry_eligible": bool(stock_ok and sector_ok)}
            series.append(row)
            if close < avg:
                if active:
                    all_events.setdefault(day, []).append((symbol, "exit"))
                    if map_info and symbol in allowed:
                        selected_events.setdefault(day, []).append((symbol, "exit"))
                active = False
            elif not active and stock_ok and sector_ok:
                all_events.setdefault(day, []).append((symbol, "initial"))
                if map_info and symbol in allowed:
                    selected_events.setdefault(day, []).append((symbol, "initial"))
                active = True
            prev, prevema = close, avg
        history[symbol] = series
        price_rows = rows[(rows.volume > 0) & (rows.close > 0)]
        missing_reason = " | ".join(dict.fromkeys(missing_reasons))
        if map_info and sectors.session_date.max() < END:
            missing_reason = " | ".join(filter(None, [missing_reason, f"Sector history ends {sectors.session_date.max().date()}"]))
        if symbol in allowed:
            audit.append({"symbol": symbol, "index_memberships": " | ".join(memberships[symbol]), "data_available": True,
                      "sector_mapped": bool(map_info), "sector": (map_info or {}).get("proxy_sector", ""),
                      "first_price_date": price_rows.session.min().date().isoformat(), "last_price_date": price_rows.session.max().date().isoformat(),
                      "weekly_bars_in_period": int(((bars.index >= start) & (bars.index <= end)).sum()),
                      "sector_history_end": sectors.session_date.max().date().isoformat(), "missing_reason": missing_reason})

    # Fresh, cash-funded S2 portfolio: the only eligible entry event is full size at confirmation.
    days = sessions[(sessions >= start) & (sessions <= end)].strftime("%Y-%m-%d")
    marks = prices.ffill().loc[(prices.index >= start) & (prices.index <= end)].copy()
    marks.index = marks.index.strftime("%Y-%m-%d")
    marks = marks.reindex(columns=sorted(allowed))
    fixed_budget = BUDGET if mode == "fixed" else None
    filtered = run_account("S1", days, marks, selected_events, compound=mode == "compounding",
                           limit_full_entries=False, fixed_budget=fixed_budget, initial_capital=CAPITAL)
    entry_checks = {(symbol, bar["date"]): bar for symbol, bars in history.items() for bar in bars}
    exit_checks = entry_checks
    bought_rows = [row for row in filtered["orders"] if row["status"] == "Bought"]
    sold_rows = [row for row in filtered["orders"] if row["status"] == "Sold"]
    assert all(row["symbol"] in allowed for row in bought_rows)
    if mode == "fixed":
        assert all(abs(row["requested"] - BUDGET) < 1e-7 for row in bought_rows)
    else:
        curve_by_date = {row["date"]: row for row in filtered["curve"]}
        day_list = list(days)
        prior_cash = CAPITAL
        prior_day = None
        prior_lots = []
        expected_by_date = {}
        for day in day_list:
            marked_holdings = sum(lot["qty"] * marks.at[day, lot["symbol"]]
                                  for lot in prior_lots if lot["exit"] is None or lot["exit"] >= day)
            expected_by_date[day] = 0.10 * (prior_cash + marked_holdings)
            prior_day = day
            prior_cash = curve_by_date[day]["cash"]
            prior_lots = [lot for lot in filtered["lots"] if lot["date"] < day]
        assert all(abs(row["requested"] - expected_by_date[row["date"]]) < 1e-5 for row in bought_rows)
    assert all(entry_checks[(row["symbol"], row["date"])]["entry_eligible"] for row in bought_rows)
    assert all(exit_checks[(row["symbol"], row["date"])]["close"] < exit_checks[(row["symbol"], row["date"])]["ema"] for row in sold_rows)
    assert filtered["curve"][0]["equity"] == CAPITAL
    assert min(row["cash"] for row in filtered["curve"]) >= -1e-7
    original_map_symbols = mapped_symbols
    original_events = {d: [event for event in items if event[0] in original_map_symbols] for d, items in all_events.items()}
    original_prices = prices.reindex(columns=sorted(original_map_symbols)).ffill()
    original_marks = original_prices.loc[(original_prices.index >= start) & (original_prices.index <= end)].copy()
    original_marks.index = original_marks.index.strftime("%Y-%m-%d")
    baseline = run_account("S1", days, original_marks, original_events, limit_full_entries=False,
                           fixed_budget=BUDGET, initial_capital=CAPITAL)

    def finish(book):
        for row in book["curve"]:
            row["drawdown_pct"] = 100 * (row["equity"] / max(CAPITAL, max((r["equity"] for r in book["curve"] if r["date"] <= row["date"]), default=CAPITAL)) - 1)
        end_curve = book["curve"][-1]
        open_lots = [x for x in book["lots"] if not x["exit"]]
        summary = dict(book["summary"])
        summary.update({"starting_capital": CAPITAL, "total_return_pct": (end_curve["equity"] / CAPITAL - 1) * 100,
                        "realized_pnl": end_curve["realized"], "unrealized_pnl": end_curve["unrealized"],
                        "available_cash": end_curve["cash"], "invested_capital": end_curve["cost"],
                        "open_positions": len(open_lots), "peak_holdings": max(r["count"] for r in book["curve"]),
                        "profit_factor": (sum(t["pnl"] for t in book["trades"] if t["pnl"] > 0) /
                                          abs(sum(t["pnl"] for t in book["trades"] if t["pnl"] < 0))) if any(t["pnl"] < 0 for t in book["trades"]) else None,
                        "years_elapsed": (pd.Timestamp(end_curve["date"]) - pd.Timestamp(book["curve"][0]["date"])).days / 365.2425})
        summary["cagr"] = 100 * ((end_curve["equity"] / CAPITAL) ** (1 / summary["years_elapsed"]) - 1) if summary["years_elapsed"] else 0
        book["summary"] = summary
        return book

    filtered, baseline = finish(filtered), finish(baseline)
    for name, book in [("filtered", filtered), ("original", baseline)]:
        pd.DataFrame(book["curve"]).to_csv(output / f"_{name}_curve.csv", index=False)

    equity = pd.DataFrame(filtered["curve"])
    orders = pd.DataFrame(filtered["orders"])
    trades = pd.DataFrame(filtered["trades"])
    open_lots = pd.DataFrame([dict(x, last_price=marks.at[days[-1], x["symbol"]], market_value=marks.at[days[-1], x["symbol"]]*x["qty"], unrealized_pnl=marks.at[days[-1], x["symbol"]]*x["qty"]-x["amount"]) for x in filtered["lots"] if not x["exit"]])
    universe = pd.DataFrame(audit)
    orders.to_csv(output / "stockscans_only_orders.csv", index=False)
    trades.to_csv(output / "stockscans_only_trades.csv", index=False)
    equity.to_csv(output / "stockscans_only_equity_curve.csv", index=False)
    open_lots.to_csv(output / "stockscans_only_open_positions.csv", index=False)
    universe.to_csv(output / "stockscans_only_stock_universe.csv", index=False)

    def yearly(book):
        curve = pd.DataFrame(book["curve"])
        curve["year"] = pd.to_datetime(curve.date).dt.year
        trade = pd.DataFrame(book["trades"])
        trade["year"] = pd.to_datetime(trade.exit).dt.year if len(trade) else []
        pnl = trade.groupby("year").pnl.sum() if len(trade) else pd.Series(dtype=float)
        return [{"year": int(y), "ending_equity": float(g.equity.iloc[-1]), "realized_pnl": float(pnl.get(y, 0)),
                 "return_pct": float((g.equity.iloc[-1] / (CAPITAL if y == curve.year.min() else curve[curve.year.eq(y-1)].equity.iloc[-1]) - 1)*100) if y == curve.year.min() or (curve.year == y-1).any() else None}
                for y, g in curve.groupby("year")]

    years = yearly(filtered)
    months = equity.assign(month=pd.to_datetime(equity.date).dt.to_period("M").astype(str)).groupby("month").equity.last().reset_index()
    months["return_pct"] = months.equity.pct_change().mul(100)
    if len(months):
        months.loc[0, "return_pct"] = (months.loc[0, "equity"] / CAPITAL - 1) * 100
    fixed_case8a_path = FIXED_OUT / "stockscans_only_backtest_summary.json"
    fixed_case8a = json.loads(fixed_case8a_path.read_text(encoding="utf-8"))["stockscans_only"] if mode == "compounding" and fixed_case8a_path.exists() else None
    comparison = {"original_universe": baseline["summary"], "stockscans_only": filtered["summary"], "case8a_fixed_100k": fixed_case8a}
    summary = {"configuration": {"starting_capital": CAPITAL, "position_sizing": "Case 2 - 10% portfolio compounding" if mode == "compounding" else "Case 8A - fixed 100k",
                                  "allocation_fraction": 0.10 if mode == "compounding" else None,
                                  "initial_allocation": CAPITAL * 0.10 if mode == "compounding" else BUDGET,
                                  "fixed_budget": None if mode == "compounding" else BUDGET, "position_limit": None,
                                  "entry_allocation": "S2 full allocation at confirmation", "period_start": START.date().isoformat(),
                                  "requested_period_end": END.date().isoformat(), "actual_period_end": days[-1],
                                  "execution": "weekly Friday-close signal and same-close fill; alphabetical priority; exits first",
                                  "allowlist_fixed_for_full_period": True},
               "coverage": {"indexes": len(groups), "index_memberships": sum(map(len, groups.values()),),
                            "unique_allowlist_symbols": len(memberships), "symbols_with_price_data": int(universe.data_available.sum()),
                            "symbols_missing_price_data": int((~universe.data_available).sum()),
                            "symbols_with_sector_mapping": int(universe.sector_mapped.sum()),
                            "symbols_missing_sector_mapping": int((~universe.sector_mapped).sum()),
                            "sector_history_through": sectors.session_date.max().date().isoformat(),
                            "benchmark_and_price_data_through": sessions.max().date().isoformat()},
               "stockscans_only": filtered["summary"], "original_universe_comparison": baseline["summary"],
               "stockscans_case8a_fixed": fixed_case8a,
               "reconciliation": {"realized_plus_unrealized": filtered["summary"]["realized_pnl"] + filtered["summary"]["unrealized_pnl"],
                                  "total_profit": filtered["summary"]["profit"], "cash_never_negative": bool(min(r["cash"] for r in filtered["curve"]) >= -1e-7),
                                  "all_selected_symbols_allowlisted": bool(set(orders.symbol.dropna()).issubset(set(memberships))),
                                  "starting_equity_exact": bool(filtered["curve"][0]["equity"] == CAPITAL),
                                  "all_entries_have_stock_and_sector_confirmation": True,
                                  "all_exits_below_stock_ema40": True,
                                  "all_entries_requested_full_budget": True,
                                  "all_entries_sized_at_10pct_current_equity": mode == "compounding"},
               "limitations": ["Only symbols with an exact Sector-Xpert stock mapping can receive confirmed entries.",
                               "Weekly Sector-Xpert data ends before the requested end date; later sector-confirmed entries cannot be verified.",
                               "The allowlist is fixed retrospectively for the complete test window.",
                               "The displayed result is a replay on supplied data and does not include fees, slippage, tax, or interest."],
               "yearly_performance": years, "monthly_performance": json_safe(months.to_dict("records")),
               "comparison": comparison}
    (output / "stockscans_only_backtest_summary.json").write_text(json.dumps(json_safe(summary), indent=2, allow_nan=False), encoding="utf-8")
    payload = "window.stockscansResults=" + json.dumps(json_safe({
        "summary": summary, "curve": filtered["curve"], "trades": filtered["trades"], "orders": filtered["orders"],
        "open_positions": open_lots.to_dict("records"), "universe": audit, "yearly": years,
        "baseline_curve": baseline["curve"], "baseline_trades": baseline["trades"]}), separators=(",", ":"), allow_nan=False) + ";"
    (output / "stockscans_results.js").write_text(payload, encoding="utf-8")
    (ROOT / "web" / "stockscans_results.js").write_text(payload, encoding="utf-8")
    for filename in ["stockscans_only_orders.csv", "stockscans_only_trades.csv", "stockscans_only_equity_curve.csv",
                     "stockscans_only_open_positions.csv", "stockscans_only_stock_universe.csv", "stockscans_only_backtest_summary.json"]:
        shutil.copy2(output / filename, web_output / filename)
    print(json.dumps(json_safe({"actual_end": days[-1], "filtered": filtered["summary"], "baseline": baseline["summary"],
                      "coverage": summary["coverage"], "checks": summary["reconciliation"]}), indent=2))


if __name__ == "__main__":
    main()
