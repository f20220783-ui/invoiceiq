import io, os, tempfile, unittest
from email.message import EmailMessage
from pathlib import Path
from unittest.mock import patch
import demo, engine, workflow, integrations

class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.previous=engine.DB
        engine.DB=Path(self.tmp.name)/'test.db'
        self.env=patch.dict(os.environ,{'GEMINI_API_KEY':'','OPENAI_API_KEY':''});self.env.start()
        engine.init();workflow.init()
    def tearDown(self):
        engine.DB=self.previous;self.env.stop();self.tmp.cleanup()
    def email(self,sample='ambiguous'):
        m=EmailMessage();m['From']='vendor@example.com';m['Message-ID']='<test@example.com>';m['Subject']='Invoice'
        m.set_content('Please process.');m.add_attachment(demo.pdf(sample),maintype='application',subtype='pdf',filename='invoice.pdf')
        return m.as_bytes()
    def test_email_replay_and_drafts(self):
        sender,mid,pdfs=integrations.parse_email(self.email())
        first=integrations.ingest(sender,mid,pdfs,'eml')
        self.assertTrue(first[0]['new'])
        self.assertEqual(integrations.ingest(sender,mid,pdfs,'eml'),[{'id':first[0]['id'],'new':False}])
        engine.run(first[0]['id'],workflow=True);integrations.sync();integrations.sync()
        rows=integrations.snapshot()['notices']
        self.assertEqual(len(rows),3)
        ack=next(r for r in rows if r['kind']=='Receipt')
        self.assertEqual(ack['status'],'Draft')
        with self.assertRaises(PermissionError): integrations.approve_notice('analyst',{'id':ack['id'],'note':'verified'})
        with self.assertRaises(ValueError): integrations.export_notice('manager',ack['id'])
        integrations.approve_notice('manager',{'id':ack['id'],'note':'checked vendor address'})
        self.assertIn(b'To: vendor@example.com',integrations.export_notice('manager',ack['id']))
    def test_import_preview_commit_and_atomic_failure(self):
        header=','.join(integrations.HEADERS)+'\n'
        good=(header+'vendor,V-900,Example Supplies,Approved,,,,\npo,PO-900,,,V-900,123.45,Supplies,INR\n').encode()
        self.assertEqual(integrations.import_sheet('admin',good,'registry.csv',False)['count'],2)
        with engine.connect() as c:self.assertIsNone(c.execute("SELECT 1 FROM vendors WHERE id='V-900'").fetchone())
        with self.assertRaises(PermissionError):integrations.import_sheet('analyst',good,'registry.csv',True)
        bad=(header+'vendor,V-900,Example Supplies,Approved,,,,\npo,PO-900,,,V-900,123.456,Supplies,INR\n').encode()
        with self.assertRaises(ValueError):integrations.import_sheet('admin',bad,'registry.csv',True)
        with engine.connect() as c:self.assertIsNone(c.execute("SELECT 1 FROM vendors WHERE id='V-900'").fetchone())
        self.assertEqual(integrations.import_sheet('admin',good,'registry.csv',True)['count'],2)
        with self.assertRaises(ValueError):integrations.import_sheet('admin',good,'registry.csv',True)
        with engine.connect() as c:self.assertEqual(c.execute("SELECT amount FROM pos WHERE id='PO-900'").fetchone()[0],12345)
    def test_xlsx(self):
        try:import openpyxl
        except ImportError:self.skipTest('openpyxl unavailable')
        b=openpyxl.Workbook();b.active.append(integrations.HEADERS);b.active.append(['vendor','V-888','Spreadsheet Vendor','Approved','','','',''])
        buf=io.BytesIO();b.save(buf)
        self.assertEqual(integrations.import_sheet('admin',buf.getvalue(),'registry.xlsx',True)['count'],1)
    def test_invalid_email(self):
        with self.assertRaises(ValueError):integrations.parse_email(b'From: bad\n\nNo invoice')
        with self.assertRaises(ValueError):integrations.attachment('bad.pdf',b'not PDF')

if __name__=='__main__': unittest.main()
