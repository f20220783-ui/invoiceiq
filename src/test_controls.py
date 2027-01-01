import tempfile, unittest, urllib.error, json, importlib.util
from pathlib import Path
from unittest.mock import patch
import engine, controls, workflow, demo
class ControlTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.old=engine.DB;engine.DB=Path(self.tmp.name)/'test.db';engine.init();workflow.init()
    def tearDown(self):engine.DB=self.old;self.tmp.cleanup()
    def run_case(self,case):
        rid=engine.create_run(case+'.pdf',demo.pdf(case));engine.run(rid,workflow=True);return engine.get_run(rid)
    def test_near_duplicate_review_and_clear(self):
        a=self.run_case('near-base');self.assertEqual(a['status'],'Approved')
        b=self.run_case('near-variant');self.assertEqual(b['status'],'Review')
        self.assertEqual(b['payload']['fuzzy_candidates'][0]['id'],a['id'])
        self.assertEqual(b['payload']['fuzzy_candidates'][0]['amount_delta_pct'],1.0)
        c=engine.resolve(b['id'],'confirm_fuzzy','analyst','Compared original PDFs; separate invoice for demo',workflow=True)
        self.assertEqual(c['status'],'Review');self.assertEqual(c['payload']['workflow']['required'],['manager'])
        self.assertEqual(workflow.signoff('manager',{'id':b['id'],'decision':'approve','note':'Verified distinct obligation'})['status'],'Approved')
        self.assertEqual(self.run_case('near-base')['status'],'Rejected')
    def test_policy_version_permissions_and_validation(self):
        p=controls.policy();self.assertEqual(p['version'],1)
        obj={**p,'manager_paise':100000,'dual_paise':200000,'note':'Test stricter approval policy'}
        with self.assertRaises(PermissionError):controls.save_policy('analyst',obj)
        new=controls.save_policy('admin',obj);self.assertEqual(new['version'],2)
        with self.assertRaises(ValueError):controls.save_policy('admin',obj)
        r=self.run_case('happy');self.assertEqual(r['status'],'Review');self.assertEqual(r['payload']['workflow']['required'],['analyst','manager']);self.assertEqual(r['payload']['policy_config']['version'],2)
        controls.save_policy('admin',{**new,'manager_paise':2500000,'dual_paise':5000000,'require_itemization':True,'note':'Require line items'})
        self.assertEqual(engine.get_run(r['id'])['payload']['policy_config']['version'],2)
        b=self.run_case('partial-a');self.assertIn('Policy itemization',[x['name'] for x in b['payload']['checks'] if x['status']=='Review'])
        self.assertEqual(len(workflow.snapshot('admin')['audit']),3)
    def test_new_duplicate_at_final_signoff(self):
        # Both variants are staged before either is approved. The final stage rechecks approved history.
        p=controls.policy();controls.save_policy('admin',{**p,'manager_paise':0,'note':'Manager reviews all'})
        a=self.run_case('near-base');b=self.run_case('near-variant')
        self.assertEqual(workflow.signoff('manager',{'id':a['id'],'decision':'approve','note':'Verified'})['status'],'Approved')
        with self.assertRaisesRegex(ValueError,'potential duplicate'):workflow.signoff('manager',{'id':b['id'],'decision':'approve','note':'Verified'})
    @unittest.skipUnless(importlib.util.find_spec("fitz"), "PyMuPDF not installed locally; verify on Docker deployment")
    def test_pdf_exact_evidence_and_immutable_source(self):
        r=self.run_case('happy');m=controls.evidence(r['id']);self.assertTrue(m['fields']['invoice_number']['pages'])
        page=m['fields']['invoice_number']['pages'][0]['page'];assert controls.evidence_png(r['id'],'invoice_number',page).startswith(b'\x89PNG')
        with engine.connect() as c:self.assertEqual(c.execute('SELECT source FROM runs WHERE id=?',(r['id'],)).fetchone()[0],demo.pdf('happy'))
    def test_retry_transient_and_nontransient(self):
        rec=[];fail=urllib.error.HTTPError('https://example.invalid',503,'unavailable',{},None)
        with patch('controls.time.sleep',return_value=None):
            it=iter([fail,fail,{'ok':True}])
            def call():
                v=next(it)
                if isinstance(v,Exception):raise v
                return v
            self.assertEqual(controls.retry_ai(call,rec,sleep=lambda _:None),{'ok':True})
        self.assertEqual([x['outcome'] for x in rec],['Transient failure','Transient failure','Success'])
        rec=[]
        with self.assertRaises(ValueError):controls.retry_ai(lambda:(_ for _ in ()).throw(ValueError('malformed')),rec,sleep=lambda _:None)
        self.assertEqual(len(rec),1)
    def test_restart_recovery_and_retry_original(self):
        rid=engine.create_run('interrupted.pdf',demo.pdf('happy'));controls.recover_interrupted()
        self.assertEqual(engine.get_run(rid)['status'],'Error')
        obj={'id':rid,'note':'Recover interrupted processing'}
        with self.assertRaises(PermissionError):controls.prepare_retry('auditor',obj)
        new=controls.prepare_retry('analyst',obj);self.assertEqual(engine.get_run(rid)['status'],'Superseded')
        with self.assertRaises(ValueError):controls.prepare_retry('analyst',obj)
        engine.run(new,workflow=True);self.assertEqual(engine.get_run(new)['status'],'Approved')
    def test_ocr_matching_no_guesses(self):
        words=[('Invoice','r1'),('Number:','r2'),('ABC-12','r3'),('Date:','r4')]
        self.assertEqual(controls.ocr_match(words,'Invoice Number: ABC-12'),['r1','r2','r3'])
        self.assertEqual(controls.ocr_match(words,'Invoice Number: ABC-13'),[])
    def test_strict_reference(self):
        p=controls.policy();controls.save_policy('admin',{**p,'strict_po_reference':True,'note':'Require explicit PO'})
        r=self.run_case('ambiguous')
        with self.assertRaisesRegex(ValueError,'explicit PO'):engine.resolve(r['id'],'confirm_po','analyst','Verified candidate','PO-1044',workflow=True)
if __name__=='__main__':unittest.main()
