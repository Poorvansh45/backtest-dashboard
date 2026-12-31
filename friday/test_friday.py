import unittest
import pandas as pd
from run import run_account,weekends,decide

class FridayTests(unittest.TestCase):
    def test_threshold_and_no_duplicate(self):
        actions,armed,confirmed=decide(110,100,98,100,False,False)
        self.assertEqual(actions,['initial','add'])
        self.assertEqual(decide(115,101,110,100,armed,confirmed)[0],[])
        self.assertEqual(decide(100,100,115,101,armed,confirmed)[0],[])

    def test_intrawweek_dip(self):
        dates=pd.to_datetime(["2024-04-01","2024-04-02","2024-04-05"])
        daily=pd.Series([102,88,103],index=dates)
        selected=daily.loc[weekends(dates,dates[-1]).iloc[0]]
        self.assertEqual(decide(selected,100,102,100,True,False)[0],[])
        self.assertEqual(decide(99,100,103,100,True,False)[0],['exit'])

    def test_friday_holiday(self):
        sessions=pd.to_datetime(["2024-03-27","2024-03-28","2024-04-01","2024-04-05"])
        result=weekends(sessions,pd.Timestamp("2024-04-02"))
        self.assertEqual(result.tolist(),[pd.Timestamp("2024-03-28")])

    def test_uncapped_still_requires_cash(self):
        symbols=list("ABCDEFGHIJKL")
        days=["2024-01-05","2024-01-12","2024-01-19"]
        prices=pd.DataFrame(100.,index=days,columns=symbols)
        prices.loc[days[1]:,"A"]=200
        signals={days[0]:[(s,"initial") for s in symbols[:10]],days[1]:[("A","exit"),("K","initial"),("L","initial")],days[2]:[("A","initial")]}
        capped=run_account("S1",days,prices,signals)
        uncapped=run_account("S1",days,prices,signals,limit_full_entries=False)
        self.assertEqual(capped['summary']['peak'],10)
        self.assertEqual(uncapped['summary']['peak'],11)
        self.assertEqual(uncapped['orders'][-1]['status'],"Insufficient cash")

    def test_fixed_50k(self):
        stocks=[f"S{i:02}" for i in range(25)]
        days=["2024-01-05","2024-01-12"]
        prices=pd.DataFrame(100.,index=days,columns=stocks)
        signals={days[0]:[(s,'initial') for s in stocks],days[1]:[(s,'add') for s in stocks]}
        for rule in ("S1","S2","S3"):
            b=run_account(rule,days,prices,signals,limit_full_entries=False,fixed_budget=50000)
            self.assertEqual(b['summary']['peak'],25 if rule=="S3" else 24)
            for lot in b['lots']:
                expected=50000 if rule!="S3" else (10000 if lot['kind']=="initial" else 40000)
                self.assertEqual(lot['amount'],expected)
            self.assertEqual(b['orders'][-1]['status'],"Insufficient cash")

    def test_fcfs(self):
        symbols=[f"S{i:02}" for i in range(18)]
        days=["2024-01-05","2024-01-12","2024-01-19","2024-01-26"]
        closes=pd.DataFrame(100.,index=days,columns=symbols)
        signals={days[0]:[(s,'initial') for s in reversed(symbols)],days[1]:[(s,'add') for s in symbols[:7]],days[2]:[(s,'add') for s in symbols[7:]],days[3]:[(symbols[0],'exit')]}
        s3=run_account('S3',days,closes,signals)
        self.assertEqual([r['cash'] for r in s3['curve']],[768000,96000,0,120000])
        self.assertEqual(s3['curve'][0]['count'],18)
        self.assertEqual(s3['lots'][-1]['symbol'],'S07')
        for sc in ['S1','S2']:
            b=run_account(sc,days,closes,signals)
            self.assertEqual(b['summary']['peak'],10)
            self.assertEqual(len(b['lots']),10)

    def test_same_close_and_released_cash(self):
        syms=list('ABCDEFGHIJK')
        days=['2024-02-02','2024-02-09']
        prices=pd.DataFrame(100.,index=days,columns=syms)
        signals={days[0]:[(s,k) for s in syms[:10] for k in ['add','initial']],days[1]:[('K','initial'),('A','exit'),('K','add')]}
        b=run_account('S3',days,prices,signals)
        self.assertEqual(len(b['lots']),22)
        self.assertEqual(b['curve'][-1]['cash'],0)
        self.assertEqual(b['trades'][0]['pnl'],0)

if __name__=='__main__':unittest.main()

