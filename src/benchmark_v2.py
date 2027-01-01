"""Reproducible current-workflow benchmark. Runs on isolated synthetic databases, no external AI calls."""
import json, math, statistics, tempfile, time, os, platform, hashlib
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from datetime import datetime, timezone
import engine, demo, workflow, benchmark

def rate(n,d):return round(100*n/d,2) if d else None
def p95(vals):return round(sorted(vals)[math.ceil(.95*len(vals))-1],2) if vals else None
def main():
    out=Path(__file__).resolve().parent.parent/'results'/'benchmark_v2_results.json';runs=[];old=engine.DB
    with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{'GEMINI_API_KEY':'','OPENAI_API_KEY':'','INVOICEIQ_USERS_JSON':''}):
        def setup(name):
            engine.DB=Path(tmp)/(name+'.sqlite3');engine.init();workflow.init()
        def sample_truth(case):
            _,vendor,vid,po,inv,subtotal,tax,total=demo.CASES[case]
            return dict(zip(engine.FIELDS,[inv,'2026-12-29',vid,vendor,None if po=='N/A' else po,'INR',subtotal,tax,'100.00' if case=='alternate' else '0.00',total]))
        def run(name,layout,data,expected,truth):
            t=time.perf_counter();rid=engine.create_run(name+'.pdf',data);engine.run(rid,workflow=True);r=engine.get_run(rid)
            elapsed=round((time.perf_counter()-t)*1000,2);p=r['payload'];f=p.get('fields',{});present=pred=correct=matched=0;fields={}
            for k,v in truth.items():
                actual=f.get(k); matched+=actual==v;present+=v is not None;pred+=actual is not None;correct+=v is not None and actual==v
                fields[k]={'truth':v,'actual':actual,'correct':v==actual}
            runs.append({'case':name,'layout':str(layout),'expected':expected,'actual':r['status'],'pass':r['status']==expected,'field_correct':matched,'field_expected':len(truth),'present':present,'predicted':pred,'value_correct':correct,'elapsed_ms':elapsed,'method':p.get('method'),'fields':fields,'reason':p.get('reason'),'next_role':(p.get('workflow',{}).get('required') or [None])[0]})
            return rid
        try:
            cases=[('valid',{},'Approved'),('missing_po',{'po_number':None},'Review'),('unknown_vendor',{'vendor_id':'V-999'},'Review'),('wrong_total',{'total':'1230.00'},'Review'),('over_po',{'subtotal':'10000.00','tax':'1800.00','total':'11800.00'},'Review'),('currency',{'currency':'USD'},'Review'),('missing_number',{'invoice_number':None},'Review'),('blocked_vendor',{'vendor_id':'V-004','vendor_name':'Unverified Trading Co'},'Review')]
            for layout in range(3):
                for name,change,expected in cases:
                    setup(f'{layout}_{name}');f={**benchmark.BASE,**change};run(f'{name}_{layout}',layout,benchmark.make_pdf(layout,f),expected,f)
                setup(f'{layout}_dup');run(f'original_{layout}',layout,benchmark.make_pdf(layout,benchmark.BASE,'Original'),'Approved',benchmark.BASE);run(f'duplicate_{layout}',layout,benchmark.make_pdf(layout,benchmark.BASE,'Resubmitted'),'Rejected',benchmark.BASE)
            setup('stateful')
            r=run('maintenance_instalment_1','standard',demo.pdf('partial-a'),'Review',sample_truth('partial-a'))
            workflow.signoff('analyst',{'id':r,'note':'synthetic first signoff','decision':'approve'});workflow.signoff('manager',{'id':r,'note':'synthetic second signoff','decision':'approve'})
            r=run('maintenance_instalment_2','standard',demo.pdf('partial-b'),'Review',sample_truth('partial-b'));workflow.signoff('manager',{'id':r,'note':'synthetic signoff','decision':'approve'})
            run('excess_instalment','standard',demo.pdf('overbilling'),'Review',sample_truth('overbilling'))
            for case,expected in [('alternate','Approved'),('line-mismatch','Review'),('scanned','Review'),('receipt-ok','Approved'),('receipt-excess','Review'),('receipt-price','Review')]:
                setup(case);run(case,'scan' if case=='scanned' else 'itemized',demo.pdf(case),expected,sample_truth(case))
            setup('near')
            run('near_original','standard',demo.pdf('near-base'),'Approved',sample_truth('near-base'))
            run('near_variant','standard',demo.pdf('near-variant'),'Review',sample_truth('near-variant'))
            # Comparison-only valid invoice with altered ID, same amount/date/PO, different identifier.
            f={**benchmark.BASE,'invoice_number':'UNRELATED-BILL-831','vendor_id':'V-003','vendor_name':'Cedar Logistics','po_number':'PO-1046','subtotal':'2000.00','tax':'360.00','total':'2360.00'}
            run('similar_amount_distinct','standard',benchmark.make_pdf(0,f),'Approved',f)
            def batch(workers):
                setup('batch'+str(workers))
                payloads=[]
                for i in range(12):
                    f={**benchmark.BASE,'invoice_number':'LOAD-'+hashlib.sha256(str(i).encode()).hexdigest()[:12],'vendor_id':'V-003','vendor_name':'Cedar Logistics','po_number':'PO-1046'}
                    payloads.append(benchmark.make_pdf(i%3,f))
                def handle(pair):
                    i,p=pair;t=time.perf_counter();rid=engine.create_run('load-'+str(i)+'.pdf',p);engine.run(rid,workflow=True)
                    return (engine.get_run(rid)['status'],(time.perf_counter()-t)*1000)
                t=time.perf_counter()
                with ThreadPoolExecutor(max_workers=workers) as pool:results=list(pool.map(handle,enumerate(payloads)))
                sec=time.perf_counter()-t
                return {'workers':workers,'cases':len(results),'approved':sum(v[0]=='Approved' for v in results),'wall_seconds':round(sec,3),'throughput_per_second':round(len(results)/sec,2),'p95_ms':p95([x[1] for x in results])}
            batches=[batch(1),batch(2)]
        finally:engine.DB=old
    fields={}
    for k in engine.FIELDS:
        vals=[x['fields'][k] for x in runs];p=sum(x['actual'] is not None for x in vals);t=sum(x['truth'] is not None for x in vals);c=sum(x['truth'] is not None and x['correct'] for x in vals)
        fields[k]={'correct':sum(x['correct'] for x in vals),'total':len(vals),'accuracy':rate(sum(x['correct'] for x in vals),len(vals)),'precision':rate(c,p),'recall':rate(c,t)}
    n=len(runs);expected=sum(x['expected']=='Approved' for x in runs);tp=sum(x['expected']==x['actual']=='Approved' for x in runs);fp=sum(x['actual']=='Approved' and x['expected']!='Approved' for x in runs);fn=expected-tp;tn=n-expected-fp
    report={'dataset':f'{n} labelled synthetic initial decisions (current approval policy), three text layouts, itemized and receipt cases, one scanned fixture, staged instalments, exact and near duplicates. AI API disabled. Batch comparison separate.','generated_at':datetime.now(timezone.utc).isoformat(),'environment':platform.system()+' / Python '+platform.python_version(),'cases':n,'correct_decisions':sum(x['pass'] for x in runs),'decision_accuracy':rate(sum(x['pass'] for x in runs),n),'correct_fields':sum(x['field_correct'] for x in runs),'expected_fields':sum(x['field_expected'] for x in runs),'expected_approvals':expected,'actual_approvals':tp+fp,'false_approvals':fp,'approval_precision':rate(tp,tp+fp),'approval_recall':rate(tp,tp+fn),'false_approval_rate':rate(fp,fp+tn),'false_review_rate':rate(fn,expected),'confusion':{'tp':tp,'fp':fp,'fn':fn,'tn':tn},'field_accuracy':rate(sum(x['field_correct'] for x in runs),sum(x['field_expected'] for x in runs)),'field_precision':rate(sum(x['value_correct'] for x in runs),sum(x['predicted'] for x in runs)),'field_recall':rate(sum(x['value_correct'] for x in runs),sum(x['present'] for x in runs)),'median_ms':round(statistics.median(x['elapsed_ms'] for x in runs),2),'p95_ms':p95([x['elapsed_ms'] for x in runs]),'max_ms':max(x['elapsed_ms'] for x in runs),'methods':{m:sum(x['method']==m for x in runs) for m in sorted(set(str(x['method']) for x in runs))},'fields':fields,'batches':batches,'runs':runs}
    out.write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps({k:v for k,v in report.items() if k not in ('runs','fields')},indent=2));print('Mismatches:',[(x['case'],x['expected'],x['actual']) for x in runs if not x['pass']]);return 0
if __name__=='__main__':main()
