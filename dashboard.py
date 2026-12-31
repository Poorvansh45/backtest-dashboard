"""Read-only Streamlit browser for published research runs."""
import json
from pathlib import Path
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(page_title="Weekly EMA research",layout="wide")
BASE=Path(__file__).resolve().parent/"outputs"
CATS=["Small-cap","Mid-cap","Large-cap"]
NAMES={"S1":"Full allocation at crossover","S2":"Full allocation at confirmation","S3":"20% initial · 80% confirmation"}
COLORS=["#247062","#688AA8","#B68749"]

@st.cache_data(show_spinner=False)
def read(run,file):
    path=BASE/run/file
    return pd.read_parquet(path) if file.endswith(".parquet") else pd.read_csv(path)

def chart(fig,title,key):
    fig.update_layout(title=title,template="plotly_white",margin=dict(l=10,r=10,t=50,b=15),height=330,
                      legend=dict(orientation="h",y=-.16),hovermode="closest")
    st.plotly_chart(fig,use_container_width=True,key=key,config={"displaylogo":False})

def bars(df,x,y,title,key,color=None):
    chart(px.bar(df,x=x,y=y,color=color,barmode="group",color_discrete_sequence=COLORS),title,key)

def table(df):
    st.dataframe(df,hide_index=True,use_container_width=True)

st.title("Weekly EMA research")
view=st.sidebar.radio("Analysis",["My portfolio","Individual stock research"])
marker=BASE/"latest.json"
if not marker.exists():
    st.info("Waiting for a completed backtest. Run python backtest.py to publish results.")
    st.stop()
try:
    meta=json.loads(marker.read_text())
    run=meta["run"]
    if view=="My portfolio":
        from portfolio_view import show
        show(BASE/run,meta)
        st.stop()
    st.subheader("Independent stock accounts")
    st.caption("These comparisons give each stock its own budget. For trades that competed for the same cash, choose My portfolio.")
    metrics=read(run,"stock_metrics.csv")
    trades=read(run,"completed_trades.csv")
    lots=read(run,"trade_log.csv")
    weekly=read(run,"weekly.parquet")
    equity=read(run,"weekly_equity.parquet")
    annual=read(run,"yearly.csv")
except (KeyError,ValueError,OSError) as err:
    st.warning(f"Saved results are unavailable or incomplete. {err}")
    st.stop()
st.caption(f"{meta['start']} — {meta['end']}   ·   ₹{meta['capital']:,.0f} per stock   ·   {meta['classification']} starting cohorts")
st.caption("Gross results using supplied OHLC. Corporate-action adjustments are unverified. Sunday records belong to the upcoming week.")
counts=metrics.groupby("category").symbol.nunique()
leader=metrics.groupby("scenario").return_pct.mean().idxmax()
for col,(name,value) in zip(st.columns(4),[("Stocks tested",metrics.symbol.nunique())]+[(x,counts.get(x,0)) for x in CATS]):
    col.metric(name,f"{value:,}")
for col,(name,value) in zip(st.columns(4),[("Completed trades",f"{len(trades):,}"),("Highest mean return",leader),("Average CAGR",f"{metrics.cagr.mean():.2f}%"),("Average max drawdown",f"{metrics.max_drawdown.mean():.2f}%")]):
    col.metric(name,value)
st.divider()

