"""Run the backtest once. Stream results to a versioned output directory."""
import argparse
import json
import time
from pathlib import Path
import numpy as np
import pandas as pd
from strategy import candles, simulate, completed, metrics

ROOT = Path(__file__).resolve().parent
CATEGORIES = ["Small-cap","Mid-cap","Large-cap"]

def run(args):
    output = Path(args.output)
    output.mkdir(parents=True,exist_ok=True)
    run_id = str(time.time_ns())
    path = output/run_id
    path.mkdir()
    df = pd.read_csv(args.input,parse_dates=["date"],dtype={"symbol":str})
    ref = pd.read_csv(args.classifications,dtype={"symbol":str}).set_index("symbol",verify_integrity=True)
    if not set(ref.category)<=set(CATEGORIES):
        raise ValueError("Unknown market-cap label")
    end = df.date.max()
    start = end-pd.DateOffset(years=4)
    calendar = pd.DatetimeIndex(df.date.unique()).sort_values()
    tested_days = calendar[(calendar>=start)&(calendar<=end)]
    start_day = tested_days[0]
    audit, all_metrics, ledgers, weekly, annual, snapshots = [],[],[],[],[],[]
    first = True
    for symbol, rows in df.groupby("symbol",sort=True):
        d = rows.set_index("date").sort_index()
        values = d[["open","high","low","close","volume"]]
        bad = (~np.isfinite(values)).any(axis=1)|(values.iloc[:,:4]<=0).any(axis=1)|(d.volume<0)
        # Small floating-point differences occasionally appear in adjusted OHLC.
        bad |= (d.low>d[["open","close","high"]].min(axis=1)*(1+1e-7))|(d.high<d[["open","close","low"]].max(axis=1)*(1-1e-7))
        dup = d.index.duplicated(keep=False)
        category = ref.category.get(symbol,"Unclassified")
        info = dict(symbol=symbol,name=ref.name.get(symbol,symbol),category=category,first=d.index.min(),last=d.index.max(),
                    rows=len(d),missing_values=int(values.isna().sum().sum()),duplicates=sum(dup),invalid=int(bad.sum()),
                    sunday_rows=sum(d.index.weekday==6),saturday_rows=sum(d.index.weekday==5),zero_volume=sum(d.volume==0),
                    missing_source_dates=len(calendar[(calendar>=d.index.min())&(calendar<=d.index.max())].difference(d.index)),
                    moves_over_50pct=int((d.close.pct_change().abs()>.5).sum()))
        reasons=[]
        if category=="Unclassified": reasons.append("No confirmed June 2022 AMFI NSE equity match")
        if symbol.startswith("^"): reasons.append("Index")
        if bad.any() or dup.any(): reasons.append("Invalid or duplicate observations")
        d = d[d.volume>0].copy()
        d["session"]=d.index
        w = candles(d)
        warm = w[w.index<start]
        if len(warm)<40: reasons.append("Fewer than 40 completed warm-up weeks")
        series = d.loc[start:end]
        if start_day not in series.index or end not in series.index: reasons.append("Missing opening or terminal session")
        if len(series) and len(pd.period_range(start_day,end,freq="W-SAT").difference(series.index.to_period("W-SAT").unique())): reasons.append("Missing entire test week")
        info.update(warmup_weeks=len(warm),eligible=not reasons,exclusion_reason=" | ".join(reasons))
        audit.append(info)
        if reasons: continue
        signals = w[(w.session>=start)&(w.index<=end)]
        weekly.append(signals.assign(symbol=symbol).reset_index(drop=True))
        for sc in ["S1","S2","S3"]:
            lots,e=simulate(series,signals,symbol,category,sc,args.capital,args.threshold)
            closed=completed(lots)
            m=metrics(e,closed,args.capital,start,end)
            n=int(args.capital//series.open.iloc[0])
            m.update(symbol=symbol,category=category,name=info["name"],scenario=sc,
                     buy_hold_pct=100*n*(series.close.iloc[-1]-series.open.iloc[0])/args.capital)
            all_metrics.append(m)
            ledgers.append(lots)
            e.to_csv(path/"equity_curve.csv",mode="w" if first else "a",index=False,header=first,float_format="%.9f")
            first=False
            yr=e.groupby(e.date.dt.year).equity.last()
            for year,ret in (100*(yr/yr.shift().fillna(args.capital)-1)).items():
                annual.append((symbol,category,sc,year,ret))
            # Common endpoints keep stock weights constant on patchy sessions.
            line=e.set_index("date").reindex(tested_days).ffill()
            line=line.groupby(line.index.to_period("W-SAT")).tail(1)
            snapshots.append(line[["equity","cash"]].assign(symbol=symbol,scenario=sc).rename_axis("date").reset_index())
    pd.DataFrame(audit).to_csv(path/"data_validation_report.csv",index=False)
    if not all_metrics:
        raise ValueError(f"No eligible stocks. Inspect {path}/data_validation_report.csv")
    m=pd.DataFrame(all_metrics)
    t=pd.concat(ledgers,ignore_index=True)
    a=pd.DataFrame(annual,columns=["symbol","category","scenario","year","return_pct"])
    m.to_csv(path/"stock_metrics.csv",index=False)
    t.to_csv(path/"trade_log.csv",index=False)
    completed(t).to_csv(path/"completed_trades.csv",index=False)
    pd.concat(weekly).to_parquet(path/"weekly.parquet",index=False)
    pd.concat(snapshots).to_parquet(path/"weekly_equity.parquet",index=False)
    a.to_csv(path/"yearly.csv",index=False)
    meta=dict(run=run_id,start=str(start.date()),end=str(end.date()),capital=args.capital,threshold=args.threshold,
              symbols=len(audit),rows=len(df),eligible=m.symbol.nunique(),classification="AMFI June 2022")
    from portfolio import publish
    publish(path,meta,df,args.portfolio_capital,args.slots)
    from reports import export
    export(path,meta)
    marker=output/(run_id+".tmp")
    marker.write_text(json.dumps(meta))
    marker.replace(output/"latest.json")
    print(json.dumps(meta),flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--input",default=ROOT/"Stock_Data.csv")
    p.add_argument("--classifications",default=ROOT/"amfi_2022_06.csv")
    p.add_argument("--capital",type=float,default=100000)
    p.add_argument("--portfolio-capital",type=float,default=1200000)
    p.add_argument("--slots",type=int,default=10)
    p.add_argument("--threshold",type=float,default=.10)
    p.add_argument("--output",default=ROOT/"outputs")
    args=p.parse_args()
    if not np.isfinite(args.capital) or args.capital<=0 or not np.isfinite(args.threshold) or args.threshold<0:
        p.error("Capital must be positive and threshold nonnegative.")
    run(args)
