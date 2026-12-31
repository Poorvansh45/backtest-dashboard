function setupScan(data,inspect){
 const symbols=Object.keys(data.history).sort();
 const dates=[...new Set(Object.values(data.history).flat().map(b=>b.date))].sort().reverse();
 const bars=Object.fromEntries(symbols.map(s=>[s,new Map(data.history[s].map(b=>[b.date,b]))]));
 const orders=new Map(data.account.orders.map(o=>[o.date+' '+o.symbol,o.status]));
 const groups=[...new Set(Object.values(data.mapping))].sort();
 el('scanDate').replaceChildren(...dates.map(v=>new Option(v,v)));
 el('scanGroup').replaceChildren(new Option('All sectors',''),...groups.map(v=>new Option(v,v)));
 function draw(){
  const day=el('scanDate').value, mode=el('scanMode').value, group=el('scanGroup').value, search=el('scanSearch').value.trim().toLowerCase();
  const rows=[];
  for(const symbol of symbols){
   const company=window.scanReference[symbol],sector=data.mapping[symbol],b=bars[symbol].get(day);
   if((group&&group!==sector)||!(symbol+' '+company.name).toLowerCase().includes(search))continue;
   const missing=!b||b.sector_ema==null,pass=!missing&&b.close>=1.1*b.ema&&b.sector_level>b.sector_ema;
   const order=orders.get(day+' '+symbol)||'—';
   if(mode==='Both conditions pass'&&!pass||mode==='Purchased'&&order!=='Bought'||mode==='Insufficient cash'&&order!==mode||mode==='Missing data'&&!missing)continue;
   rows.push({symbol,industry:company.sector,sector,close:b?.close??'—',gap:b?pct(100*(b.close/b.ema-1)):'—',level:b?.sector_level??'—',sgap:missing?'—':pct(100*(b.sector_level/b.sector_ema-1)),signal:missing?'Missing':pass?'Pass':'Below threshold',order});
  }
  table('scanTable',rows,{symbol:'Stock',industry:'Industry',sector:'Mapped sector',close:'Close ₹',gap:'Vs stock EMA',level:'Sector close',sgap:'Vs sector EMA',signal:'Entry checks',order:'Order'});
  el('scanCount').textContent=rows.length+' of '+symbols.length+' stocks shown';
  el('scanTable').querySelectorAll('tbody tr').forEach((tr,i)=>{
   const symbol=rows[i].symbol;
   if(!bars[symbol].has(day))return;
   const button=document.createElement('button');button.className='symbol-link';button.textContent=symbol;
   button.onclick=()=>{inspect(symbol,day);el('signals').scrollIntoView()};
   tr.cells[0].replaceChildren(button);
   if(rows[i].signal==='Pass')tr.cells[7].className='up';
  });
 }
 for(const id of ['scanDate','scanGroup','scanSearch','scanMode'])el(id).oninput=draw;
 draw();
 const name=location.pathname.endsWith('official-sector.html')?'official_nifty':el('allocationCase')?.value==='5'?'sector_five':el('allocationCase')?.value==='compound'?'sector_compound':'sector_xpert';
 const a=window.priceChecks.runs[name];
 el('coverage').textContent=a.observations.toLocaleString()+' weekly stock observations, '+a.orders+' orders and '+a.sessions+' daily balances reconciled to the saved inputs. Both the sector-filtered portfolio and stock-only comparison were replayed.';
 const checks=window.priceChecks.rows.filter(([s,date])=>bars[s]?.has(date)).map(([stock,date,model,source])=>({stock,date,model,source:source??'Unavailable',check:source==null?'Unverified':Math.abs(model-source)<=.0100001?'Match':'Difference'}));
 const priority={'Difference':0,'Unverified':1,'Match':2};
 checks.sort((a,b)=>priority[a.check]-priority[b.check]||a.stock.localeCompare(b.stock));
 el('checkTotals').textContent=['Match','Difference','Unverified'].map(k=>k+': '+checks.filter(c=>c.check===k).length).join(' · ');
 const byDate=new Map(checks.map(c=>[c.stock+' '+c.date,c.check]));
 const fills=data.account.orders.filter(o=>o.status==='Bought'||o.status==='Sold').map(o=>byDate.get(o.symbol+' '+o.date)||'Unverified');
 el('fillReview').textContent='Execution price checks · '+fills.length+' buys and sells · '+fills.filter(v=>v==='Match').length+' matched · '+fills.filter(v=>v==='Difference').length+' differed · '+fills.filter(v=>v==='Unverified').length+' unavailable';
 table('spotChecks',checks,{stock:'Stock',date:'Session',model:'Model ₹',source:'Published ₹',check:'Result'});
}
