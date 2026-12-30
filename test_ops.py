import unittest, tempfile, sqlite3, os, json
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
import engine, workflow, ops, demo
class OperationsTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.old=engine.DB;engine.DB=Path(self.tmp.name)/'test.sqlite3'
        engine.init();workflow.init()
        os.environ.pop('INVOICEIQ_USERS_JSON',None)
    def tearDown(self):
        engine.DB=self.old;self.tmp.cleanup()
    def run_review(self):
        rid=engine.create_run('ambiguous.pdf',demo.pdf('ambiguous'));engine.run(rid,workflow=True);return rid
    def test_assignment_permissions_escalation(self):
        rid=self.run_review()
        with self.assertRaises(PermissionError):ops.assign('analyst',{'id':rid,'owner':'analyst','note':'test'})
        with self.assertRaises(ValueError):ops.assign('manager',{'id':rid,'owner':'manager','note':'wrong stage'})
        r=ops.assign('manager',{'id':rid,'owner':'analyst','note':'Assign review'});self.assertEqual(r['owner'],'analyst')
        with engine.connect() as c:c.execute("UPDATE runs SET created=datetime('now','-25 hours') WHERE id=?",(rid,))
        self.assertEqual(ops.sweep(),1);self.assertEqual(ops.sweep(),0)
        self.assertTrue(ops.snapshot()[0]['escalated_at'])
        self.assertEqual(engine.get_run(rid)['status'],'Review')
    def test_named_identity_and_fixed_role(self):
        cfg={'alice':{'role':'analyst','password_hash':ops.hash_password('test-pass')},'admin':{'role':'admin','password_hash':ops.hash_password('test-admin')}}
        with patch.dict(os.environ,{'INVOICEIQ_USERS_JSON':json.dumps(cfg)}):
            with self.assertRaises(PermissionError):ops.login('alice','wrong','test-addr')
            t=ops.login('alice','test-pass','test-addr')
            headers={'Cookie':'iq_user='+t}
            self.assertEqual(ops.identity(headers)['name'],'alice')
            self.assertEqual(workflow.role_for(headers),'analyst')
            with self.assertRaises(PermissionError):workflow.session('admin','test-admin')
            self.assertIsNone(ops.identity({'Cookie':'iq_user=fake'}))
            ops.logout(headers);self.assertIsNone(ops.identity(headers))
    def test_backup_integrity(self):
        rid=self.run_review();b=ops.backup();p=Path(self.tmp.name)/'copy.sqlite3';p.write_bytes(b)
        with closing(sqlite3.connect(p)) as c:
            self.assertEqual(c.execute('PRAGMA integrity_check').fetchone()[0],'ok')
            self.assertEqual(c.execute('SELECT source FROM runs WHERE id=?',(rid,)).fetchone()[0],demo.pdf('ambiguous'))
    def test_invalid_pdf(self):
        with self.assertRaises(ValueError):ops.validate_pdf(b'not a pdf')
if __name__=='__main__':unittest.main()
