"""Independently reconcile published lots, account marks and fills to input quotes."""
from pathlib import Path
import json
import pandas as pd
import numpy as np
ROOT=Path(__file__).resolve().parent
d=json.loads((ROOT/'web/results.json').read_text())
raw=pd.read_csv(ROOT.parent/'Stock_Data.csv',usecols=['date','symbol','volume','close'],parse_dates=['date'])
raw=raw[raw.symbol.isin(d['names'])].copy()
raw.loc[raw.date<'2026-07-13','date']+=pd.Timedelta(days=1)
raw=raw.drop_duplicates(['symbol','date'],keep='last')
marks=raw[raw.volume>0].pivot(index='date',columns='symbol',values='close')
for case in ['scenarios','compounding','uncapped','fixed50k','fixed100k','fixed110k','fixed130k','fixed100k25L','fixed12L24L']:
    initial_capital={'fixed100k25L':2_500_000,'fixed12L24L':2_400_000}.get(case,1_200_000)
    for sc,b in d[case].items():
        equity=pd.DataFrame(b['curve']).set_index('date')
        dt=pd.to_datetime(equity.index)
        quotes=marks.reindex(dt).ffill()
        cost=np.zeros(len(dt));value=cost.copy();profit=cost.copy()
        for l in b['lots']:
            symbol=l['symbol'];enter=pd.Timestamp(l['date'])
            assert np.isclose(marks.at[enter,symbol],l['price'])
            capital=equity.loc[l['date'],'equity'] if case=='compounding' else initial_capital
            budget=({'fixed50k':50000,'fixed100k':100000,'fixed110k':110000,'fixed130k':130000,'fixed100k25L':100000,'fixed12L24L':1200000}.get(case,capital*.10))*(1 if sc!='S3' else (.2 if l['kind']=='initial' else .8))
            assert l['qty']==int(budget//l['price']) or np.isclose(l['qty']*l['price'],budget)
            h=dt>=enter
            if l['exit']:
                end=pd.Timestamp(l['exit'])
                profit+=(dt>=end)*l['qty']*(marks.at[end,symbol]-l['price'])
                h=h&(dt<end)
            cost+=h*l['amount']
            value+=h*quotes[symbol].fillna(0).values*l['qty']
        for key,calc in dict(cost=cost,value=value,realized=profit,cash=initial_capital+profit-cost,equity=initial_capital+profit-cost+value).items():
            np.testing.assert_allclose(equity[key],calc,atol=.001,rtol=1e-9)
        assert equity.cash.min()>=-1e-6 and (case in ('uncapped','fixed50k','fixed100k','fixed110k','fixed130k','fixed100k25L','fixed12L24L') or sc=='S3' or equity['count'].max()<=10)
        print(sc,len(dt),'daily reconciliations passed;',len(b['lots']),'purchases.')
    
