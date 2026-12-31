"""Portfolio overview, cash usage and executed trade explorer."""
from pathlib import Path
import pandas as pd
import plotly.express as px
import streamlit as st

LABELS={"S1":"Buy at crossover","S2":"Wait for confirmation","S3":"Buy in two stages"}
def money(v):
    digits=str(int(round(abs(v))))
    head,tail=digits[:-3],digits[-3:]
    groups=[]
    while head:
        groups.insert(0,head[-2:])
        head=head[:-2]
    return ("-" if v<0 else "")+"\u20b9"+",".join(groups+[tail])

@st.cache_data(show_spinner=False)
def load(folder,name):
    return pd.read_csv(folder/name)

def show(path,meta):
    pointer=path/"portfolio_current.txt"
    if not pointer.exists():
        st.info("Portfolio results are pending. Run python portfolio.py to calculate the shared account.")
        return
    base=path/pointer.read_text().strip()
    try:
        summary=load(base,"summary.csv").set_index("scenario")
        equity=load(base,"equity.csv")
        trades=load(base,"trades.csv")
        skips=load(base,"skipped.csv")
        lots=load(base,"purchases.csv")
    except (ValueError,OSError) as error:
        st.warning(f"Portfolio files could not be loaded. {error}")
        return
    first=summary.iloc[0]
    st.caption(f"{meta['start']} to {meta['end']}  |  {meta['eligible']:,} eligible stocks")
    st.write(f"Start with **{money(first.initial_capital)}**. Hold up to **{int(first.slots)} stocks**, with **{money(first.slot_budget)}** set aside for each. An exit releases that stock's remaining cash and sale proceeds.")
    sc=st.radio("Choose an entry rule",list(LABELS),format_func=lambda k:f"{k}  |  {LABELS[k]}",horizontal=True)
    r=summary.loc[sc]
    explanation={"S1":"Invest the slot after a weekly close crosses above the 40-week moving average.",
                 "S2":f"After a crossover, wait for a close {meta['threshold']:.0%} above the moving average before reserving a slot.",
                 "S3":f"Buy with 20% at the crossover. Keep the other 80% reserved for this stock until confirmation or exit."}
    st.caption(explanation[sc]+" Orders fill at the next available recorded open.")
    for col,(label,value) in zip(st.columns(4),[("Ending value",money(r.final_equity)),("Total profit / loss",money(r.final_equity-r.initial_capital)),("Total return",f"{r.return_pct:+.1f}%"),("Largest drawdown",f"{r.max_drawdown:.1f}%")]):
        col.metric(label,value,border=True)
    st.subheader("Trade results")
    for col,(label,value) in zip(st.columns(4),[("Completed trades",int(r.trades)),("Profitable",int(r.wins)),("Loss-making",int(r.losses)),("Win rate",f"{r.win_rate:.1f}%" if r.trades else "N/A")]):
        col.metric(label,value)
    st.caption(f"{int(r.wins)} profitable out of {int(r.trades)} closed trades. {int(r.trades-r.wins-r.losses)} broke even. {int(r.open_positions)} positions remained open on the final date. Staggered purchases count as one trade on exit.")
    e=equity[equity.scenario==sc]
    last=e.iloc[-1]
    overview,history,compare=st.tabs(["Account & cash","Trade history","Compare entry rules"])
    with overview:
        fig=px.line(e,x="date",y="equity",labels={"date":"","equity":"Account value (INR)"},color_discrete_sequence=["#287463"])
        fig.add_hline(y=r.initial_capital,line_dash="dot",annotation_text="Starting capital")
        fig.update_layout(title="Portfolio value over time",height=330,margin=dict(t=50,b=15,l=10,r=10))
        st.plotly_chart(fig,use_container_width=True)
        st.subheader("Where the money ended up")
        for col,(label,key) in zip(st.columns(3),[("Available for new stocks","free"),("Cash held for open stocks","reserved"),("Value of shares held","market_value")]):
            col.metric(label,money(last[key]))
        st.caption(f"These amounts add up to {money(last.equity)}. A new stock needs a free slot and the full {money(r.slot_budget)} in available cash.")
        with st.expander(f"Open positions ({int(r.open_positions)})"):
            opened=lots[(lots.scenario==sc)&lots.exit_date.isna()]
            st.dataframe(opened.groupby("symbol",as_index=False).agg(Shares=("quantity","sum"),Cost=("investment","sum")),hide_index=True)
        with st.expander(f"Skipped entry signals ({int(r.skipped):,})"):
            skipped=skips[skips.scenario==sc]
            st.caption("A missed entry waits for a fresh cycle. At the same open, exits release cash first. Earlier signals have priority, then alphabetical symbol order.")
            st.dataframe(skipped[["date","symbol","reason"]],hide_index=True,use_container_width=True)
    with history:
        history_rows=trades[trades.scenario==sc]
        cat,symbol,year,outcome=st.columns(4)
        category=cat.selectbox("Market cap",["All",*sorted(history_rows.category.unique())])
        if category!="All": history_rows=history_rows[history_rows.category==category]
        stock=symbol.selectbox("Stock",["All",*sorted(history_rows.symbol.unique())])
        if stock!="All": history_rows=history_rows[history_rows.symbol==stock]
        years=history_rows.exit_date.astype(str).str[:4]
        yr=year.selectbox("Exit year",["All",*sorted(years.unique())])
        if yr!="All": history_rows=history_rows[years==yr]
        choice=outcome.selectbox("Outcome",["All","Profit","Loss","Break-even"])
        if choice!="All":
            p=history_rows.pnl
            history_rows=history_rows[{"Profit":p>0,"Loss":p<0,"Break-even":p==0}[choice]]
        names=load(path,"stock_metrics.csv").drop_duplicates("symbol").set_index("symbol").name
        history_rows=history_rows.assign(name=history_rows.symbol.map(names)).sort_values("exit_date",ascending=False)
        cols={"symbol":"Stock","name":"Company","category":"Market cap","scenario":"Rule","entry_signal":"Buy signal","entry_date":"Bought on","entry_price":"Avg. buy price","exit_signal":"Sell signal","exit_date":"Sold on","exit_price":"Sell price","investment":"Amount invested","pnl":"Profit / loss","return_pct":"Return (%)","holding_days":"Days held"}
        display=history_rows[list(cols)].rename(columns=cols)
        st.caption(f"{len(display)} matching closed trades")
        st.dataframe(display,hide_index=True,use_container_width=True)
        st.download_button("Download filtered CSV",display.to_csv(index=False).encode("utf-8-sig"),f"portfolio_{sc}_trades.csv","text/csv")
    with compare:
        best=summary.final_equity.idxmax()
        st.write(f"**{LABELS[best]} ({best})** finished with the highest account value, **{money(summary.loc[best,'final_equity'])}**.")
        cols={"final_equity":"Ending INR","return_pct":"Return %","cagr":"CAGR %","max_drawdown":"Drawdown %","trades":"Closed trades","wins":"Profitable","losses":"Loss-making","win_rate":"Win %","utilization":"Capital used %"}
        st.dataframe(summary[list(cols)].rename(columns=cols).round(2),use_container_width=True)
        st.caption("Each rule starts with the same capital in a separate simulation. CAGR is annualized growth. Drawdown is the largest fall from a previous account high.")
    st.caption("Gross results before costs and taxes. The CSV's corporate-action adjustment basis is unverified.")

