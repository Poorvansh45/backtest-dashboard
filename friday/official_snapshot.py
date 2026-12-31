import json
import pandas as pd
from run import ROOT,weekends
from sector_strategy import main
folder=ROOT/'official_nifty'
data=json.loads((folder/'browser.json').read_text())
quotes=pd.read_csv(ROOT.parent/'Stock_Data.csv',usecols=['symbol','date'])
dates=pd.to_datetime(quotes.loc[quotes.symbol.eq('^NSEI'),'date'])
sessions=pd.DatetimeIndex((dates+pd.to_timedelta((dates<'2026-07-13').astype(int),unit='D')).unique()).sort_values()
week_ends=weekends(sessions,sessions.max())
frames=[]
for name,values in data.items():
    prices=pd.Series(values,dtype=float)
    prices.index=pd.to_datetime(prices.index,format='%d %b %Y')
    assert prices.index.is_unique and prices.gt(0).all()
    levels=prices.reindex(week_ends.to_list()).dropna().sort_index().rename('level').to_frame()
    levels['ema40']=levels.level.ewm(span=40,adjust=False,min_periods=40).mean()
    levels['sector']= 'Nifty Healthcare Index' if name=='NIFTY HEALTHCARE' else name.title().replace('Fmcg','FMCG').replace(' It',' IT')
    frames.append(levels.rename_axis('session_date').reset_index())
weekly=pd.concat(frames)
mapping=pd.read_csv(folder/'stock_mapping.csv')
assert set(weekly.sector)==set(mapping.proxy_sector)
joint=weekly.pivot(index='session_date',columns='sector',values='ema40').dropna()
start=joint.index.min();end=joint.index.max()
assert len(joint)==len(week_ends[(week_ends>=start)&(week_ends<=end)])
weekly.to_csv(folder/'weekly_ema40.csv',index=False)
main(folder,'official-sector-results.js',str(start.date()))
