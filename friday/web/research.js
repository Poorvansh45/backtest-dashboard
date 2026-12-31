const labels={S1:'S1 · Full at crossover',S2:'S2 · Full at confirmation',S3:'S3 · 20% then 80%'};
let data,book,rule='S3',filteredTrades=[],filteredOrders=[];
const tradeCols={symbol:'Stock',sector:'Sector',entry:'Bought on',exit:'Sold on',average:'Avg buy ₹',price:'Exit ₹',quantity:'Shares',investment:'Investment ₹',pnl:'P&L ₹',return_pct:'Return %'};
const orderCols={date:'Session',week_ending:'Week ending',symbol:'Stock',sector:'Sector',order:'Order',status:'Result',requested:'Requested ₹',before:'Cash before ₹',amount:'Filled ₹',after:'Cash after ₹'};
function pin(date){
 const row=book.curve.find(r=>r.date===date);if(!row)return;
 el('pin').value=date;el('asof').textContent='Account on '+date;
 cards('balances',[['Available cash',money(row.cash)],['Invested cost',money(row.cost)],['Shares at close',money(row.value)],['Total equity',money(row.equity)]]);
 const held={};for(const l of book.lots.filter(l=>l.date<=date&&(!l.exit||l.exit>date))){
 const h=held[l.symbol]??={symbol:l.symbol,name:data.names[l.symbol].name,sector:data.names[l.symbol].sector,entry:l.date,qty:0,cost:0};h.qty+=l.qty;h.cost+=l.amount}
 table('holdings',Object.values(held),{symbol:'Stock',name:'Company',sector:'Sector',entry:'Held since',qty:'Shares',cost:'Invested ₹'});
 const monday=new Date(date+'T12:00:00Z');monday.setUTCDate(monday.getUTCDate()-(monday.getUTCDay()+6)%7);
 table('activity',book.orders.filter(o=>o.date>=monday.toISOString().slice(0,10)&&o.date<=date),orderCols);
}
function inspect(s,entry){
 el('stockTitle').textContent=s?s+' · '+data.names[s].name+' / '+data.names[s].sector:'No holding selected';
 const w=data.weekly[s]||[],ls=book.lots.filter(l=>l.symbol===s);
 const selected=ls.find(l=>l.date===entry),exit=selected?.exit;
 const trades=book.trades.filter(t=>t.symbol===s);
 function dots(rows,x,y,name,symbol,color){return {mode:'markers',x:rows.map(r=>r[x]),y:rows.map(r=>r[y]),name,marker:{symbol,color,size:9}}}
 plot('price',[line(w,'date','close','Weekly close','#224b51'),line(w,'date','ema','40 EMA','#b58c38'),...['initial','add'].map((k,i)=>dots(ls.filter(l=>l.kind===k),'date','price',k==='add'?'Confirmation buy':'Initial buy','triangle-up',i?'#256586':'#39946b')),dots(trades,'exit','price','Exit','x','#ab5148')],{showlegend:true,legend:{orientation:'h'}});
 const trade=trades.find(t=>t.entry===entry);
 el('cycleResult').textContent=selected?(trade?'Closed '+trade.exit+'  |  '+num((Date.parse(trade.exit)-Date.parse(entry))/86400000)+' days held  |  P&L '+money(trade.pnl)+' ('+pct(trade.return_pct)+')  |  Weighted entry '+money(trade.average):'Open through '+book.curve.at(-1).date):'';
 table('cycle',selected?ls.filter(l=>l.date>=entry&&l.exit===exit):[],{date:'Purchased',kind:'Tranche',qty:'Shares',price:'Buy price ₹',amount:'Amount ₹',exit:'Sold on'});
}
function sectorRanks(index,year){
 const totals=new Map();
 for(const trade of book.trades){
  if(index!=='Both indices' && data.names[trade.symbol].index!==index)continue;
  if(year!=='All years' && !trade.exit.startsWith(year))continue;
  const row=totals.get(trade.sector)||{sector:trade.sector,pnl:0,count:0};
  row.pnl+=trade.pnl;
  row.count++;
  totals.set(trade.sector,row);
 }
 const ranked=[...totals.values()].sort((a,b)=>b.pnl-a.pnl||a.sector.localeCompare(b.sector));
 el('sectorScope').textContent=rule+' / '+index+' / '+year+' | Top five by total closed-trade P&L, after combining gains and losses. Year uses the exit date.';
 function show(id,rows,empty){
  if(!rows.length){el(id).innerHTML='<p class="muted">'+empty+'</p>';return}
  table(id,rows.map(r=>({...r,amount:(r.pnl>0?'+':'')+money(r.pnl)})),{sector:'Sector',amount:'Net P&L',count:'Closed trades'});
 }
 show('sectorGains',ranked.filter(r=>r.pnl>0).slice(0,5),'No sector ended in profit.');
 show('sectorLosses',ranked.filter(r=>r.pnl<0).reverse().slice(0,5),'No sector ended in loss.');
}
function filter(){
 const yr=el('year').value,q=el('query').value.trim().toUpperCase(),idx=el('category').value;
 const matches=s=>(idx==='Both indices'||data.names[s].index===idx)&&s.includes(q)&&(!el('sector').value||data.names[s].sector===el('sector').value);
 sectorRanks(idx,yr);
 const inYear=d=>yr==='All years'||d.startsWith(yr);
 const cycles=[],ends=book.curve.at(-1).date;
 for(const l of book.lots){if(!matches(l.symbol))continue;
 if(l.kind==='add'&&rule==='S3')continue;
 if(yr!=='All years'&&(l.date>yr+'-12-31'||(l.exit||ends)<yr+'-01-01'))continue;
 cycles.push(l)}
 const x=[],y=[],ids=[],mx=[],my=[],mc=[],ms=[],md=[];
 function marker(date,l,symbol,color){mx.push(date);my.push(l.symbol);ms.push(symbol);mc.push(color);md.push([l.symbol,l.date])}
 const additions=new Map(book.lots.filter(l=>l.kind==='add').map(l=>[l.symbol+'|'+l.exit,l]));
 for(const l of cycles){x.push(l.date,l.exit||ends,null);y.push(l.symbol,l.symbol,null);ids.push([l.symbol,l.date],[l.symbol,l.date],null);
 marker(l.date,l,'triangle-up','#23785c');const a=additions.get(l.symbol+'|'+l.exit);
 if(a&&a.date>=l.date&&rule==='S3')marker(a.date,l,'diamond','#33699b');
 if(l.exit)marker(l.exit,l,'x','#ab5148')}
 plot('timeline',[{mode:'lines',x,y,customdata:ids,line:{color:'#789b91',width:5},connectgaps:false},{mode:'markers',x:mx,y:my,customdata:md,marker:{symbol:ms,color:mc,size:8}}],{height:Math.max(230,new Set(cycles.map(l=>l.symbol)).size*19+45),margin:{l:120,r:18,t:10,b:40}},pt=>{if(pt.customdata)inspect(...pt.customdata)});
 inspect(cycles[0]?.symbol,cycles[0]?.date);
 const outcome=el('outcome').value;
 filteredTrades=book.trades.filter(t=>matches(t.symbol)&&inYear(t.exit)&&(outcome==='All'||(outcome==='Profit'?t.pnl>0:outcome==='Loss'?t.pnl<0:t.pnl===0))).reverse();
 filteredOrders=book.orders.filter(o=>matches(o.symbol)&&inYear(o.date)).reverse();
 table('trades',filteredTrades,tradeCols);table('orders',filteredOrders,orderCols);
}
function render(){
 const compound=el('case').value==='compounding';
 const scenarios=data[el('case').value];
 const fixedBudget={fixed50k:50000,fixed100k:100000,fixed110k:110000,fixed130k:130000,fixed100k25L:100000,fixed12L24L:1200000}[el('case').value];
 el('sizingNote').textContent=fixedBudget?'Fixed budget: '+money(fixedBudget)+' per stock. S3 buys '+money(fixedBudget*.2)+' first and '+money(fixedBudget*.8)+' on confirmation. No holdings limit; orders require sufficient cash.':el('case').value==='uncapped'?'Fixed stock budget: 10% of starting capital. Any number of holdings can open while cash covers the order. S3 uses the same 20/80 split.':compound?'Full entry: 10% of current portfolio value. Staggered buys: 2% at entry and 8% at confirmation, each sized at that close.':'Full entry: 10% of starting capital. Staggered buys: 20% and 80% of that fixed budget.';
 table('comparison',Object.entries(scenarios).map(([k,b])=>({rule:k,...b.summary})),{rule:'Rule',final:'Ending ₹',cagr:'CAGR %',drawdown:'Drawdown %',winrate:'Win %',avgwin:'Avg gain ₹',avgloss:'Avg loss ₹',used:'Avg cost / initial capital %',peak:'Peak stocks'});
 const uncapped=el('case').value==='uncapped';
 el('capImpact').hidden=!uncapped;
 if(uncapped){
  const impact=Object.entries(scenarios).map(([rule,account])=>{
   const current=account.summary,base=data.scenarios[rule].summary;
   return {rule,value:money(current.final-base.final),trades:current.closed-base.closed,oldPeak:base.peak,peak:current.peak,drawdown:current.drawdown-base.drawdown};
  });
  table('capTable',impact,{rule:'Rule',value:'Ending value change',trades:'Change in closed trades',oldPeak:'Case 1 peak',peak:'Case 3 peak',drawdown:'Drawdown change (pp)'});
 }
 book=scenarios[rule];const s=book.summary,last=book.curve.at(-1);
 const startingCapital=Math.round(s.final-s.profit);
 el('rules').innerHTML='';for(const [k,label] of Object.entries(labels)){const b=document.createElement('button');b.textContent=label;b.className=k===rule?'active':'';b.setAttribute('aria-pressed',String(k===rule));b.onclick=()=>{rule=k;render()};el('rules').append(b)}
 el('finalValue').textContent=money(s.final);
 el('netGain').textContent=(s.profit>=0?'+':'')+money(s.profit)+'  ('+pct(100*s.profit/startingCapital)+') since start';
 el('netGain').className=s.profit>=0?'up':'down';
 el('rate').textContent=pct(s.winrate);
 el('ring').style.setProperty('--wins',s.winrate+'%');
 el('ring').style.setProperty('--closed',100*(s.wins+s.losses)/s.closed+'%');
 const outcomes=[['Profitable',s.wins,'win'],['Losing',s.losses,'loss'],['Break-even',s.closed-s.wins-s.losses,'flat'],['Completed trades',s.closed,'total']];
 el('resultRows').innerHTML=outcomes.map(([name,n,kind])=>'<div class="result '+kind+'"><span>'+name+'</span><b>'+n+'</b></div>').join('');
 cards('metrics',[['Starting capital',money(startingCapital)],['Annualized growth',pct(s.cagr)],['Largest drawdown',pct(s.drawdown),'down'],['Realized profit / loss',money(last.realized)],['Open profit / loss',money(last.unrealized)],['Peak holdings',s.peak]]);
 el('pin').innerHTML=book.curve.map(r=>'<option>'+r.date+'</option>').join('');
 function drawEquity(){
  const range=el('range').value;
  const series=range==='all'?book.curve:book.curve.filter(r=>Date.parse(r.date)>=Date.parse(last.date)-Number(range)*86400000);
  const trace=line(series,'date','equity','Portfolio value','#236455');
  trace.fill='tozeroy';trace.fillcolor='rgba(57,122,102,.08)';
  const amounts=series.map(r=>r.equity),lo=Math.min(...amounts),hi=Math.max(...amounts),pad=Math.max(1,(hi-lo)*.12);
  plot('equity',[trace],{margin:{l:60,r:20,t:18,b:32},height:245,yaxis:{range:[lo-pad,hi+pad],tickprefix:'₹',gridcolor:'#e8eeea'},xaxis:{showgrid:false}},pt=>pin(String(pt.x).slice(0,10)));
 }
 el('range').onchange=drawEquity;drawEquity();
 pin(last.date);filter();
}
Promise.resolve(window.savedResearch).then(d=>{data=d;
 for(const sector of [...new Set(Object.values(d.names).map(stock=>stock.sector))].sort()){
  el('sector').add(new Option(sector,sector));
 }
 for(const scenario of [...Object.values(d.scenarios),...Object.values(d.compounding),...Object.values(d.uncapped),...Object.values(d.fixed50k),...Object.values(d.fixed100k),...Object.values(d.fixed110k),...Object.values(d.fixed130k),...Object.values(d.fixed100k25L),...Object.values(d.fixed12L24L)]){
  for(const rows of [scenario.trades,scenario.orders]){
   for(const row of rows)row.sector=d.names[row.symbol].sector;
  }
 }
 const days=d.scenarios.S3.curve.map(r=>r.date);el('status').textContent=days[0]+' — '+days.at(-1)+' · 200 constituents';
 el('year').innerHTML=['All years',...new Set(days.map(d=>d.slice(0,4)))].map(v=>'<option>'+v+'</option>').join('');
 el('symbols').innerHTML=Object.keys(d.names).sort().map(s=>'<option>'+esc(s)+'</option>').join('');
 for(const id of ['category','sector','query','year','outcome'])el(id).oninput=filter;
 el('case').onchange=render;
 el('pin').onchange=()=>pin(el('pin').value);
 el('download').onclick=()=>exportRows(filteredTrades,tradeCols,el('case').value+'_'+rule+'_trades.csv');el('exportOrders').onclick=()=>exportRows(filteredOrders,orderCols,el('case').value+'_'+rule+'_orders.csv');

 el('app').hidden=false;render()
}).catch(err=>el('status').textContent='Unable to display results: '+err.message);


const links=[...document.querySelectorAll('nav a')];
function highlightSection(){
 let active=links[0];
 for(const link of links)if(document.querySelector(link.hash).getBoundingClientRect().top<=100)active=link;
 links.forEach(link=>link.classList.toggle('current',link===active));
}
window.addEventListener('scroll',highlightSection,{passive:true});
highlightSection();
