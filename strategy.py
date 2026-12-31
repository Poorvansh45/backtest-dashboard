"""Weekly signals and independent, fixed-budget, long-only stock accounts."""
import math
import numpy as np
import pandas as pd

TRADE = "symbol category scenario cycle tranche entry_signal entry_date entry_price quantity investment exit_signal exit_date exit_price pnl return_pct holding_days".split()
CURVE = "date symbol scenario cash market_value cost realized unrealized equity".split()

def candles(d, period=40):
    w = d.resample("W-SAT").agg(dict(open="first", high="max", low="min", close="last", volume="sum", session="last")).dropna()
    w["ema"] = w.close.ewm(span=period, adjust=False, min_periods=period).mean()
    above = w.close > w.ema
    w["bull"] = above & (w.close.shift() <= w.ema.shift())
    w["bear"] = (w.close < w.ema) & (w.close.shift() >= w.ema.shift())
    return w

def simulate(d, w, symbol, category, scenario, capital, threshold=.1):
    signals = {row.session: row for row in w.itertuples()}
    cash, realized, cost, qty = capital, 0., 0., 0
    cycle, armed, added = 0, False, False
    pending, lots, ledger, curve = [], [], [], []
    for day, row in zip(d.index, d.itertuples()):
        for signal, tranche, fraction in pending:
            if tranche == "exit":
                for lot in lots:
                    profit = lot["quantity"] * row.open - lot["investment"]
                    lot.update(exit_signal=signal, exit_date=day, exit_price=row.open, pnl=profit,
                               return_pct=100*profit/lot["investment"], holding_days=(day-lot["entry_date"]).days)
                realized += qty * row.open - cost
                cash += qty * row.open
                cost, qty, lots = 0., 0, []
            else:
                n = math.floor(min(cash, capital*fraction) / row.open)
                if n:
                    paid = n * row.open
                    lot = dict(symbol=symbol, category=category, scenario=scenario, cycle=cycle, tranche=tranche,
                               entry_signal=signal, entry_date=day, entry_price=row.open, quantity=n, investment=paid)
                    lots.append(lot)
                    ledger.append(lot)
                    cash -= paid
                    qty += n
                    cost += paid
        pending = []
        market = qty * row.close
        equity = cash + market
        if cash < -1e-7 or qty < 0 or not math.isclose(equity, capital+realized+market-cost, abs_tol=1e-6):
            raise ArithmeticError(f"Account reconciliation failed: {symbol} {day}")
        curve.append((day,symbol,scenario,cash,market,cost,realized,market-cost,equity))
        s = signals.get(day)
        if s is None:
            continue
        if s.close < s.ema:
            armed, added = False, False
            if qty:
                pending.append((day,"exit",0))
            continue
        if s.bull and not armed and not qty:
            armed, added = True, False
            cycle += 1
            if scenario in ("S1","S3"):
                pending.append((day,"initial",1 if scenario=="S1" else .2))
        if armed and not added and scenario in ("S2","S3") and s.close >= s.ema*(1+threshold):
            pending.append((day,"confirmation",1 if scenario=="S2" else .8))
            added = True
    return pd.DataFrame(ledger,columns=TRADE),pd.DataFrame(curve,columns=CURVE)

def completed(t):
    keys = ["symbol","category","scenario","cycle"]
    a = t.dropna(subset=["exit_date"]).groupby(keys,as_index=False).agg(
        entry_signal=("entry_signal","min"),entry_date=("entry_date","min"),exit_signal=("exit_signal","first"),
        exit_date=("exit_date","first"),exit_price=("exit_price","first"),quantity=("quantity","sum"),
        investment=("investment","sum"),pnl=("pnl","sum"),holding_days=("holding_days","max"))
    a["entry_price"] = a.investment/a.quantity
    a["return_pct"] = 100*a.pnl/a.investment
    return a

def metrics(e, trades, capital, start, end):
    value = e.equity
    total = value.iloc[-1]/capital
    years = (end-start).days/365.2425
    peak = value.cummax().clip(lower=capital)
    dd = value/peak-1
    days = pd.to_datetime(e.date)
    recovery = days.where(dd>=0).ffill().fillna(start)
    w = e.set_index("date").equity.resample("W-SAT").last().dropna()
    returns = w.pct_change().dropna()
    wins, losses = trades.pnl[trades.pnl>0], trades.pnl[trades.pnl<0]
    avg_cost = e.cost.mean()
    growth = 100*(total**(1/years)-1) if years else np.nan
    return dict(initial_capital=capital,realized=e.realized.iloc[-1],unrealized=e.unrealized.iloc[-1],
                final_equity=value.iloc[-1],return_pct=100*(total-1),cagr=growth,annualized_return=growth,
                max_drawdown=100*dd.min(),drawdown_days=(days-recovery).dt.days.max(),
                weekly_volatility=100*returns.std(),sharpe_zero_rf=returns.mean()/returns.std()*np.sqrt(52) if returns.std()>0 else np.nan,
                trades=len(trades),wins=len(wins),losses=len(losses),win_rate=100*len(wins)/len(trades) if len(trades) else np.nan,
                best_trade_pct=trades.return_pct.max(),worst_trade_pct=trades.return_pct.min(),
                average_win=wins.mean(),average_loss=losses.mean(),average_holding_days=trades.holding_days.mean(),
                longest_holding_days=trades.holding_days.max(),average_deployed=avg_cost,maximum_deployed=e.cost.max(),
                average_cash=e.cash.mean(),time_invested=100*(e.cost>0).mean(),utilization=100*avg_cost/capital,
                return_on_average_deployed=100*(value.iloc[-1]-capital)/avg_cost if avg_cost else np.nan)


