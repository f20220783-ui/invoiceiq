"""Real HTTP smoke tests against a temporary localhost service, never production."""
import unittest, tempfile, threading, json, time, urllib.request, urllib.error, http.cookiejar, base64, os
from pathlib import Path
from unittest.mock import patch
from http.server import ThreadingHTTPServer
import app, engine, workflow, ops

class HTTPTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.previous=engine.DB;engine.DB=Path(self.tmp.name)/'http.sqlite3'
        self.env=patch.dict(os.environ,{'DEMO_PASSWORD':'test-gateway-only','INVOICEIQ_USERS_JSON':'','GEMINI_API_KEY':'','OPENAI_API_KEY':''});self.env.start()
        engine.init();workflow.init()
        try:self.server=ThreadingHTTPServer(('127.0.0.1',0),app.Handler)
        except PermissionError:self.env.stop();engine.DB=self.previous;self.tmp.cleanup();self.skipTest('Local sockets unavailable in sandbox')
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.url='http://127.0.0.1:'+str(self.server.server_port)
        self.cookies=http.cookiejar.CookieJar();self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.cookies))
    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.thread.join();engine.DB=self.previous;self.env.stop();self.tmp.cleanup()
    def call(self,path,body=None,expected=200,gateway=True,raw=False,extra_headers=None):
        headers={'Authorization':'Basic '+base64.b64encode(b'demo:test-gateway-only').decode()} if gateway else {}
        if body is not None:
            if isinstance(body,bytes):data=body;headers['Content-Type']='application/pdf'
            else:data=json.dumps(body).encode();headers['Content-Type']='application/json'
        else:data=None
        headers.update(extra_headers or {})
        req=urllib.request.Request(self.url+path,data=data,headers=headers)
        try:
            with self.client.open(req,timeout=20) as r:status=r.status;result=r.read()
        except urllib.error.HTTPError as e:status=e.code;result=e.read()
        self.assertEqual(status,expected,(path,status,result[:200]))
        return result if raw or not result else json.loads(result)
    def wait_run(self,rid):
        for _ in range(160):
            r=self.call('/api/run/'+str(rid))
            if r['status']!='Processing':return r
            time.sleep(.05)
        self.fail('Run timed out')
    def test_end_to_end(self):
        self.call('/health',gateway=False);self.call('/api/dashboard',gateway=False,expected=401,raw=True)
        self.call('/api/upload',b'not PDF',expected=400)
        first=self.call('/api/sample/happy',{},expected=202);self.assertEqual(self.wait_run(first['id'])['status'],'Approved')
        dup=self.call('/api/sample/duplicate',{},expected=202);self.assertEqual(self.wait_run(dup['id'])['status'],'Rejected')
        exc=self.call('/api/sample/ambiguous',{},expected=202);self.assertEqual(self.wait_run(exc['id'])['status'],'Review')
        self.call('/api/backup',expected=403)
        self.call('/api/workflow/role',{'role':'manager'})
        self.call('/api/workflow/assign',{'id':exc['id'],'owner':'analyst','note':'synthetic test'})
        self.assertEqual(self.call('/api/workflow')['assignments'][0]['owner'],'analyst')
        self.call('/api/workflow/role',{'role':'admin'});backup=self.call('/api/backup',raw=True);self.assertTrue(backup.startswith(b'SQLite format 3'))
        self.assertEqual(self.call('/api/monitor')['runs_sampled'],3)
        self.assertEqual(self.call('/api/benchmark/v2')['cases'],42)
    def test_named_login_gate(self):
        cfg={'alice':{'role':'analyst','password_hash':ops.hash_password('test-only-password')},'admin':{'role':'admin','password_hash':ops.hash_password('test-only-admin')}}
        with patch.dict(os.environ,{'INVOICEIQ_USERS_JSON':json.dumps(cfg)}):
            self.call('/api/dashboard',expected=401)
            self.call('/api/auth/login',{'username':'alice','password':'test-only-password'})
            self.assertEqual(self.call('/api/workflow')['actor'],'alice')
            self.call('/api/workflow/role',{'role':'admin'},expected=403)
            self.call('/api/backup',expected=403)
            self.call('/api/auth/logout',{});self.call('/api/dashboard',expected=401)
    def test_automation_routes(self):
        import demo
        token='synthetic-test-token-0123456789-abcdef'
        headers={'Authorization':'Bearer '+token,'X-Filename':'invoice.pdf','X-Sender':'vendor@example.com','X-Message-ID':'test-123'}
        with patch.dict(os.environ,{'INVOICEIQ_INGEST_TOKEN':token}):
            self.call('/api/integration/email',demo.pdf('happy'),gateway=False,expected=401)
            r=self.call('/api/integration/email',demo.pdf('happy'),gateway=False,extra_headers=headers,expected=202)['runs'][0]
            self.assertEqual(self.wait_run(r['id'])['status'],'Approved')
            r2=self.call('/api/integration/email',demo.pdf('happy'),gateway=False,extra_headers=headers,expected=202)['runs'][0]
            self.assertEqual(r2,{'id':r['id'],'new':False})
        self.assertEqual(len(self.call('/api/integrations')['mail']),1)
        csv=b'kind,id,name,status,vendor_id,amount,description,currency\nvendor,V-900,Example Vendor,Approved,,,,\n'
        self.call('/api/procurement/import',csv,extra_headers={'X-Filename':'registry.csv'},expected=403)
        self.call('/api/workflow/role',{'role':'admin'})
        self.assertEqual(self.call('/api/procurement/preview',csv,extra_headers={'X-Filename':'registry.csv'})['count'],1)
        self.assertEqual(self.call('/api/procurement/import',csv,extra_headers={'X-Filename':'registry.csv'})['count'],1)
if __name__=='__main__':unittest.main()
