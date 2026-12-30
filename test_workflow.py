import json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import engine, demo, workflow, advanced
class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.old=engine.DB;engine.DB=Path(self.tmp.name)/'test.db';engine.init();workflow.init()
    def tearDown(self):
        engine.DB=self.old;self.tmp.cleanup()
    def run_case(self,case):
        rid=engine.create_run(case+'.pdf',demo.pdf(case));engine.run(rid,workflow=True);return engine.get_run(rid)
    def approve(self,r,role):
        return workflow.signoff(role,dict(id=r['id'],decision='approve',note='Verified against source'))
    def test_staged_approval_and_readiness(self):
        r=self.run_case('partial-a');self.assertEqual(r['status'],'Review');self.assertEqual(r['payload']['workflow']['required'],['analyst','manager'])
        self.assertEqual(engine.dashboard()['pos'][1]['committed'],0)
        with self.assertRaises(ValueError): self.approve(r,'manager')
        with self.assertRaises(PermissionError): self.approve(r,'auditor')
        r=self.approve(r,'analyst');self.assertEqual(r['status'],'Review')
        r=self.approve(r,'manager');self.assertEqual(r['status'],'Approved')
        self.assertEqual(engine.dashboard()['pos'][1]['committed'],5900000)
        self.assertEqual(advanced.analytics()['impact']['auto_approved'],0)
        with self.assertRaises(PermissionError):workflow.mark_ready('analyst',dict(id=r['id'],note='Verified'))
        workflow.mark_ready('manager',dict(id=r['id'],note='Handoff approved'));self.assertTrue(workflow.snapshot('manager')['runs'][0]['ready'])
        with self.assertRaises(ValueError):workflow.mark_ready('manager',dict(id=r['id'],note='Handoff approved'))
    def test_manager_approval_rechecks_duplicate(self):
        r=self.run_case('partial-a');s=self.run_case('partial-a')
        self.approve(r,'analyst');self.approve(r,'manager');self.approve(s,'analyst')
        with self.assertRaises(ValueError):self.approve(s,'manager')
        self.assertEqual(engine.get_run(s['id'])['status'],'Review')
    def test_corrections_keep_pdf_and_original(self):
        r=self.run_case('arithmetic');f=r['payload']['fields'];correct=str(engine.cents(f['subtotal'])/100+engine.cents(f['tax'])/100-engine.cents(f['discount'] or '0')/100)
        v=workflow.correct('analyst',dict(id=r['id'],fields={'total':correct},note='Verified amount against source'))
        self.assertEqual(engine.get_run(r['id'])['status'],'Superseded');self.assertEqual(v['payload']['revision_of'],r['id'])
        self.assertTrue(v['payload']['workflow']['required']);self.assertEqual(v['status'],'Review')
        with engine.connect() as c: self.assertEqual(c.execute('SELECT source FROM runs WHERE id=?',(r['id'],)).fetchone()[0],c.execute('SELECT source FROM runs WHERE id=?',(v['id'],)).fetchone()[0])
        self.assertEqual(self.approve(v,'manager')['status'],'Approved')
        self.assertGreaterEqual(len(workflow.snapshot('auditor')['audit']),3)
    def test_registry_permissions_and_floor(self):
        payload=dict(kind='vendor',id='V-600',name='Synthetic vendor',status='Approved',note='Demo supplier')
        with self.assertRaises(PermissionError):workflow.registry('auditor',payload)
        workflow.registry('admin',payload)
        workflow.registry('admin',dict(kind='po',id='PO-600',vendor_id='V-600',description='Demo PO',amount='1000',note='Synthetic order'))
        self.run_case('happy')
        with self.assertRaises(ValueError):workflow.registry('admin',dict(kind='po',id='PO-1042',vendor_id='V-001',description='Office stationery',amount='100',note='Attempt reduction'))
        self.assertEqual(len(workflow.snapshot('admin')['audit']),2)
    def test_role_session_validation(self):
        with patch.dict('os.environ',{'INVOICEIQ_ROLE_MANAGER':'test-access-code'},clear=False):
            self.assertEqual(workflow.role_for({}),'auditor')
            with self.assertRaises(PermissionError):workflow.session('manager','wrong')
            token=workflow.session('manager','test-access-code')
            self.assertEqual(workflow.role_for({'Cookie':'iq_role='+token}),'manager')
            self.assertEqual(workflow.role_for({'Cookie':'iq_role='+token+'1'}),'auditor')
    def test_legacy_review_routes(self):
        r=self.run_case('ambiguous')
        v=engine.resolve(r['id'],'confirm_po','analyst','Verified against PO','PO-1044',workflow=True)
        self.assertEqual(v['status'],'Review')
        self.assertEqual(v['payload']['workflow']['required'],['manager'])
if __name__=='__main__':unittest.main()
