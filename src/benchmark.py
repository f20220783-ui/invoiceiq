"""Reproducible synthetic evaluation; expected decisions are defined before execution."""
import json, statistics, tempfile, time
from pathlib import Path
import engine, demo

LAYOUTS=[
 ['Invoice Number','Invoice Date','Vendor ID','Vendor Name','PO Number','Currency','Subtotal','Tax','Discount','Grand Total'],
 ['Bill No','Issued On','Supplier Code','Supplier Name','Order Ref','Billing Currency','Taxable Value','GST Amount','Discount Amount','Amount Payable'],
 ['Document Number','Issue Date','Supplier ID','Supplier','Purchase Order','Currency','Net Amount','VAT','Discount','Total Due'],
]
BASE=dict(zip(engine.FIELDS,['BENCH-001','2026-12-29','V-001','Northstar Office Supplies','PO-1042','INR','1000.00','180.00','0.00','1180.00']))

def make_pdf(layout,fields,variant=''):
    vals=fields.copy(); vals['invoice_date']=['2026-12-29','29 Dec 2026','29/12/2026'][layout]
    lines=['SYNTHETIC EVALUATION / '+['STANDARD TAX INVOICE','SERVICE BILL','COMMERCIAL DOCUMENT'][layout],variant,'']
    for label,key in zip(LAYOUTS[layout],engine.FIELDS):
        if vals[key] is not None: lines.append(f'{label}: {vals[key]}')
    lines+=['','Synthetic test document - no payment due']; return demo.pdf_lines(lines)

def main():
    output=Path(__file__).resolve().parent.parent/'results'/'benchmark_results.json'; results=[]; old=engine.DB
    with tempfile.TemporaryDirectory() as folder:
        def setup(name): engine.DB=Path(folder)/(name+'.db'); engine.init()
        def evaluate(name,layout,pdf_data,expected,truth=None):
            start=time.perf_counter(); rid=engine.create_run(name+'.pdf',pdf_data); engine.run(rid); run=engine.get_run(rid); payload=run['payload']; observed=payload.get('fields',{}); matched=sum(observed.get(k)==v for k,v in (truth or {}).items()); elapsed=round((time.perf_counter()-start)*1000,2)
            results.append({'case':name,'layout':layout,'expected':expected,'actual':run['status'],'pass':expected==run['status'],'field_correct':matched,'field_expected':len(truth or {}),'elapsed_ms':elapsed,'method':payload.get('method'),'reason':payload.get('reason')})
        try:
            scenarios=[('valid',{},'Approved'),('missing_po',{'po_number':None},'Review'),('unknown_vendor',{'vendor_id':'V-999'},'Review'),('wrong_total',{'total':'1230.00'},'Review'),('over_po',{'subtotal':'10000.00','tax':'1800.00','total':'11800.00'},'Review'),('currency',{'currency':'USD'},'Review'),('missing_number',{'invoice_number':None},'Review'),('blocked_vendor',{'vendor_id':'V-004','vendor_name':'Unverified Trading Co'},'Review')]
            for layout in range(3):
                for name,change,expected in scenarios:
                    setup(f'{layout}_{name}'); f={**BASE,**change}; evaluate(f'{name}_{layout}',layout,make_pdf(layout,f),expected,f)
                setup(f'{layout}_duplicate'); evaluate(f'duplicate_original_{layout}',layout,make_pdf(layout,BASE,'Original'),'Approved',BASE); evaluate(f'duplicate_resubmission_{layout}',layout,make_pdf(layout,BASE,'Resubmitted with different text'),'Rejected',BASE)
            setup('partial');
            for case,status in [('partial-a','Approved'),('partial-b','Approved'),('overbilling','Review')]: evaluate(case,'standard',demo.pdf(case),status)
            setup('scan'); evaluate('scanned','image-only',demo.pdf('scanned'),'Review')
            setup('lineitem'); evaluate('alternate','itemized',demo.pdf('alternate'),'Approved'); evaluate('line-mismatch','itemized',demo.pdf('line-mismatch'),'Review')
        finally: engine.DB=old
    expected_fields=sum(r['field_expected'] for r in results); correct_fields=sum(r['field_correct'] for r in results); approved_expected=sum(r['expected']=='Approved' for r in results); actual_approved=sum(r['actual']=='Approved' for r in results); false_approvals=sum(r['actual']=='Approved' and r['expected']!='Approved' for r in results)
    report={'dataset':'36 synthetic evaluation runs across three labelled layouts, itemized documents, stateful instalments, duplicate submissions, and one image-only scan. Fields evaluated on labelled-layout cases only.','cases':len(results),'correct_decisions':sum(r['pass'] for r in results),'decision_accuracy':round(sum(r['pass'] for r in results)/len(results)*100,2),'field_accuracy':round(correct_fields/expected_fields*100,2),'correct_fields':correct_fields,'expected_fields':expected_fields,'expected_approvals':approved_expected,'actual_approvals':actual_approved,'false_approvals':false_approvals,'median_ms':round(statistics.median(r['elapsed_ms'] for r in results),2),'max_ms':round(max(r['elapsed_ms'] for r in results),2),'runs':results}
    output.write_text(json.dumps(report,indent=2),encoding='utf-8'); print(json.dumps({k:v for k,v in report.items() if k!='runs'},indent=2)); print('Failed:',[r['case'] for r in results if not r['pass']]); return 0 if report['correct_decisions']==report['cases'] else 1

if __name__=='__main__': raise SystemExit(main())
