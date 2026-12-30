"""Read-only operational analytics, anomaly flags, simulation, and executive reporting."""
import json, statistics, csv, io, math
from datetime import datetime, timezone
import engine, demo

def analytics():
    with engine.connect() as c:
        c.execute('BEGIN')
        rows=c.execute('SELECT id,created,filename,status,stage,invoice_number,vendor_id,po_number,total,payload FROM runs ORDER BY id DESC LIMIT 100').fetchall()
        vendors=[dict(x) for x in c.execute('SELECT * FROM vendors ORDER BY id')]
        pos=[dict(x) for x in c.execute("SELECT p.*,COALESCE((SELECT SUM(r.total) FROM runs r WHERE r.po_number=p.id AND r.status='Approved'),0) committed FROM pos p ORDER BY p.id")]
        receipts=[dict(x) for x in c.execute('SELECT * FROM receipt_lines ORDER BY po_id,item')]
        for receipt in receipts:
            match=engine.three_way(c,receipt['po_id'],[])
            line=next(x for x in match['lines'] if x['item']==receipt['item'])
            receipt.update(previously_invoiced=line['previously_invoiced'],available_qty=line['available_qty'])
    runs=[]
    for row in rows:
        r=dict(row); p=json.loads(r.pop('payload'))
        r.update(currency=p.get('fields',{}).get('currency'),checks=p.get('checks',[]),balance=p.get('balance'),elapsed_ms=p.get('elapsed_ms'),reason=p.get('reason','Processing'),three_way=p.get('three_way'))
        runs.append(r)
    completed=[r for r in runs if r['status'] in ('Approved','Rejected','Review')]
    approved=[r for r in completed if r['status']=='Approved']
    duplicate=[r for r in runs if any(c['name']=='Duplicate detection' and c['status']=='Rejected' for c in r['checks'])]
    over=[r for r in runs if r not in duplicate and r['currency']=='INR' and r['balance'] and r['balance'].get('remaining_after') is not None and r['balance']['remaining_after']<0]
    durations=[r['elapsed_ms'] for r in completed if isinstance(r['elapsed_ms'],(int,float)) and math.isfinite(r['elapsed_ms'])]
    def inr(records): return sum(r['total'] or 0 for r in records if r['currency']=='INR')
    impact={'runs':len(runs),'completed':len(completed),'approved':len(approved),'auto_approved':sum(r['stage'] not in ('Reviewer decision','Workflow approval') for r in approved),
        'duplicates':len(duplicate),'duplicate_flagged_value':inr(duplicate),'overbilling_runs':len(over),
        'overbilling_excess':sum(-r['balance']['remaining_after'] for r in over),'approved_value':inr(approved),
        'review':sum(r['status']=='Review' for r in runs),'median_ms':statistics.median(durations) if durations else None,
        'duplicate_refs':[r['id'] for r in duplicate],'overbill_refs':[r['id'] for r in over]}
    profiles=[]
    for v in vendors:
        rs=[r for r in runs if r['vendor_id']==v['id']]; closed=[r for r in rs if r['status'] in ('Approved','Review','Rejected')]
        vp=[p for p in pos if p['vendor_id']==v['id'] and p['currency']=='INR']
        profiles.append({**v,'runs':len(rs),'approved':sum(r['status']=='Approved' for r in rs),'exceptions':sum(r['status'] in ('Review','Rejected','Error') for r in rs),'completed':len(closed),
                         'exception_rate':round(sum(r['status'] in ('Review','Rejected') for r in closed)/len(closed)*100,1) if closed else None,
                         'invoiced_inr':inr(rs),'approved_inr':inr([r for r in rs if r['status']=='Approved']),
                         'authorized':sum(p['amount'] for p in vp),'committed':sum(p['committed'] for p in vp),'run_ids':[r['id'] for r in rs]})
    # Transparent historical outliers: robust median/MAD, only prior approved same-vendor same-currency amounts.
    anomalies=[]
    for r in runs:
        signals=[]
        for ch in r['checks']:
            if ch['status'] in ('Review','Rejected'):
                signals.append({'type':'Control exception','name':ch['name'],'detail':ch['detail']})
        if r['total'] and r['currency']=='INR' and r['vendor_id']:
            base=[x['total'] for x in runs if x['id']<r['id'] and x['vendor_id']==r['vendor_id'] and x['currency']==r['currency'] and x['status']=='Approved' and x['total'] and x['total']>0]
            if len(base)>=5:
                med=statistics.median(base); mad=statistics.median(abs(v-med) for v in base)
                threshold=max(3*1.4826*mad,.5*med,10000)
                if abs(r['total']-med)>threshold:
                    signals.append({'type':'Historical outlier','name':'Unusual invoice amount','detail':f'INR {r["total"]/100:,.2f} vs prior approved median INR {med/100:,.2f}; {len(base)} comparable runs; difference exceeds robust threshold INR {threshold/100:,.2f}.'})
        if signals: anomalies.append({'id':r['id'],'invoice_number':r['invoice_number'],'vendor_id':r['vendor_id'],'status':r['status'],'signals':signals})
    notifications=[{'key':f"{r['id']}:{r['created']}:{r['stage']}:{r['status']}",'id':r['id'],'created':r['created'],'status':r['status'],'title':r['invoice_number'] or r['filename'],'detail':r['reason']} for r in runs if r['status']!='Processing'][:30]
    return {'generated_at':datetime.now(timezone.utc).isoformat(),'scope':'Latest 100 persisted invoice runs; PO balances across all approved runs','impact':impact,'vendors':profiles,'pos':pos,'receipts':receipts,
            'anomalies':anomalies,'notifications':notifications,'runs':[{k:r[k] for k in ('id','created','invoice_number','filename','vendor_id','po_number','status','total','currency','reason','three_way')} for r in runs]}

