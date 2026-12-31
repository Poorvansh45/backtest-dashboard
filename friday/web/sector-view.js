'use strict';
function displayStrategy(d){
 const a=d.account, s=a.summary, stocks=Object.keys(d.history).sort();
 const chart=(id,traces,pick)=>plot(id,traces,{showlegend:true,legend:{orientation:'h'},margin:{l:64,r:14,t:12,b:44}},pick);
 const signalRows=a.orders.filter(o=>o.status==='Bought'||o.status==='Sold');
 const balances=row=>{el('balance').textContent=row.date+' · Holdings '+row.count+' · Cash '+money(row.cash)+' · Realized P&L '+money(row.realized)+' · Open P&L '+money(row.unrealized)};
 el('content').hidden=false;
 el('period').textContent=a.curve[0].date+' to '+a.curve.at(-1).date+' · Both portfolios use identical dates and position sizing.';
 cards('kpis',[['Ending value',money(s.final)],['Period return',pct(100*s.profit/2400000)],['Max drawdown',pct(s.drawdown)],['Closed trades',s.closed],['Profitable / losing',s.wins+' / '+s.losses],['Win rate',pct(s.winrate)]]);
 chart('growth',[line(a.curve,'date','equity','Sector confirmed','#226750'),line(d.baseline,'date','equity','Stock only','#8c8375')],p=>{const r=a.curve.find(v=>v.date===String(p.x).slice(0,10));if(r)balances(r)});
 plot('outcomeChart',[{type:'pie',hole:0.65,labels:['Profitable','Losing','Break-even'],values:[s.wins,s.losses,s.closed-s.wins-s.losses],marker:{colors:['#236455','#aa493d','#adb8ae']},textinfo:'value'}],{height:245,margin:{t:12,b:12,l:12,r:12}});
 balances(a.curve.at(-1));
 table('comparison',[['Sector confirmed',s],['Stock only',d.baselineSummary]].map(([rule,v])=>({rule,end:money(v.final),growth:pct(v.cagr),dd:pct(v.drawdown),trades:v.closed,peak:v.peak})),{rule:'Entry rule',end:'Ending value',growth:'CAGR',dd:'Max drawdown',trades:'Closed trades',peak:'Peak holdings'});
 el('symbols').replaceChildren(...stocks.map(symbol=>new Option(symbol,symbol)));
 function audit(){
  const symbol=el('symbol').value, b=d.history[symbol]?.find(x=>x.date===el('week').value);
  if(!b)return;
  const stockOK=b.close>=1.1*b.ema;
  const sectorOK=b.sector_ema==null?'unavailable':b.sector_level>b.sector_ema?'pass':'below or at EMA';
  const order=a.orders.find(o=>o.symbol===symbol&&o.date===b.date);
  el('audit').textContent=b.date+' · Stock ₹'+num(b.close)+' / entry threshold ₹'+num(1.1*b.ema)+' ('+(stockOK?'pass':'below threshold')+') · Sector '+(b.sector_level==null?'unavailable':num(b.sector_level)+' / EMA '+num(b.sector_ema))+' ('+sectorOK+') · '+(order?.status||'No order');
 }
 function inspect(symbol,date){
  const bars=d.history[symbol];
  if(!bars?.length){el('audit').textContent='Choose a listed stock with weekly prices.';el('week').replaceChildren();for(const id of ['price','sectorPrice'])Plotly.purge(id);el('stockLabel').textContent='';el('sectorLabel').textContent='';return}
  el('symbol').value=symbol;
  el('week').replaceChildren(...bars.map(b=>new Option(b.date,b.date)));
  el('week').value=date||bars.at(-1).date;
  el('stockLabel').textContent=symbol+' · Stock price';
  el('sectorLabel').textContent=d.mapping[symbol]+(location.pathname.endsWith('official-sector.html')?' · Official index':' · Sector proxy');
  const pick=p=>{el('week').value=String(p.x).slice(0,10);audit()};
  const traces=[line(bars,'date','close','Stock','#236455'),line(bars,'date','ema','40 EMA','#887763'),line(bars.map(b=>({...b,threshold:b.ema*1.1})),'date','threshold','Entry threshold','#849eae')];
  for(const status of ['Bought','Sold']){
   const orders=signalRows.filter(o=>o.symbol===symbol&&o.status===status);
   traces.push({name:status,mode:'markers',x:orders.map(o=>o.date),y:orders.map(o=>bars.find(b=>b.date===o.date).close),marker:{size:10,symbol:status==='Bought'?'triangle-up':'x',color:status==='Bought'?'#237252':'#aa493d'}});
  }
  chart('price',traces,pick);
  chart('sectorPrice',[line(bars,'date','sector_level','Sector level','#355c78'),line(bars,'date','sector_ema','40 EMA','#887763')],pick);
  audit();
 }
 el('symbol').onchange=()=>inspect(el('symbol').value.trim().toUpperCase());
 el('week').onchange=audit;
 const cols={symbol:'Stock',entry:'Entry date',exit:'Exit date',average:'Avg buy ₹',price:'Exit ₹',quantity:'Shares',investment:'Invested ₹',pnl:'P&L ₹',return_pct:'Return %'};
 function ledger(){
  const view=el('view').value, closed=view==='Completed trades';
  el('outcome').disabled=!closed;
  const outcome=el('outcome').value;
  const rows=(closed?a.trades:view==='Open positions'?a.lots.filter(l=>!l.exit):a.orders).filter(r=>r.symbol.includes(el('filter').value.trim().toUpperCase())&&(!closed||outcome==='All'||(outcome==='Profit'?r.pnl>0:outcome==='Loss'?r.pnl<0:r.pnl===0)));
  const fields=closed?cols:view==='Open positions'?{symbol:'Stock',date:'Bought on',price:'Buy ₹',qty:'Shares',amount:'Cost ₹'}:{symbol:'Stock',date:'Date',order:'Signal',status:'Outcome',requested:'Budget ₹',amount:'Filled ₹',after:'Cash after ₹'};
  table('rows',rows,fields);
  el('count').textContent=rows.length+' records · Select a row to inspect the signal on its entry or order date.';
  el('rows').querySelectorAll('tbody tr').forEach((tr,i)=>tr.onclick=()=>{inspect(rows[i].symbol,rows[i].entry||rows[i].date);el('signals').scrollIntoView()});
  el('csv').onclick=()=>exportRows(rows,fields,'sector_'+view+'.csv');
 }
 for(const id of ['view','filter','outcome'])el(id).oninput=ledger;
 setupScan(d,inspect);
 ledger();inspect(a.lots[0].symbol,a.lots[0].date);
 el('load').hidden=true;
}
function renderAllocation(){
 const compound=el('allocationCase')?.value==='compound';
 const five=el('allocationCase')?.value==='5';
 if(el('budgetLabel'))el('budgetLabel').textContent=compound?'10% of current portfolio value per new stock (cash + marked holdings)':five?'₹1.2 lakh per stock (5% of starting capital)':'₹2.4 lakh per stock (10% of starting capital)';
 displayStrategy(compound?window.sectorCompound:five?window.sectorFive:window.sectorResearch);
}
if(el('allocationCase'))el('allocationCase').onchange=renderAllocation;
try{renderAllocation()}catch(e){el('load').textContent='Saved strategy results unavailable. '+e.message}
