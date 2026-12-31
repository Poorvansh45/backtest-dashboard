"""Reconcile both published strategies against source prices and independently replay signals."""
import json, hashlib
from pathlib import Path
from collections import defaultdict
import numpy as np
import pandas as pd

root=Path(__file__).resolve().parent
raw=pd.read_csv(root.parent/'Stock_Data.csv',usecols=['date','symbol','close','volume'])
raw['day']=(pd.to_datetime(raw.date)+pd.to_timedelta((raw.date<'2026-07-13').astype(int),unit='D')).dt.strftime('%Y-%m-%d')
ref=pd.read_csv(root/'constituents.csv').set_index('symbol',verify_integrity=True)
raw=raw[raw.symbol.isin([*ref.index,'^NSEI'])].sort_values('date').drop_duplicates(['symbol','day'],keep='last')
bench=raw[raw.symbol=='^NSEI'].set_index('day').sort_index()
idx=pd.to_datetime(bench.index)
sessions=pd.Series(bench.index,index=idx)
week=sessions[idx.weekday<5].groupby(lambda x:x.to_period('W-FRI')).last()
week=week[week.index.end_time.normalize()<=idx.max()]
quotes=raw[(raw.close>0)&(raw.volume>0)].pivot(index='day',columns='symbol',values='close').reindex(bench.index)
marks=quotes.ffill()
weekly=quotes.reindex(week.values)
def eq(a,b):
    assert np.isclose(a,b,atol=0.00001,rtol=1e-10),(a,b)
