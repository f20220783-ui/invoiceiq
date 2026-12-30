import tempfile, unittest
from pathlib import Path
import engine, demo, advanced

class AdvancedTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.old=engine.DB; engine.DB=Path(self.tmp.name)/'test.db'; engine.init()
    def tearDown(self):
        engine.DB=self.old; self.tmp.cleanup()
    def run_case(self,case):
        rid=engine.create_run(case+'.pdf',demo.pdf(case));engine.run(rid);return engine.get_run(rid)
    def test_receipt_price_and_quantity(self):
        for name in ('receipt-excess','receipt-price'):
            r=self.run_case(name);self.assertEqual(r['status'],'Review');self.assertEqual(r['payload']['three_way']['status'],'Review')
        self.assertEqual(self.run_case('receipt-ok')['status'],'Approved')
        self.assertEqual(advanced.analytics()['receipts'][0]['available_qty'],'4')
    def test_receipt_cumulative_quantity(self):
        self.run_case('receipt-ok')
        original=demo.pdf('receipt-ok')
        # Use a valid new invoice number and line quantity 5; new amount correct and within PO budget, receipt balance is only 4.
        raw=demo.pdf_lines(['Invoice Number: INV-5104','Invoice Date: 2026-12-29','Vendor ID: V-005','Vendor Name: Meridian Equipment','PO Number: PO-5100','Currency: INR','ITEM | Equipment component | 5 | 1000.00 | 5000.00','Subtotal: 5000.00','Tax: 900.00','Discount: 0.00','Grand Total: 5900.00'])
        r=engine.create_run('second.pdf',raw);engine.run(r);result=engine.get_run(r);self.assertEqual(result['status'],'Review');self.assertTrue(result['payload']['three_way']['issues'])
    def test_impact_actual_duplicate_and_overbill(self):
        for case in ('happy','duplicate','partial-a','partial-b','overbilling'):self.run_case(case)
        a=advanced.analytics();self.assertEqual(a['impact']['duplicates'],1);self.assertEqual(a['impact']['duplicate_flagged_value'],944000);self.assertEqual(a['impact']['overbilling_excess'],620000)
        self.assertTrue(a['anomalies']);self.assertTrue(a['notifications']);self.assertTrue(advanced.report_pdf().startswith(b'%PDF'));self.assertIn(b'Invoice',advanced.report_csv())
    def test_simulation_no_commitment(self):
        d=dict(authorized=100000,committed=50000,subtotal=40000,tax=7200,discount=0,total=47200,vendor_match=True,po_match=True,duplicate=False,source_verified=True)
        self.assertEqual(advanced.simulate(d)['status'],'Simulated pass');self.assertEqual(advanced.simulate({**d,'duplicate':True})['status'],'Rejected');self.assertEqual(advanced.simulate({**d,'total':90000})['status'],'Review');self.assertEqual(engine.dashboard()['runs'],[])
    def test_amount_anomaly_prior_baseline(self):
        # Five comparable approved runs and a subsequent atypical invoice using isolated stored data.
        with engine.connect() as c:
            for i,total in enumerate([10000,10200,10100,9800,9900,30000]):
                c.execute("INSERT INTO runs(filename,status,stage,vendor_id,invoice_number,total,payload) VALUES(?,?,?,?,?,?,?)",('sample.pdf','Approved','Decision','V-001',f'BASE-{i}',total,'{"fields":{"currency":"INR"},"checks":[]}'))
        a=advanced.analytics();self.assertTrue(any(s['type']=='Historical outlier' for r in a['anomalies'] for s in r['signals']))
if __name__=='__main__':unittest.main()
