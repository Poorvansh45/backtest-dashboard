"""Friday-close snapshot study. Run from any directory."""
from pathlib import Path
import json, math, shutil, uuid
import numpy as np
import pandas as pd
import pandas_market_calendars as calendars
from plotly.offline import get_plotlyjs
ROOT=Path(__file__).resolve().parent
CAPITAL=1200000
POSITION_FRACTION=0.10
def jsonrows(df):
    return json.loads(df.to_json(orient="records",double_precision=8))
def weekends(sessions,end):
    regular=sessions[sessions.weekday<5]
    last=pd.Series(regular,index=regular.to_period("W-FRI")).groupby(level=0).last()
    return last[last.index.end_time.normalize()<=end]

def decide(price,avg,prev,prevema,armed,confirmed):
    actions=[]
    if price<avg:
        if armed: actions.append('exit')
        armed=confirmed=False
    if price>avg and prev<=prevema and not armed:
        armed=True
        actions.append('initial')
    if armed and not confirmed and (price>=avg*1.10 or math.isclose(price,avg*1.10,rel_tol=1e-14)):
        confirmed=True
        actions.append('add')
    return actions,armed,confirmed

def run_account(sc,days,closes,signals,compound=False,limit_full_entries=True,fixed_budget=None,initial_capital=CAPITAL):
    cash=initial_capital
    positions={}; lots=[]; ledger=[]; curve=[]; trades=[]
    for day in days:
        sizing_capital=initial_capital
        if compound:
            sizing_capital=cash+sum(closes.at[day,s]*sum(l["qty"] for l in group) for s,group in positions.items())
        budget=sizing_capital*POSITION_FRACTION if fixed_budget is None else fixed_budget
        rows=signals.get(day,[])
        for s,kind in sorted(rows,key=lambda a:(a[1]!="exit",a[0],a[1]=="add")):
            old=cash
            price=closes.at[day,s]
            if kind=="exit":
                if s not in positions: continue
                group=positions.pop(s)
                cost=sum(x["amount"] for x in group)
                qty=sum(x["qty"] for x in group)
                cash+=qty*price
                trades.append(dict(symbol=s,entry=group[0]["date"],exit=day,average=cost/qty,price=price,quantity=qty,investment=cost,pnl=qty*price-cost,return_pct=100*(qty*price/cost-1)))
                for lot in group:lot["exit"]=day
                status="Sold"; requested=0; amount=qty*price
            else:
                if sc=="S1" and kind=="add" or sc=="S2" and kind=="initial":continue
                if sc=="S3" and kind=="add" and s not in positions:continue
                requested=budget if sc!="S3" else budget*(.2 if kind=="initial" else .8)
                qty=math.floor(requested/price)
                amount=0
                if limit_full_entries and sc!="S3" and len(positions)>=10:status="Ten holdings open"
                elif cash+1e-7<requested:status="Insufficient cash"
                elif qty<1:status="Below one share"
                else:
                    group=positions.setdefault(s,[])
                    assert not any(x["kind"]==kind for x in group)
                    amount=qty*price; cash-=amount
                    lot=dict(date=day,symbol=s,kind=kind,qty=qty,price=price,amount=amount,exit=None)
                    group.append(lot);lots.append(lot);status="Bought"
            ledger.append(dict(date=day,week_ending=str(pd.Timestamp(day).to_period("W-FRI").end_time.date()),symbol=s,order=kind,status=status,requested=requested,before=old,amount=amount,after=cash))
        cost=sum(l["amount"] for g in positions.values() for l in g)
        value=sum(closes.at[day,s]*sum(l["qty"] for l in g) for s,g in positions.items())
        realized=sum(t["pnl"] for t in trades)
        assert cash>=-1e-6 and abs(cash+value-initial_capital-realized-value+cost)<1e-5
        curve.append(dict(date=day,equity=cash+value,cash=cash,cost=cost,value=value,realized=realized,unrealized=value-cost,count=len(positions)))
    e=pd.DataFrame(curve); pnl=pd.Series([t["pnl"] for t in trades],dtype=float)
    years=(pd.Timestamp(days[-1])-pd.Timestamp(days[0])).days/365.2425
    summary=dict(final=e.equity.iloc[-1],profit=e.equity.iloc[-1]-initial_capital,cagr=100*((e.equity.iloc[-1]/initial_capital)**(1/years)-1),drawdown=100*(e.equity/e.equity.cummax().clip(lower=initial_capital)-1).min(),used=100*e.cost.mean()/initial_capital,closed=len(pnl),wins=int((pnl>0).sum()),losses=int((pnl<0).sum()),winrate=100*(pnl>0).mean() if len(pnl) else None,avgwin=pnl[pnl>0].mean(),avgloss=pnl[pnl<0].mean(),peak=int(e['count'].max()))
    return dict(summary=summary,curve=curve,lots=lots,trades=trades,orders=ledger)

