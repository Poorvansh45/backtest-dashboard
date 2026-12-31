"""Run from the project root: python friday/nifty_sector.py."""
from io import BytesIO
from pathlib import Path
from urllib.request import Request, urlopen
import pandas as pd
from run import ROOT, weekends
from sector_strategy import main as simulate

GROUPS = {
    'Nifty Pharma':['Pharmaceuticals & Biotechnology'],
    'Nifty Healthcare Index':['Healthcare Services'],
    'Nifty IT':['IT - Software','IT - Services'],
    'Nifty Consumer Durables':['Consumer Durables'],
    'Nifty India Consumption':['Retailing','Leisure Services','Other Consumer Services'],
    'Nifty FMCG':['Personal Products','Agricultural Food & other Products','Beverages','Food Products','Cigarettes & Tobacco Products'],
    'Nifty Bank':['Banks'], 'Nifty Financial Services':['Finance','Insurance'],
    'Nifty Realty':['Realty'], 'Nifty Auto':['Auto Components','Automobiles'],
    'Nifty Metal':['Minerals & Mining','Non - Ferrous Metals','Ferrous Metals'],
    'Nifty Oil & Gas':['Oil','Gas','Petroleum Products']
}

def run():
    folder=ROOT/'official_nifty'
    cache=folder/'archive'
    cache.mkdir(parents=True,exist_ok=True)
    stocks=pd.read_csv(ROOT/'constituents.csv')
    stocks['proxy_sector']=stocks.sector.map({industry:index for index,industries in GROUPS.items() for industry in industries})
    stocks.to_csv(folder/'coverage.csv',index=False)
    stocks.dropna(subset=['proxy_sector']).to_csv(folder/'stock_mapping.csv',index=False)
    raw=pd.read_csv(ROOT.parent/'Stock_Data.csv',usecols=['symbol','date'])
    dates=pd.to_datetime(raw.loc[raw.symbol.eq('^NSEI'),'date'])
    dates=pd.DatetimeIndex((dates+pd.to_timedelta((dates<'2026-07-13').astype(int),unit='D')).unique()).sort_values()
    rows=[]
    for day in weekends(dates,dates.max()):
        name=day.strftime('ind_close_all_%d%m%Y.csv')
        file=cache/name
        if file.exists():
            content=file.read_bytes()
        else:
            url='https://nsearchives.nseindia.com/content/indices/'+name
            with urlopen(Request(url,headers={'User-Agent':'Mozilla/5.0'}),timeout=20) as response:
                content=response.read()
        df=pd.read_csv(BytesIO(content),encoding='utf-8-sig')
        df.columns=df.columns.str.strip()
        df['sector']=df['Index Name'].str.strip().str.casefold().map({k.casefold():k for k in GROUPS})
        df=df.dropna(subset=['sector']).copy()
        if df.empty or df.sector.duplicated().any() or not pd.to_datetime(df['Index Date'],dayfirst=True).eq(day).all():
            raise ValueError(f'Invalid archive: {name}')
        df['level']=pd.to_numeric(df['Closing Index Value'])
        assert df.level.gt(0).all()
        if not file.exists():file.write_bytes(content)
        rows.append(df.assign(session_date=str(day.date()))[['sector','session_date','level']])
    weekly=pd.concat(rows,ignore_index=True)
    weekly['ema40']=weekly.groupby('sector')['level'].transform(lambda v:v.ewm(span=40,adjust=False,min_periods=40).mean())
    weekly.to_csv(folder/'weekly_ema40.csv',index=False)
    simulate(folder,'official-sector-results.js')
if __name__=='__main__':
    run()
