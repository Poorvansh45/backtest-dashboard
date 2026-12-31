"""Shared-capital backtest. All eligible stocks compete for a fixed number of slots."""
import argparse
from collections import defaultdict
from dataclasses import dataclass, field
import json
import math
from pathlib import Path
import time

import numpy as np
import pandas as pd
from strategy import TRADE, completed, metrics

ROOT = Path(__file__).resolve().parent

@dataclass
class Position:
    quantity: int = 0
    cost: float = 0.
    lots: list = field(default_factory=list)

def orders(weekly, bars, scenario, threshold):
    events = defaultdict(list)
    for symbol, group in weekly.groupby("symbol"):
        dates = bars[symbol].index
        armed = confirmed = False
        cycle = 0
        for w in group.sort_values("session").itertuples():
            signal = w.session
            i = dates.searchsorted(signal, side="right")
            if i == len(dates):
                continue
            queue = events[dates[i]]
            if w.close < w.ema:
                if armed:
                    queue.append((0,signal,symbol,cycle,"exit",0))
                armed = confirmed = False
            if w.bull:
                cycle += 1
                armed, confirmed = True, False
                if scenario != "S2":
                    queue.append((1,signal,symbol,cycle,"initial",1 if scenario=="S1" else .2))
            if armed and not confirmed and w.close >= w.ema*(1+threshold):
                confirmed = True
                if scenario != "S1":
                    queue.append((1 if scenario=="S2" else 2,signal,symbol,cycle,"confirmation",1 if scenario=="S2" else .8))
    return events

def replay(bars, weekly, categories, scenario, capital, slots, dates, threshold=.1):
    if not math.isfinite(capital) or capital <= 0 or slots < 1:
        raise ValueError("Capital and slot count must be positive")
    budget = capital / slots
    free, realized = capital, 0.
    positions, lots, curve, missed = {}, [], [], []
    events = orders(weekly,bars,scenario,threshold)
    last_price = {}
    for day in dates:
        for priority,signal,symbol,cycle,leg,fraction in sorted(events.get(day,[])):
            price = bars[symbol].at[day,"open"]
            p = positions.get(symbol)
            if leg == "exit":
                if p is None:
                    continue
                proceeds = p.quantity*price
                free += budget-p.cost+proceeds
                realized += proceeds-p.cost
                for lot in p.lots:
                    pnl = lot["quantity"]*price-lot["investment"]
                    lot.update(exit_signal=signal,exit_date=day,exit_price=price,pnl=pnl,
                               return_pct=100*pnl/lot["investment"],holding_days=(day-lot["entry_date"]).days)
                del positions[symbol]
                continue
            new = priority==1
            if new:
                reason = "All slots occupied" if len(positions)>=slots else "Insufficient free cash" if free+1e-8<budget else ""
                if reason:
                    missed.append((day,signal,symbol,scenario,reason))
                    continue
                assert p is None
                p = Position()
            elif p is None:
                continue
            qty = math.floor(min(budget*fraction,budget-p.cost)/price)
            if qty == 0:
                if new:
                    missed.append((day,signal,symbol,scenario,"First tranche below one share"))
                continue
            if new:
                free -= budget
                positions[symbol] = p
            paid = qty*price
            lot=dict(symbol=symbol,category=categories[symbol],scenario=scenario,cycle=cycle,tranche=leg,
                     entry_signal=signal,entry_date=day,entry_price=price,quantity=qty,investment=paid)
            p.lots.append(lot)
            lots.append(lot)
            p.quantity += qty
            p.cost += paid
        value = cost = 0.
        for symbol,p in positions.items():
            if day in bars[symbol].index:
                last_price[symbol] = bars[symbol].at[day,"close"]
            value += last_price[symbol]*p.quantity
            cost += p.cost
        reserved = len(positions)*budget-cost
        cash = free+reserved
        equity = cash+value
        assert len(positions)<=slots and min(free,reserved)>=-1e-6
        assert math.isclose(equity,capital+realized+value-cost,abs_tol=1e-5)
        curve.append((day,scenario,free,reserved,len(positions),cash,cost,value,realized,value-cost,equity))
    return (pd.DataFrame(lots,columns=TRADE),
            pd.DataFrame(curve,columns="date scenario free reserved occupied cash cost market_value realized unrealized equity".split()),
            pd.DataFrame(missed,columns="date signal symbol scenario reason".split()))

def publish(path,meta,raw,capital=1200000,slots=10):
    weekly = pd.read_parquet(path/"weekly.parquet")
    categories = pd.read_csv(path/"stock_metrics.csv").drop_duplicates("symbol").set_index("symbol").category.to_dict()
    rows = raw[raw.symbol.isin(categories) & (raw.volume>0) & raw.date.between(meta["start"],meta["end"])]
    bars = {s:g.set_index("date")[["open","close"]].sort_index() for s,g in rows.groupby("symbol")}
    days = pd.DatetimeIndex(rows.date.unique()).sort_values()
    output = path/("portfolio_"+str(time.time_ns()))
    output.mkdir()
    books, curves, skips, summaries = [],[],[],[]
    for sc in ["S1","S2","S3"]:
        t,e,skip = replay(bars,weekly,categories,sc,capital,slots,days,meta["threshold"])
        closed = completed(t)
        stats = metrics(e,closed,capital,pd.Timestamp(meta["start"]),pd.Timestamp(meta["end"]))
        stats.update(scenario=sc,slots=slots,slot_budget=capital/slots,skipped=len(skip),open_positions=e.occupied.iloc[-1])
        books.append(t)
        curves.append(e)
        skips.append(skip)
        summaries.append(stats)
    ledger = pd.concat(books,ignore_index=True)
    ledger.to_csv(output/"purchases.csv",index=False)
    completed(ledger).to_csv(output/"trades.csv",index=False)
    pd.concat(curves).to_csv(output/"equity.csv",index=False)
    pd.concat(skips).to_csv(output/"skipped.csv",index=False)
    pd.DataFrame(summaries).to_csv(output/"summary.csv",index=False)
    marker = path/(output.name+".tmp")
    marker.write_text(output.name)
    marker.replace(path/"portfolio_current.txt")
    print(output,flush=True)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--capital",type=float,default=1200000)
    parser.add_argument("--slots",type=int,default=10)
    parser.add_argument("--input",default=ROOT/"Stock_Data.csv")
    args=parser.parse_args()
    meta=json.loads((ROOT/"outputs/latest.json").read_text())
    raw=pd.read_csv(args.input,usecols=["symbol","date","open","close","volume"],parse_dates=["date"])
    publish(ROOT/"outputs"/meta["run"],meta,raw,args.capital,args.slots)

