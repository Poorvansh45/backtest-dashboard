"""Build offline research exports from a completed calculation."""
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak

def comparison(m,keys):
    return m.groupby(keys).agg(stocks=("symbol","nunique"),mean_return=("return_pct","mean"),
        median_return=("return_pct","median"),mean_cagr=("cagr","mean"),median_cagr=("cagr","median"),
        mean_drawdown=("max_drawdown","mean"),mean_win_rate=("win_rate","mean"),completed_trades=("trades","sum"),
        utilization=("utilization","mean"),mean_idle_cash=("average_cash","mean"),buy_hold=("buy_hold_pct","mean")).reset_index()

def export(path,meta):
    m=pd.read_csv(path/"stock_metrics.csv")
    y=pd.read_csv(path/"yearly.csv")
    all_sc=comparison(m,"scenario")
    cats=comparison(m,["category","scenario"])
    by_year=y.pivot_table(index="year",columns="scenario",values="return_pct")
    sheets={"Overall dashboard":all_sc,"Scenario comparison":cats,"Stock comparison":m,
            "Risk metrics":m[["symbol","scenario","max_drawdown","drawdown_days","weekly_volatility","sharpe_zero_rf","worst_trade_pct"]],
            "Year-wise returns":y}
    for cat in ["Small-cap","Mid-cap","Large-cap"]:
        sheets[cat]=m[m.category==cat]
    with pd.ExcelWriter(path/"backtest_summary.xlsx",engine="openpyxl") as writer:
        from openpyxl.styles import PatternFill,Font
        from openpyxl.utils import get_column_letter
        for name,data in sheets.items():
            data.to_excel(writer,sheet_name=name,index=False)
            ws=writer.sheets[name]
            ws.freeze_panes="B2"
            ws.auto_filter.ref=ws.dimensions
            for idx,c in enumerate(ws[1],1):
                c.fill=PatternFill("solid",fgColor="243E48")
                c.font=Font(color="FFFFFF",bold=True)
                ws.column_dimensions[get_column_letter(idx)].width=max(15,len(c.value)+3,32 if c.value=="name" else 0)
            for row in ws.iter_rows(min_row=2):
                for cell in row:
                    if isinstance(cell.value,float): cell.number_format='#,##0.00;[Red](#,##0.00);0.00'
    charts=path/"charts"
    charts.mkdir(exist_ok=True)
    palette=["#28665D","#6386A4","#B68545"]
    def save(ax,name,title,ylabel):
        ax.set(title=title,ylabel=ylabel,xlabel="")
        ax.grid(axis="y",alpha=.2)
        ax.figure.tight_layout()
        ax.figure.savefig(charts/(name+".png"),dpi=130)
        plt.close(ax.figure)
    for key,title in [("mean_drawdown","Mean maximum drawdown"),("mean_cagr","Mean stock CAGR"),("utilization","Mean capital utilization")]:
        ax=all_sc.set_index("scenario")[key].plot.bar(rot=0,color=palette)
        save(ax,key,title,"%")
    save(by_year.plot.bar(color=palette,rot=0),"annual","Calendar-year returns (boundary years partial)","%")
    save(cats.pivot(index="category",columns="scenario",values="mean_return").plot.bar(color=palette,rot=0),"categories","Mean stock return by starting category","%")
    eq=pd.read_parquet(path/"weekly_equity.parquet")
    mean_eq=eq.groupby(["date","scenario"]).equity.mean().unstack()
    save(((mean_eq/meta["capital"]-1)*100).plot(color=palette),"cumulative","Equal initial allocation across stocks","Return (%)")
    stock=m.symbol.min()
    e=eq[eq.symbol==stock].pivot(index="date",columns="scenario",values="equity")
    save(e.plot(color=palette),"equity_example",stock+" | Weekly account value","INR")
    w=pd.read_parquet(path/"weekly.parquet",filters=[("symbol","=",stock)])
    t=pd.read_csv(path/"trade_log.csv",parse_dates=["entry_date","exit_date"])
    for sc in all_sc.scenario:
        ax=w.set_index("session")[["close","ema"]].plot(color=["#344C60","#B68545"])
        for key,marker,color in [("bull","^","#298261"),("bear","v","#AC524E")]:
            q=w[w[key]]
            ax.scatter(q.session,q.close,marker=marker,color=color,label=key,s=16)
        trades=t[(t.symbol==stock)&(t.scenario==sc)]
        for label,g in trades.groupby("tranche"):
            ax.scatter(g.entry_date,g.entry_price,marker="o",label=label,s=20)
        ax.scatter(trades.exit_date,trades.exit_price,marker="x",label="exit",s=20)
        ax.legend(fontsize=8)
        save(ax,"signals_"+sc,stock+" | "+sc+" signals and fills","CSV price (INR)")
        rank=m[m.scenario==sc].set_index("symbol").return_pct.sort_values()
        save(pd.concat([rank.head(5),rank.tail(5)]).plot.barh(color="#527D79"),"ranking_"+sc,sc+" | Return extremes","Stock")
    styles=getSampleStyleSheet()
    story=[]
    def para(txt,style="BodyText"):
        story.extend([Paragraph(txt,styles[style]),Spacer(1,7)])
    def grid(headers,rows):
        table=Table([headers]+rows,hAlign="LEFT",repeatRows=1)
        table.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#243E48")),("TEXTCOLOR",(0,0),(-1,0),colors.white),
            ("FONTNAME",(0,0),(-1,0),"Helvetica-Bold"),("FONTSIZE",(0,0),(-1,-1),9),("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.white,colors.HexColor("#F0F5F4")])]))
        story.extend([table,Spacer(1,10)])
    para("Weekly 40 EMA research","Title")
    para(f"{meta['start']} to {meta['end']} | {meta['eligible']:,} stocks | INR {meta['capital']:,.0f} per stock and scenario.")
    para("Immediate entry versus confirmation","Heading2")
    grid(["Scenario","Mean return","Mean CAGR","Mean max DD","Utilization","Mean idle INR"],[[r.scenario]+[f"{v:.2f}%" for v in [r.mean_return,r.mean_cagr,r.mean_drawdown,r.utilization]]+[f"{r.mean_idle_cash:,.0f}"] for r in all_sc.itertuples()])
    s=all_sc.set_index("scenario")
    para(f"Immediate deployment (S1) minus full confirmation (S2) produced a {s.at['S1','mean_return']-s.at['S2','mean_return']:+.2f} percentage-point difference in mean return. Staggered entry (S3) changed return by {s.at['S3','mean_return']-s.at['S1','mean_return']:+.2f} points and signed drawdown by {s.at['S3','mean_drawdown']-s.at['S1','mean_drawdown']:+.2f} points versus S1. A less negative drawdown indicates a shallower loss.")
    para(f"Equal-stock mean buy-and-hold return was {m.buy_hold_pct.mean():.2f}%. Each account bought whole shares at the first observed open and held through the same terminal close.")
    para("Results by starting market cap","Heading2")
    grid(["Category","Stocks","S1 return","S2 return","S3 return","Leader"],[[cat,str(g.stocks.iloc[0])]+[f"{v:.2f}%" for v in g.mean_return]+[g.loc[g.mean_return.idxmax(),'scenario']] for cat,g in cats.groupby("category")])
    para("Calendar-year mean returns","Heading2")
    grid(["Year",*by_year.columns],[[str(yr)]+[f"{v:.2f}%" for v in vals] for yr,vals in by_year.iterrows()])
    para("First and last years cover only the dates inside the study. Each return uses the preceding year-end equity or initial allocation. Annual results include open positions.")
    story.append(PageBreak())
    para("Stock outcomes and methodology","Title")
    for sc,g in m.groupby("scenario"):
        hi=g.loc[g.return_pct.idxmax()]
        lo=g.loc[g.return_pct.idxmin()]
        risk=g.loc[g.max_drawdown.idxmin()]
        para(f"{sc}: highest return {hi.symbol} ({hi.return_pct:.2f}%), lowest return {lo.symbol} ({lo.return_pct:.2f}%), deepest equity drawdown {risk.symbol} ({risk.max_drawdown:.2f}%). Positive mean calendar periods: {(by_year[sc]>0).sum()} of {len(by_year)}.")
    para("Execution and valuation","Heading2")
    para("Every stock starts flat. The weekly close must cross above its recursive 40-week EMA. S1 buys immediately after confirmation. S2 waits for the threshold. S3 buys 20% then 80%. A close below the EMA cancels pending deployment and signals liquidation. Orders fill at the next positive-volume source open. Whole-share budgets use initial capital, capped by remaining cash. Open trades are marked through the final close.")
    para("Sunday observations start the upcoming trading week. Saturday observations stay with the preceding Friday. Raw dates are retained. The incomplete terminal week contributes valuations only. At least 40 prior weekly closes are required. Drawdown uses daily marked equity, including idle cash. Round trips combine staggered purchases. Zero-return trades count in the win-rate denominator.")
    para("Coverage and limitations","Heading2")
    para("Starting classifications use the AMFI six months ended June 2022, matched by exact NSE symbol. Symbols without a verified match, invalid data, insufficient warm-up, missing endpoint observations or missing full weeks are recorded in the audit. Fixed starting cohorts and endpoint coverage introduce selection and survivorship effects.")
    para("The CSV provides one OHLC series. Its adjustment history and official execution-date correspondence cannot be independently reconciled. No separate dividends, costs, taxes, interest or slippage are modeled. Returns are gross, source-price simulations. The supplied NIFTY index has no verified total-return series. No NIFTY TRI comparison is available.")
    SimpleDocTemplate(str(path/"final_research_report.pdf"),topMargin=38,bottomMargin=38).build(story)
