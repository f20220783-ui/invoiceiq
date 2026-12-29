import os, tempfile, unittest, threading
from unittest.mock import patch
from pathlib import Path
import engine, demo

class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.old=engine.DB; engine.DB=Path(self.tmp.name)/'test.db'; engine.init()
    def tearDown(self):
        engine.DB=self.old; self.tmp.cleanup()
    def run_case(self, case):
        rid=engine.create_run(case+'.pdf',demo.pdf(case)); engine.run(rid); return engine.get_run(rid)
    def test_happy_and_duplicate(self):
        self.assertEqual(self.run_case('happy')['status'],'Approved')
        self.assertEqual(self.run_case('duplicate')['status'],'Rejected')
        self.assertEqual(engine.dashboard()['pos'][0]['committed'],944000)
    def test_partial_and_overbilling(self):
        self.assertEqual(self.run_case('partial-a')['status'],'Approved')
        self.assertEqual(self.run_case('partial-b')['status'],'Approved')
        r=self.run_case('overbilling'); self.assertEqual(r['status'],'Review'); self.assertEqual(r['payload']['balance']['remaining_before'],560000)
    def test_ambiguous(self):
        r=self.run_case('ambiguous'); self.assertEqual(r['status'],'Review'); self.assertGreater(len(r['payload']['candidates']),1)
    def test_arithmetic(self): self.assertEqual(self.run_case('arithmetic')['status'],'Review')
    def test_concurrent_duplicate(self):
        ids=[engine.create_run(x+'.pdf',demo.pdf(x)) for x in ('happy','duplicate')]; threads=[threading.Thread(target=engine.run,args=(i,)) for i in ids]
        for t in threads: t.start()
        for t in threads: t.join()
        self.assertEqual(sorted(engine.get_run(i)['status'] for i in ids),['Approved','Rejected'])
    def test_missing_text_fails_closed(self):
        rid=engine.create_run('unreadable.pdf',b'%PDF-1.4\n%%EOF'); engine.run(rid); self.assertIn(engine.get_run(rid)['status'],['Review','Error'])
    def test_alternate_layout(self):
        r=self.run_case('alternate'); self.assertEqual(r['status'],'Approved'); self.assertEqual(len(r['payload']['items']),2)
        self.assertEqual(r['payload']['fields']['invoice_date'],'2026-12-29')
    def test_line_items(self): self.assertEqual(self.run_case('line-mismatch')['status'],'Review')
    def test_reviewer_resolution(self):
        r=self.run_case('ambiguous'); result=engine.resolve(r['id'],'confirm_po','Test reviewer','Matched procurement evidence','PO-1044'); self.assertEqual(result['status'],'Approved'); self.assertEqual(result['po_number'],'PO-1044'); self.assertEqual(result['payload']['balance']['remaining_after'],128000)
        with self.assertRaises(ValueError): engine.resolve(r['id'],'confirm_po','Test reviewer','Duplicate review attempt','PO-1044')
    def test_reviewer_cannot_bypass_controls(self):
        r=self.run_case('arithmetic')
        with self.assertRaises(ValueError): engine.resolve(r['id'],'confirm_po','Test reviewer','Trying to approve','PO-1046')
        self.assertEqual(engine.resolve(r['id'],'reject','Test reviewer','Incorrect total')['status'],'Rejected')
    def test_review_rechecks_new_balance(self):
        r=self.run_case('ambiguous')
        data=demo.pdf_lines(['Invoice Number: INV-SECOND','Invoice Date: 2026-12-29','Vendor ID: V-001','Vendor Name: Northstar Office Supplies','PO Number: N/A','Currency: INR','Subtotal: 4000.00','Tax: 720.00','Discount: 0.00','Grand Total: 4720.00']); rid=engine.create_run('second.pdf',data); engine.run(rid)
        engine.resolve(r['id'],'confirm_po','Test reviewer','Checked PO','PO-1044')
        with self.assertRaises(ValueError): engine.resolve(rid,'confirm_po','Test reviewer','Checked PO','PO-1044')
    def test_scan_does_not_auto_approve(self):
        r=self.run_case('scanned'); self.assertEqual(r['status'],'Review'); self.assertFalse(r['payload']['fields']['po_number'])
    def test_explicit_missing_po_not_overwritten(self):
        with patch.dict(os.environ,{'GEMINI_API_KEY':'test-only'}), patch.object(engine,'ai_extract') as ai:
            r=self.run_case('ambiguous'); ai.assert_not_called(); self.assertFalse(r['payload']['fields']['po_number']); self.assertGreater(len(r['payload']['candidates']),1)
    def test_ai_evidence_requires_review(self):
        # Mock provider response: tests policy and reviewer flow, not live LLM quality.
        values=dict(zip(engine.FIELDS,['INV-6001','2026-12-29','V-003','Cedar Logistics','PO-1046','INR','1000.00','180.00','0.00','1180.00']))
        evidence={k:'mock provider evidence' for k in values}
        with patch.dict(os.environ,{'OPENAI_API_KEY':'test-only'}), patch.object(engine,'ai_extract',return_value=(values,evidence)):
            r=self.run_case('ai-layout')
        self.assertEqual(r['status'],'Review'); self.assertTrue(any(x['name']=='AI-derived fields' for x in r['payload']['checks']))
        self.assertEqual(engine.resolve(r['id'],'confirm_ai','Reviewer','Verified all fields against PDF')['status'],'Approved')

if __name__=='__main__': unittest.main()
