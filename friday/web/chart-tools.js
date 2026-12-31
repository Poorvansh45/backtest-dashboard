const el=id=>document.getElementById(id);
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const num=n=>n.toLocaleString('en-IN',{maximumFractionDigits:2}), money=n=>'₹'+num(Math.round(n)), pct=n=>num(n)+'%';
function table(id,rows,cols){
 el(id).innerHTML=rows.length?'<div class="scroll"><table><thead><tr>'+Object.values(cols).map(v=>'<th>'+esc(v)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+Object.keys(cols).map(k=>'<td>'+esc(typeof r[k]==='number'?num(r[k]):r[k])+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>':'<p class="muted">No matching records.</p>';
}
function cards(id,values){el(id).innerHTML=values.map(([label,v,cls])=>'<div class="card"><small>'+label+'</small><strong class="'+(cls||'')+'">'+esc(v)+'</strong></div>').join('')}
function plot(id,traces,layout={},pick){
 const node=el(id);
 Plotly.react(node,traces,{margin:{l:58,r:18,t:12,b:40},height:310,hovermode:'closest',showlegend:false,...layout},{responsive:true,displaylogo:false,scrollZoom:false});
 if(node.removeAllListeners)node.removeAllListeners('plotly_click');
 if(pick)node.on('plotly_click',e=>pick(e.points[0]));
}
function line(rows,x,y,name,color){return {type:'scatter',mode:'lines',name,x:rows.map(r=>r[x]),y:rows.map(r=>r[y]),line:{color,width:2}}}
function exportRows(rows,cols,file){const quote=v=>'"'+String(v??'').replaceAll('"','""')+'"';
 const csv=[Object.values(cols),...rows.map(r=>Object.keys(cols).map(k=>r[k]))].map(row=>row.map(quote).join(',')).join('\r\n');
 const a=document.createElement('a');const url=URL.createObjectURL(new Blob(['\uFEFF'+csv],{type:'text/csv'}));a.href=url;a.download=file;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}