def main():
    root=ROOT/'web';root.mkdir(exist_ok=True)
    out=ROOT/'runs'/uuid.uuid4().hex;out.mkdir(parents=True)
    ref=pd.read_csv(ROOT/'constituents.csv').set_index('symbol',verify_integrity=True)
    assert ref.groupby('index').size().tolist()==[100,100]
    d=pd.read_csv(ROOT.parent/'Stock_Data.csv',usecols=['date','symbol','close','volume'],parse_dates=['date'])
    d=d[d.symbol.isin(ref.index)|d.symbol.eq('^NSEI')].copy()
    d['source']=d.date
    d.loc[d.date<'2026-07-13','date']+=pd.Timedelta(days=1)
    overlap=d[d.duplicated(['date','symbol'],False)]
    overlap.to_csv(out/'overlap.csv',index=False)
    d=d.sort_values('source').drop_duplicates(['date','symbol'],keep='last')
    sessions=pd.DatetimeIndex(d[d.symbol=='^NSEI'].date.unique()).sort_values()
    end=sessions.max(); start=end-pd.DateOffset(years=4)
    regular=calendars.get_calendar('NSE').valid_days(sessions.min(),end).tz_localize(None)
    audit=pd.DataFrame({'session':sessions.union(regular)})
    audit['index_observed']=audit.session.isin(sessions);audit['calendar_listed']=audit.session.isin(regular)
    audit.to_csv(out/'calendar.csv',index=False)
    # Only observed index sessions generate fills. Weekday special sessions are included.
    last=weekends(sessions,end)
    prices=d[(d.volume>0)&(d.close>0)&d.symbol.isin(ref.index)].pivot(index='date',columns='symbol',values='close').reindex(index=sessions,columns=ref.index)
    weekly=prices.reindex(pd.DatetimeIndex(last))
    events={};charts={};coverage=[]
    for s,series in weekly.items():
        v=series.dropna();ema=v.ewm(span=40,adjust=False,min_periods=40).mean()
        armed=confirmed=False; history=[]
        prev=prevema=np.nan
        for dt,price in v.items():
            avg=ema.at[dt];day=str(dt.date())
            if dt>=start and pd.notna(avg):
                queue=events.setdefault(day,[])
                actions,armed,confirmed=decide(price,avg,prev,prevema,armed,confirmed)
                queue.extend((s,kind) for kind in actions)
                history.append(dict(date=day,close=price,ema=avg))
            prev,prevema=price,avg
        charts[s]=history
        coverage.append(dict(symbol=s,index=ref.at[s,'index'],eligible_weeks=len(history),missing_weekly_closes=int(series[series.index>=start].isna().sum())))
    pd.DataFrame(coverage).to_csv(out/'coverage.csv',index=False)
    marks=prices.ffill().loc[start:end];marks.index=marks.index.strftime('%Y-%m-%d')
    data=dict(names=ref.to_dict('index'),weekly=charts)
    fixed_budgets={'fixed50k':50_000,'fixed100k':100_000,'fixed110k':110_000,'fixed130k':130_000,'fixed100k25L':100_000,'fixed12L24L':1_200_000}
    for key in ['scenarios','compounding','uncapped',*fixed_budgets]:
        data[key]={}
        folder=out if key=='scenarios' else out/key
        folder.mkdir(exist_ok=True)
        for sc in ['S1','S2','S3']:
            book=run_account(sc,marks.index,marks,events,compound=key=='compounding',limit_full_entries=key in ('scenarios','compounding'),
                             fixed_budget=fixed_budgets.get(key),initial_capital={'fixed100k25L':2_500_000,'fixed12L24L':2_400_000}.get(key,CAPITAL))
            for k in ['curve','lots','trades','orders']:
                pd.DataFrame(book[k]).to_csv(folder/f'{sc}_{k}.csv',index=False)
            data[key][sc]=book
        summaries=pd.DataFrame({sc:b['summary'] for sc,b in data[key].items()}).T
        summaries.to_csv(folder/'comparison.csv')
        print(key,summaries.to_string())
    (out/'results.json').write_text(json.dumps(data,allow_nan=False,separators=(',',':')),encoding='utf8')
    (root/'plotly.min.js').write_text(get_plotlyjs(),encoding='utf8')
    shutil.copyfile(out/'results.json',root/'results.tmp');(root/'results.tmp').replace(root/'results.json')
    (root/'saved.tmp').write_text('window.savedResearch='+ (out/'results.json').read_text(encoding='utf8')+';',encoding='utf8')
    (root/'saved.tmp').replace(root/'saved.js')
if __name__=='__main__':main()

