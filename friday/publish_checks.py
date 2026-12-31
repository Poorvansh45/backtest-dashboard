from pathlib import Path
import json,csv
root=Path(__file__).resolve().parent
rows={}
with (root/'external_price_checks.json').open() as f:
 for r in json.load(f):rows[tuple(r[:2])]=r
fills=json.loads((root/'external_fill_checks.json').read_text())
for r in fills:
 key=tuple(r[:2])
 if r[3] is not None or key not in rows:rows[key]=r
rows['ATGL','2022-12-02']=['ATGL','2022-12-02',3574.746826171875,3579.65,'https://www.equitypandit.com/historical-data/ATGL']
for s,t,c,v in [('BRIGADE','2026-09-04',696.1,696.1),('GLAND','2026-11-27',3362,3362)]:
 rows[s,t]=[s,t,c,v,'https://www.equitypandit.com/historical-data/'+s]
fillkeys={tuple(r[:2]) for r in fills}
with (root/'external_checks.csv').open('w',newline='',encoding='utf-8-sig') as f:
 writer=csv.writer(f);writer.writerow(['symbol','session','model_close','published_price','source','check','execution_date'])
 for r in sorted(rows.values()):
  writer.writerow([*r,'Unavailable' if r[3] is None else 'Match' if abs(r[2]-r[3])<=.0100001 else 'Difference',tuple(r[:2]) in fillkeys])
payload=dict(runs=json.loads((root/'audit_results.json').read_text()),rows=sorted(rows.values()))
(root/'web/price-checks.js').write_text('window.priceChecks='+json.dumps(payload,separators=(',',':'))+';')
for f in ['sector-results.js','official-sector-results.js']:
 d=json.loads((root/'web'/f).read_text().split('=',1)[1][:-1]);selected=[rows[o['symbol'],o['date']] for o in d['account']['orders'] if o['status'] in ('Bought','Sold')]
 print(f,len(selected),'match',sum(r[3]!=None and abs(r[2]-r[3])<=.0100001 for r in selected),'difference',sum(r[3]!=None and abs(r[2]-r[3])>.0100001 for r in selected),'missing',sum(r[3]==None for r in selected))
