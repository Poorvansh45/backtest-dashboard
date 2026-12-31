"""Publish the sector-confirmed strategy from the saved stock and sector studies."""
import json
from pathlib import Path
import pandas as pd
from run import ROOT, run_account

STARTING_CAPITAL = 2_400_000
STOCK_BUDGET = STARTING_CAPITAL * 0.10

def main(folder=None, output="sector-results.js", start_date=None, stock_budget=STOCK_BUDGET, variable="sectorResearch"):
    stock = json.loads((ROOT/'web/results.json').read_text())
    folder = folder or ROOT/'sector_xpert'
    mapping = pd.read_csv(folder/'stock_mapping.csv').set_index('symbol').proxy_sector.to_dict()
    sectors = pd.read_csv(folder/'weekly_ema40.csv').dropna(subset=['ema40'])
    end = sectors.session_date.max()
    start = start_date or stock['scenarios']['S1']['curve'][0]['date']
    raw = pd.read_csv(ROOT.parent/'Stock_Data.csv', usecols=['symbol','date','close','volume'])
    raw['session'] = (pd.to_datetime(raw.date) + pd.to_timedelta((raw.date<'2026-07-13').astype(int),unit='D')).dt.strftime('%Y-%m-%d')
    raw = raw.sort_values('date').drop_duplicates(['session','symbol'], keep='last')
    days = sorted(raw.loc[raw.symbol.eq('^NSEI'),'session'].unique())
    quotes = raw[raw.symbol.isin(mapping) & (raw.volume>0) & (raw.close>0)]
    marks = quotes.pivot(index='session',columns='symbol',values='close').reindex(days).ffill().loc[start:end]
    levels = sectors.set_index(['sector','session_date'])
    books = {}
    history = {}
    for label, require_sector in [('confirmed', True), ('stock_only', False)]:
        events = {}
        for symbol, bars in stock['weekly'].items():
            if symbol not in mapping:
                continue
            signalled = False
            if require_sector:
                history[symbol] = []
            for bar in bars:
                date = bar['date']
                if date < start:
                    continue
                if date > end:
                    break
                close, ema = bar['close'], bar['ema']
                key = (mapping[symbol],date)
                sector = levels.loc[key] if key in levels.index else None
                sector_ok = sector is not None and sector.level > sector.ema40
                if require_sector:
                    history[symbol].append(dict(**bar,sector_level=None if sector is None else sector.level,
                                                sector_ema=None if sector is None else sector.ema40))
                if close < ema:
                    if signalled:
                        events.setdefault(date,[]).append((symbol,'exit'))
                    signalled = False
                elif not signalled and close >= 1.1*ema and (sector_ok or not require_sector):
                    events.setdefault(date,[]).append((symbol,'initial'))
                    signalled = True
        books[label] = run_account('S1',marks.index,marks,events,limit_full_entries=False,fixed_budget=stock_budget,compound=stock_budget is None,initial_capital=STARTING_CAPITAL)
    book = books['confirmed']
    requests={(o['symbol'],o['date']):o['requested'] for o in book['orders'] if o['status']=='Bought'}
    for lot in book['lots']:
        bar = next(b for b in history[lot['symbol']] if b['date']==lot['date'])
        assert bar['close']>=1.1*bar['ema'] and bar['sector_level']>bar['sector_ema']
        assert lot['qty']==int(requests[lot['symbol'],lot['date']]//bar['close'])
        if lot['exit']:
            exit_bar = next(b for b in history[lot['symbol']] if b['date']==lot['exit'])
            assert exit_bar['close']<exit_bar['ema']
    for account in books.values():
        for row in account['curve']:
            assert abs(row['equity']-2_400_000-row['realized']-row['unrealized'])<1e-5
    for account in books.values():
        account['summary'] = {k: None if pd.isna(v) else v for k,v in account['summary'].items()}
    payload = dict(history=history,mapping=mapping,account=book,baseline=books['stock_only']['curve'],baselineSummary=books['stock_only']['summary'])
    dest = ROOT/'web'/output
    temp = dest.with_suffix('.tmp')
    temp.write_text('window.'+variable+'='+json.dumps(payload,separators=(',',':'),allow_nan=False)+';',encoding='utf8')
    temp.replace(dest)
    for key, acc in books.items():
        print(key, start, end, acc['summary'])

if __name__=='__main__':
    main()
    main(output='sector-five.js',stock_budget=STARTING_CAPITAL*0.05,variable='sectorFive')

    main(output='sector-compound.js',stock_budget=None,variable='sectorCompound')