def category_view(cat):
    m=metrics[metrics.category==cat]
    if m.empty:
        st.info("No eligible stocks in this cohort.")
        return
    codes=m.symbol.unique()
    best=m.groupby("scenario").return_pct.mean().idxmax()
    st.subheader("Scenario comparison")
    st.caption(f"{cat} · Equal weight per stock · Confirmation at {meta['threshold']:.0%} above the weekly EMA")
    for col,(sc,g) in zip(st.columns(3),m.groupby("scenario")):
        with col.container(border=True):
            st.markdown(f"**{sc} · {NAMES[sc]}**")
            ret=g.return_pct.mean()
            st.markdown(f"## :{'green' if ret>=0 else 'red'}[{ret:+.2f}%]")
            st.caption("Highest mean total return" if sc==best else "Mean total return")
            st.write(f"CAGR  **{g.cagr.mean():.2f}%**  ·  Drawdown  **{g.max_drawdown.mean():.2f}%**")
            st.write(f"Mean win rate  **{g.win_rate.mean():.1f}%**")
            st.write(f"Completed trades  **{g.trades.sum():,}**  ·  Utilization  **{g.utilization.mean():.1f}%**")
    e=equity[equity.symbol.isin(codes)]
    series=e.groupby(["date","scenario"],as_index=False).equity.mean()
    series["Return (%)"]=(series.equity/meta["capital"]-1)*100
    chart(px.line(series,x="date",y="Return (%)",color="scenario",color_discrete_sequence=COLORS),"Cumulative return",cat+"cum")
    with st.expander("Annual returns, drawdown and capital deployment"):
        y=annual[annual.category==cat].groupby(["year","scenario"],as_index=False).return_pct.mean()
        bars(y,"year","return_pct","Calendar-year return (%) · boundary years partial",cat+"years","scenario")
        av=m.groupby("scenario")[["cagr","max_drawdown","utilization"]].mean().rename(columns={"cagr":"CAGR","max_drawdown":"Maximum drawdown","utilization":"Capital utilization"}).reset_index().melt("scenario",var_name="Metric",value_name="Percent")
        bars(av,"Metric","Percent","Mean stock metrics",cat+"risk","scenario")
    st.subheader("Stock analysis")
    c1,c2=st.columns([2,1])
    names=m.drop_duplicates("symbol").set_index("symbol").name
    sym=c1.selectbox("Search stock",sorted(codes),format_func=lambda s:f"{s} · {names[s]}",key=cat+"stock")
    sc=c2.radio("Scenario",list(NAMES),horizontal=True,key=cat+"sc")
    st.caption(f"{sym} · {cat} · {NAMES[sc]}")
    w=weekly[weekly.symbol==sym]
    t=lots[(lots.symbol==sym)&(lots.scenario==sc)]
    fig=go.Figure()
    for field,color in [("close","#364D62"),("ema","#BD8A42")]:
        fig.add_scatter(x=w.session,y=w[field],mode="lines",name="Weekly close" if field=="close" else "40 EMA",line_color=color)
    def points(df,x,y,label,symbol,color):
        fig.add_scatter(x=df[x],y=df[y],mode="markers",name=label,marker=dict(symbol=symbol,color=color,size=8))
    for field,label,marker,color in [("bull","Bullish crossover","triangle-up","#348668"),("bear","Bearish crossover","triangle-down","#B85C52")]:
        points(w[w[field]],"session","close",label,marker,color)
    for leg,g in t.groupby("tranche"):
        points(g,"entry_date","entry_price",leg.title()+" buy","circle-open","#24688F")
    points(t.dropna(subset=["exit_date"]).drop_duplicates("cycle"),"exit_date","exit_price","Exit","x","#A04A42")
    chart(fig,"Weekly close, signals and execution prices",cat+"price")
    chart(px.line(e[(e.symbol==sym)&(e.scenario==sc)],x="date",y="equity",color_discrete_sequence=COLORS),"Equity including cash (₹)",cat+"eq")
    with st.expander("Individual metrics and purchase tranches"):
        table(m[(m.symbol==sym)&(m.scenario==sc)].round(3))
        table(t)
    ranking=m[m.scenario==sc].sort_values("return_pct",ascending=False)
    with st.expander("Stock returns ranking"):
        st.write(f"Best **{ranking.iloc[0].symbol}** {ranking.iloc[0].return_pct:+.2f}%  ·  Worst **{ranking.iloc[-1].symbol}** {ranking.iloc[-1].return_pct:+.2f}%")
        table(ranking[["symbol","name","return_pct","buy_hold_pct","cagr","max_drawdown"]].round(2))
    st.subheader("Completed trades")
    f1,f2,f3=st.columns(3)
    scope=f1.selectbox("Stock scope",["Selected stock","All in category"],key=cat+"scope")
    year=f2.selectbox("Exit year",["All years",*sorted(annual.year.unique())],key=cat+"year")
    outcome=f3.selectbox("Outcome",["All outcomes","Winning","Losing","Break-even"],key=cat+"outcome")
    rows=trades[(trades.category==cat)&(trades.scenario==sc)]
    if scope=="Selected stock": rows=rows[rows.symbol==sym]
    if year!="All years": rows=rows[rows.exit_date.str[:4]==str(year)]
    if outcome!="All outcomes":
        rows=rows[{"Winning":rows.pnl>0,"Losing":rows.pnl<0,"Break-even":rows.pnl==0}[outcome]]
    rows=rows.assign(name=rows.symbol.map(names)).sort_values("exit_date",ascending=False)
    st.caption(f"{len(rows):,} completed round trips · Entry price is quantity-weighted across tranches.")
    table(rows)
    st.download_button("Export filtered trades",rows.to_csv(index=False).encode("utf-8-sig"),f"{cat}_{sc}_trades.csv","text/csv",key=cat+"download")

for tab,cat in zip(st.tabs(CATS),CATS):
    with tab: category_view(cat)