def simulate(obj):
    def amount(key):
        v=obj.get(key)
        if type(v) is not int or not 0<=v<=100000000000: raise ValueError('Amounts must be nonnegative integer paise')
        return v
    authorized,committed,subtotal,tax,discount,total=[amount(k) for k in ('authorized','committed','subtotal','tax','discount','total')]
    for flag in ('vendor_match','po_match','duplicate','source_verified'):
        if type(obj.get(flag)) is not bool: raise ValueError('Control switches must be boolean')
    controls=[('Vendor verified',obj['vendor_match']),('PO matched',obj['po_match']),('Arithmetic',subtotal+tax-discount==total and total>0),
              ('Duplicate detection',not obj['duplicate']),('PO balance',committed<=authorized and total<=authorized-committed),
              ('Source verified',obj['source_verified'])]
    status='Rejected' if obj['duplicate'] else 'Simulated pass' if all(x[1] for x in controls) else 'Review'
    return {'status':status,'remaining':authorized-committed-total,'expected_total':subtotal+tax-discount,'checks':[{'name':n,'passed':ok} for n,ok in controls],
            'disclaimer':'Read-only simulation of selected controls; not an approval, no ledger changes, receipt checks not simulated.'}

def report_pdf():
    d=analytics();i=d['impact'];f=lambda n:f"INR {n/100:,.2f}"
    auto=i['auto_approved']/i['completed']*100 if i['completed'] else 0
    lines=['INVOICEIQ | Executive operations report',d['generated_at'][:19]+' UTC','Scope: latest 100 runs; all approved PO balances','Synthetic workspace - no payment execution','',
           f"Invoice runs: {i['runs']} | Completed: {i['completed']}",f"Approved: {i['approved']} | Pending review: {i['review']}",f"Auto-approved: {i['auto_approved']} ({auto:.1f}% of completed)",
           f"Approved invoice value: {f(i['approved_value'])}",f"Duplicate attempts blocked: {i['duplicates']}",f"Duplicate face value flagged: {f(i['duplicate_flagged_value'])}",
           f"Overbilling excess flagged: {f(i['overbilling_excess'])}",'Amounts are flagged exposures, not realized savings.','',
           'Vendor summary (latest 100 runs):']
    for v in d['vendors']: lines.append(f"{v['id']} | Runs {v['runs']} | Exceptions {v['exceptions']} | Approved {f(v['approved_inr'])}")
    lines+=['','Receipt-required lines: '+str(len(d['receipts'])),'Anomaly records: '+str(len(d['anomalies'])),'Source: recorded ledger and validation results.','Reviewers retain final control. No payments initiated.']
    return demo.pdf_lines(lines)

def report_csv():
    d=analytics(); out=io.StringIO(); w=csv.writer(out)
    def safe(v):
        s=str(v if v is not None else '')
        return "'"+s if s.startswith(('=','+','-','@','\t','\r')) else s
    w.writerow(['Run','Date UTC','Invoice','Vendor','PO','Status','Currency','Amount','Decision reason'])
    for r in d['runs']:
        w.writerow([safe(v) for v in (r['id'],r['created'],r['invoice_number'] or r['filename'],r['vendor_id'],r['po_number'],r['status'],r['currency'],'' if r['total'] is None else f"{r['total']/100:.2f}",r['reason'])])
    return out.getvalue().encode('utf-8-sig')
