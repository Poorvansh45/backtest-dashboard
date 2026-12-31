import unittest
import pandas as pd
from strategy import candles, simulate, completed, metrics

class StrategyTests(unittest.TestCase):
    def account(self,sc,closes,opens=None,capital=1000):
        dates=pd.date_range("2023-01-06",periods=len(closes),freq="W-FRI")
        d=pd.DataFrame({"close":closes,"open":opens if opens else closes},index=dates)
        w=d.assign(session=dates,ema=100,bull=(d.close>100)&(d.close.shift()<=100))
        return simulate(d,w,"A","Mid-cap",sc,capital)

    def test_daily_bars_and_sundays(self):
        dates=pd.to_datetime(["2023-01-06","2023-01-08","2023-01-10","2023-01-12","2023-01-16"])
        d=pd.DataFrame({"session":dates,"open":[8,9,10,11,15],"close":[9,10,11,12,16],
                        "low":[7,8,9,10,14],"high":[10,11,12,13,17],"volume":[1,2,3,4,5]},index=dates)
        w=candles(d,2)
        self.assertEqual(tuple(w.iloc[1][["open","high","low","close","volume"]]),(9,13,8,12,9))
        self.assertAlmostEqual(w.ema.iloc[1],11)
        pd.testing.assert_series_equal(candles(d.iloc[:-1],2).ema,w.ema.iloc[:-1])

    def test_threshold_roundtrip_and_execution(self):
        prices=[99,102,105,112,114,98,88]
        for sc,expected in [("S1",[9]),("S2",[8]),("S3",[1,7])]:
            t,e=self.account(sc,prices)
            self.assertEqual(t.quantity.tolist(),expected)
            self.assertTrue((t.entry_signal<t.entry_date).all())
            self.assertTrue((t.exit_signal<t.exit_date).all())
            self.assertTrue((t.exit_price==88).all())
            a=completed(t)
            self.assertEqual(len(a),1)
            self.assertAlmostEqual(a.entry_price.iloc[0],t.investment.sum()/sum(expected))
            self.assertAlmostEqual(e.equity.iloc[-1],1000+t.pnl.sum())
            self.assertTrue((e.cash>=0).all())

    def test_cancellation_reentry_and_open_mark(self):
        t,e=self.account("S3",[99,103,99,97,111,116,117])
        self.assertEqual(t.cycle.tolist(),[1,2,2])
        self.assertEqual(len(completed(t)),1)
        self.assertTrue(pd.isna(t.iloc[-1].exit_date))
        self.assertAlmostEqual(e.equity.iloc[-1],1000+e.realized.iloc[-1]+e.unrealized.iloc[-1])
        self.assertEqual(t.entry_date.iloc[-1],t.entry_date.iloc[-2])

    def test_pending_and_unaffordable(self):
        for sc in ["S1","S2","S3"]:
            t,e=self.account(sc,[99,120])
            self.assertTrue(t.empty)
            t,e=self.account(sc,[99,120,121],capital=10)
            self.assertTrue(t.empty)
            self.assertTrue((e.cash==10).all())

    def test_open_fill_and_drawdown(self):
        t,e=self.account("S1",[99,102,120,90,99],opens=[99,80,100,120,95])
        self.assertEqual(t.entry_price.iloc[0],100)
        self.assertEqual(t.exit_price.iloc[0],95)
        m=metrics(e,completed(t),1000,e.date.min(),e.date.max())
        self.assertAlmostEqual(m["max_drawdown"],-25)
        self.assertEqual(m["losses"],1)

if __name__=="__main__":
    unittest.main()
