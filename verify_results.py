"""Independently reconcile the published run against original daily opens."""
import json
from pathlib import Path
import numpy as np
import pandas as pd

def verify():
    root=Path(__file__).resolve().parent
    meta=json.loads((root/"outputs/latest.json").read_text())
    path=root/"outputs"/meta["run"]
    raw=pd.read_csv(root/"Stock_Data.csv",usecols=["symbol","date","open","volume"])
    raw=raw[raw.volume>0].sort_values(["symbol","date"])
    raw["next_date"]=raw.groupby("symbol").date.shift(-1)
    raw["next_open"]=raw.groupby("symbol").open.shift(-1)
    key=raw.set_index(["symbol","date"])
    lots=pd.read_csv(path/"trade_log.csv")
    for side in ["entry","exit"]:
        rows=lots.dropna(subset=[side+"_date"])
        expected=key.reindex(pd.MultiIndex.from_frame(rows[["symbol",side+"_signal"]]))
        assert np.array_equal(expected.next_date.values,rows[side+"_date"].values)
        np.testing.assert_allclose(expected.next_open,rows[side+"_price"],rtol=1e-12)
    w=pd.read_parquet(path/"weekly.parquet").assign(session=lambda x:x.session.dt.strftime("%Y-%m-%d")).set_index(["symbol","session"])
    for leg,rows in lots.groupby("tranche"):
        s=w.reindex(pd.MultiIndex.from_frame(rows[["symbol","entry_signal"]]))
        if leg=="confirmation":
            assert (s.close>=s.ema*(1+meta["threshold"])).all()
        else:
            assert s.bull.all()
    exits=lots.dropna(subset=["exit_signal"])
    s=w.reindex(pd.MultiIndex.from_frame(exits[["symbol","exit_signal"]]))
    assert (s.close<s.ema).all()
    np.testing.assert_allclose(lots.quantity*lots.entry_price,lots.investment)
    np.testing.assert_allclose(exits.quantity*(exits.exit_price-exits.entry_price),exits.pnl,atol=1e-7)
    assert not lots.duplicated(["symbol","scenario","cycle","tranche"]).any()
    closed=pd.read_csv(path/"completed_trades.csv")
    m=pd.read_csv(path/"stock_metrics.csv")
    assert len(m)==meta["eligible"]*3 and m.trades.sum()==len(closed)
    np.testing.assert_allclose(m.initial_capital+m.realized+m.unrealized,m.final_equity)
    daily=0
    for frame in pd.read_csv(path/"equity_curve.csv",chunksize=150000):
        assert frame.cash.min()>=-1e-7 and frame.market_value.min()>=0
        np.testing.assert_allclose(frame.cash+frame.market_value,frame.equity,atol=1e-7)
        np.testing.assert_allclose(meta["capital"]+frame.realized+frame.unrealized,frame.equity,atol=1e-7)
        daily+=len(frame)
    print(f"Verified {len(lots):,} purchases, {len(closed):,} completed cycles and {daily:,} daily valuations.")

if __name__=="__main__":
    verify()

