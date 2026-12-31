import unittest
import pandas as pd
from portfolio import replay

class PortfolioRules(unittest.TestCase):
    def test_reservation_and_exit_before_replacement(self):
        dates=pd.date_range("2023-02-01",periods=5)
        bars={s:pd.DataFrame({"open":[100]*5,"close":[100]*5},index=dates) for s in ("A","B","C")}
        weekly=pd.DataFrame([
            ("B",dates[0],101,100,True),("A",dates[0],101,100,True),
            ("A",dates[1],112,100,False),("A",dates[2],90,100,False),
            ("C",dates[2],102,100,True)
        ],columns=["symbol","session","close","ema","bull"])
        t,e,miss=replay(bars,weekly,{s:"Mid-cap" for s in bars},"S3",1000,1,dates)
        self.assertEqual(list(t.symbol),["A","A","C"])
        self.assertEqual(list(t.quantity),[2,8,2])
        self.assertEqual(miss.symbol.tolist(),["B"])
        self.assertEqual(e.iloc[1].reserved,800)
        self.assertEqual(e.iloc[1].free,0)
        self.assertTrue((e.occupied<=1).all())
        self.assertEqual(t.iloc[0].exit_date,t.iloc[2].entry_date)
        self.assertTrue((e.equity==1000).all())

    def test_losses_require_full_funding(self):
        dates=pd.date_range("2023-02-01",periods=4)
        bars={s:pd.DataFrame({"open":[100,100,100,80],"close":[100,100,100,80]},index=dates) for s in "AB"}
        weekly=pd.DataFrame([("A",dates[0],105,100,True),("A",dates[2],90,100,False),("B",dates[2],105,100,True)],
                            columns=["symbol","session","close","ema","bull"])
        _,e,miss=replay(bars,weekly,{"A":"Mid-cap","B":"Small-cap"},"S1",1000,1,dates)
        self.assertEqual(e.iloc[-1].occupied,0)
        self.assertEqual(e.iloc[-1].free,800)
        self.assertEqual(miss.reason.tolist(),["Insufficient free cash"])