reports={}
for file,folder in [('sector-results.js','sector_xpert'),('official-sector-results.js','official_nifty'),('sector-five.js','sector_xpert'),('sector-compound.js','sector_xpert')]:
    budget=120000 if file=='sector-five.js' else 240000
    src=root/folder
    blob=(root/'web'/file).read_bytes()
    d=json.loads(blob.decode().split('=',1)[1][:-1])
    m=pd.read_csv(src/'stock_mapping.csv').set_index('symbol',verify_integrity=True)
    assert m.proxy_sector.to_dict()==d['mapping']
    assert m[['sector','index','name']].equals(ref.loc[m.index,['sector','index','name']])
    if folder=='official_nifty':
        from nifty_sector import GROUPS
        expected=ref.sector.map({v:k for k,industries in GROUPS.items() for v in industries}).dropna()
        assert expected.to_dict()==m.proxy_sector.to_dict()
        daily=pd.DataFrame(json.loads((src/'browser.json').read_text())).astype(float)
        daily.index=pd.to_datetime(daily.index,format='%d %b %Y').strftime('%Y-%m-%d')
        daily.columns=[c.title().replace(' It',' IT').replace('Fmcg','FMCG').replace('Healthcare','Healthcare Index') for c in daily]
        sectors=daily.reindex(week.values)
    else:
        original=Path('D:/Sector-Xpert/data/processed')
        if original.is_dir():
            saved=pd.read_csv(src/'sector_series.csv')
            current=pd.read_csv(original/'sector_series.csv')
            overlap=saved.merge(current,on=['sector','date'],validate='one_to_one')
            changed=int(((overlap.level_x-overlap.level_y).abs()>1e-6).sum())
            dates_used=bench.loc[week.values,'date']
            curr=current.pivot(index='date',columns='sector',values='level').reindex(dates_used)
            curr.index=week.values
            flips=0
            for sector,frame in pd.read_csv(src/'weekly_ema40.csv').dropna(subset=['ema40']).groupby('sector'):
                levels=curr[sector].dropna()
                flags=levels.gt(levels.ewm(span=40,adjust=False,min_periods=40).mean()).reindex(frame.session_date)
                flips+=int((flags.to_numpy()!=frame.above_ema40.to_numpy()).sum())
            print('Current proxy snapshot: overlap',len(overlap),'levels revised',changed,'weekly pass/fail changes',flips)
            reports['proxy_revision']=dict(common=len(overlap),revised=changed,weekly_signal_changes=flips)
            srcmap=pd.read_csv(original/'stocks_with_sectors.csv').set_index('symbol').sector
            assert m.proxy_sector.to_dict()==srcmap.loc[m.index].to_dict()
        raw_sector=pd.read_csv(src/'sector_series.csv').pivot(index='date',columns='sector',values='level')
        sectors=raw_sector.reindex(bench.loc[week.values,'date'])
        sectors.index=week.values
    events=[defaultdict(list),defaultdict(list)]
    a=d['account'];start=a['curve'][0]['date'];end=a['curve'][-1]['date']
    count=0
    for symbol,rows in d['history'].items():
        group=m.at[symbol,'proxy_sector']
        p=weekly[symbol].dropna(); ema=p.ewm(span=40,adjust=False,min_periods=40).mean()
        sec=sectors[group].dropna(); se=sec.ewm(span=40,adjust=False,min_periods=40).mean()
        dates=ema.dropna().loc[start:end].index.tolist()
        assert dates==[b['date'] for b in rows]
        armed=[False,False]
        for b in rows:
            t=b['date'];price=p[t];avg=ema[t];eq(b['close'],price);eq(b['ema'],avg)
            ok=t in se and pd.notna(se[t])
            if ok:eq(b['sector_level'],sec[t]);eq(b['sector_ema'],se[t])
            else:assert b['sector_ema'] is None
            for j in range(2):
                if armed[j] and price<avg:events[j][t].append((0,symbol));armed[j]=False
                elif not armed[j] and price>=avg*1.1 and (j or (ok and sec[t]>se[t])):events[j][t].append((1,symbol));armed[j]=True
            count+=1
    for j,curve in enumerate([a['curve'],d['baseline']]):
        cash=2400000; held={}; pnls=[]; orders=0; buys=0
        assert [r['date'] for r in curve]==list(marks.loc[start:end].index)
        for r in curve:
            t=r['date']
            if file=='sector-compound.js':
                budget=0.10*(cash+sum(q*marks.at[t,sym] for sym,(q,_,_) in held.items()))
            for buy,sym in sorted(events[j][t]):
                price=weekly.at[t,sym];before=cash
                if buy:
                    qty=int(budget//price);amount=0
                    if cash+1e-7<budget:status='Insufficient cash'
                    elif qty==0:status='Below one share'
                    else:
                        assert sym not in held
                        status='Bought';amount=qty*price;cash-=amount;held[sym]=(qty,price,t)
                        if not j:
                            lot=a['lots'][buys];assert (lot['symbol'],lot['date'],lot['qty'])==(sym,t,qty);eq(lot['price'],price);eq(lot['amount'],amount);buys+=1
                elif sym in held:
                    qty,entry,date=held.pop(sym);status='Sold';amount=qty*price;cash+=amount;pnl=qty*(price-entry)
                    if not j:
                        trade=a['trades'][len(pnls)];assert (trade['symbol'],trade['entry'],trade['exit'],trade['quantity'])==(sym,date,t,qty)
                        for key,val in dict(average=entry,price=price,pnl=pnl,investment=qty*entry,return_pct=100*(price/entry-1)).items():eq(trade[key],val)
                    pnls.append(pnl)
                else:continue
                if not j:
                    o=a['orders'][orders];assert (o['date'],o['symbol'],o['status'])==(t,sym,status)
                    for k,v in dict(before=before,after=cash,amount=amount).items():eq(o[k],v)
                orders+=1
            value=sum(q*marks.at[t,sym] for sym,(q,p,e) in held.items());cost=sum(q*p for q,p,e in held.values())
            for k,v in dict(equity=cash+value,cash=cash,value=value,cost=cost,realized=sum(pnls),unrealized=value-cost,count=len(held)).items():eq(r[k],v)
        if not j:assert buys==len(a['lots']) and orders==len(a['orders']) and len(pnls)==len(a['trades'])
        summary=d['baselineSummary'] if j else a['summary']
        e=pd.DataFrame(curve);eq(summary['winrate'],100*sum(v>0 for v in pnls)/len(pnls));eq(summary['closed'],len(pnls));eq(summary['drawdown'],100*(e.equity/e.equity.cummax().clip(lower=2400000)-1).min());eq(summary['final'],e.equity.iloc[-1]);eq(summary['cagr'],100*((e.equity.iloc[-1]/2400000)**(365.2425/(pd.Timestamp(end)-pd.Timestamp(start)).days)-1))
        for k,v in dict(profit=e.equity.iloc[-1]-2400000,used=100*e.cost.mean()/2400000,peak=e['count'].max(),wins=sum(p>0 for p in pnls),losses=sum(p<0 for p in pnls)).items():eq(summary[k],v)
        for k,group in [('avgwin',[p for p in pnls if p>0]),('avgloss',[p for p in pnls if p<0])]:
            if group:eq(summary[k],np.mean(group))
            else:assert summary[k] is None
        if not j:
            exits={(r['symbol'],r['entry']):r['exit'] for r in a['trades']}
            assert all(l['exit']==exits.get((l['symbol'],l['date'])) for l in a['lots'])
    reports['sector_five' if file=='sector-five.js' else 'sector_compound' if file=='sector-compound.js' else folder]=dict(stocks=len(m),observations=count,sessions=len(a['curve']),orders=len(a['orders']),purchases=len(a['lots']),closed=len(a['trades']),sha256=hashlib.sha256(blob).hexdigest())
print(reports)
(root/'audit_results.json').write_text(json.dumps(reports,indent=2))
