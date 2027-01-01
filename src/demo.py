"""Generate realistic, text-layer test PDFs without additional dependencies."""
from pathlib import Path

CASES={
 'happy': ('Standard invoice','Northstar Office Supplies','V-001','PO-1042','INV-1001','8000.00','1440.00','9440.00'),
 'duplicate': ('Resubmitted invoice','Northstar Office Supplies','V-001','PO-1042','INV-1001','8000.00','1440.00','9440.00'),
 'partial-a': ('Maintenance instalment 1','Aster Industrial Services','V-002','PO-1043','INV-2001','50000.00','9000.00','59000.00'),
 'partial-b': ('Maintenance instalment 2','Aster Industrial Services','V-002','PO-1043','INV-2002','30000.00','5400.00','35400.00'),
 'overbilling': ('Excess instalment','Aster Industrial Services','V-002','PO-1043','INV-2003','10000.00','1800.00','11800.00'),
 'ambiguous': ('Missing PO reference','Northstar Office Supplies','V-001','N/A','INV-3001','4000.00','720.00','4720.00'),
 'arithmetic': ('Incorrect invoice total','Cedar Logistics','V-003','PO-1046','INV-4001','10000.00','1800.00','12000.00'),
 'alternate': ('Alternate layout with itemization','Cedar Logistics','V-003','PO-1046','INV-4002','10000.00','1800.00','11700.00'),
 'line-mismatch': ('Line-item quantity discrepancy','Cedar Logistics','V-003','PO-1046','INV-4003','10000.00','1800.00','11800.00'),
 'scanned': ('Image-only scanned invoice','Northstar Office Supplies','V-001','N/A','INV-5001','4000.00','720.00','4720.00'),
 'receipt-ok': ('Receipt match - 4 components','Meridian Equipment','V-005','PO-5100','INV-5101','4000.00','720.00','4720.00'),
 'receipt-excess': ('Receipt mismatch - excess quantity','Meridian Equipment','V-005','PO-5100','INV-5102','9000.00','1620.00','10620.00'),
 'receipt-price': ('Receipt mismatch - unit price','Meridian Equipment','V-005','PO-5100','INV-5103','2200.00','396.00','2596.00'),
 'near-base': ('Near-duplicate baseline','Cedar Logistics','V-003','PO-1046','INV-FZ101','2000.00','360.00','2360.00'),
 'near-variant': ('Near-duplicate altered identifier and amount','Cedar Logistics','V-003','PO-1046','INV-FZ10I','2020.00','363.60','2383.60'),
 'ai-layout': ('Unstructured invoice (AI-assisted)','Cedar Logistics','V-003','PO-1046','INV-6001','1000.00','180.00','1180.00'),
}

def pdf(case):
    title,vendor,vid,po,inv,subtotal,tax,total=CASES[case]
    if case=='scanned': return (Path(__file__).resolve().parent.parent/'samples'/'scanned.pdf').read_bytes()
    lines=[vendor.upper(),'TAX INVOICE',title,'',f'Invoice Number: {inv}','Invoice Date: 2026-12-29',f'Vendor ID: {vid}',f'Vendor Name: {vendor}',f'PO Number: {po}','Currency: INR','', 'Description: '+('Office stationery' if vid=='V-001' else 'Maintenance services' if vid=='V-002' else 'Logistics services'),f'Subtotal: {subtotal}',f'Tax: {tax}','Discount: 0.00',f'Grand Total: {total}','', 'Payment terms: Net 30','Synthetic test invoice - no actual payment due']
    if case in ('alternate','line-mismatch'):
        lines=['CEDAR LOGISTICS','SERVICE BILL','',f'Bill No = {inv}','Issued On: 29 Dec 2026',f'Supplier Code: {vid}',f'Supplier Name: {vendor}',f'Order Ref: {po}','Billing Currency: INR','', 'ITEM | Freight handling | 2 | 2500.00 | 5000.00','ITEM | Warehouse services | '+('5' if case=='alternate' else '4')+' | 1000.00 | 5000.00','',f'Taxable Value: {subtotal}',f'GST Amount: {tax}',f'Discount Amount: {100 if case=="alternate" else 0}.00',f'Amount Payable: {total}','','Synthetic test invoice - no actual payment due']
    if case.startswith('receipt-'):
        qty,price={'receipt-ok':('4','1000.00'),'receipt-excess':('9','1000.00'),'receipt-price':('2','1100.00')}[case]
        lines.insert(lines.index(f'Subtotal: {subtotal}'),f'ITEM | Equipment component | {qty} | {price} | {subtotal}')
    if case=='ai-layout':
        lines=['CEDAR LOGISTICS','STATEMENT FOR SERVICES RENDERED','','This is invoice INV-6001, issued on 29 December 2026.','Supplier Cedar Logistics is registered as V-003.','Customer purchase order for this service: PO-1046.','All amounts expressed in INR.','','Logistics services provided at INR 1000.00 before tax.','The applied tax is INR 180.00; discount is INR 0.00.','Please remit INR 1180.00 within 30 days.','','Synthetic test document - no payment due']
    return pdf_lines(lines)

def pdf_lines(lines):
    def esc(s): return s.replace('\\','\\\\').replace('(','\\(').replace(')','\\)')
    stream='BT /F1 15 Tf 55 780 Td 22 TL\n'+'\n'.join('('+esc(s)+') Tj T*' for s in lines)+'\nET'
    raw=stream.encode('ascii'); objects=[b'<< /Type /Catalog /Pages 2 0 R >>',b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',b'<< /Length '+str(len(raw)).encode()+b' >>\nstream\n'+raw+b'\nendstream']
    out=bytearray(b'%PDF-1.4\n'); offsets=[0]
    for i,obj in enumerate(objects,1): offsets.append(len(out)); out.extend(f'{i} 0 obj\n'.encode()+obj+b'\nendobj\n')
    start=len(out); out.extend(f'xref\n0 {len(offsets)}\n0000000000 65535 f \n'.encode())
    for o in offsets[1:]: out.extend(f'{o:010d} 00000 n \n'.encode())
    out.extend(f'trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n'.encode()); return bytes(out)

if __name__=='__main__':
    folder=Path(__file__).resolve().parent.parent/'samples'; folder.mkdir(exist_ok=True)
    for case in CASES:
        if case!='scanned': (folder/(case+'.pdf')).write_bytes(pdf(case))
