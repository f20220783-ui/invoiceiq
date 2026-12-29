"""Run with python app.py; optional PyMuPDF/Tesseract/OpenAI integration."""
import json, os, threading, base64, hmac
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, unquote
import engine, demo

ROOT=Path(__file__).parent
MAX=10*1024*1024
WORKERS=threading.BoundedSemaphore(2)
class Handler(BaseHTTPRequestHandler):
    def send(self, data, status=200, mime='application/json'):
        if not isinstance(data,bytes): data=json.dumps(data).encode()
        self.send_response(status); self.send_header('Content-Type',mime); self.send_header('Content-Length',str(len(data))); self.send_header('Cache-Control','no-store'); self.end_headers(); self.wfile.write(data)
    def do_GET(self):
        p=urlparse(self.path).path
        if p=='/health': return self.send({'status':'ok'})
        if not self.authorized(): return
        if p=='/': return self.send((ROOT/'index.html').read_bytes(),mime='text/html; charset=utf-8')
        if p=='/api/dashboard': return self.send(engine.dashboard())
        if p=='/api/benchmark':
            file=ROOT/'benchmark_results.json'
            return self.send(json.loads(file.read_text(encoding='utf-8'))) if file.exists() else self.send({'error':'Benchmark has not been run'},404)
        if p=='/api/samples': return self.send([{'id':k,'name':v[0]} for k,v in demo.CASES.items()])
        if p.startswith('/sample/'):
            name=p.split('/')[-1].removesuffix('.pdf')
            return self.send(demo.pdf(name),mime='application/pdf') if name in demo.CASES else self.send({'error':'Unknown sample'},404)
        if p.startswith('/api/run/'):
            try:
                parts=p.split('/'); rid=int(parts[3]); row=engine.get_run(rid)
                if not row: return self.send({'error':'Not found'},404)
                if len(parts)==5 and parts[4]=='pdf':
                    with engine.connect() as c: data=c.execute('SELECT source FROM runs WHERE id=?',(rid,)).fetchone()[0]
                    return self.send(data,mime='application/pdf')
                return self.send(row)
            except (ValueError,IndexError): return self.send({'error':'Invalid ID'},400)
        return self.send({'error':'Not found'},404)
    def do_POST(self):
        p=urlparse(self.path).path
        if not self.authorized(): return
        if p.startswith('/api/review/'):
            try:
                rid=int(p.split('/')[-1]); n=int(self.headers.get('Content-Length',0))
                if n<=0 or n>10000: raise ValueError('Invalid review payload length')
                obj=json.loads(self.rfile.read(n)); r=engine.resolve(rid,obj.get('action'),obj.get('reviewer'),obj.get('note'),obj.get('po_number')); return self.send(r)
            except (ValueError,TypeError,AttributeError) as e: return self.send({'error':str(e)},400)
        if p=='/api/upload':
            try: n=int(self.headers.get('Content-Length',0))
            except ValueError: return self.send({'error':'Invalid length'},400)
            if n<=0 or n>MAX: return self.send({'error':'PDF must be between 1 byte and 10 MB'},400)
            data=self.rfile.read(n); filename=unquote(self.headers.get('X-Filename','invoice.pdf'))[:200]
        elif p.startswith('/api/sample/'):
            name=p.split('/')[-1]
            if name not in demo.CASES: return self.send({'error':'Unknown sample'},404)
            data=demo.pdf(name); filename=name+'.pdf'
        else: return self.send({'error':'Not found'},404)
        if not data.startswith(b'%PDF-'): return self.send({'error':'Expected PDF document'},400)
        if not WORKERS.acquire(blocking=False): return self.send({'error':'Processing capacity reached. Please wait and retry.'},429)
        try: rid=engine.create_run(filename,data)
        except Exception:
            WORKERS.release(); raise
        def worker():
            try: engine.run(rid)
            finally: WORKERS.release()
        threading.Thread(target=worker,daemon=True).start(); return self.send({'id':rid},202)

    def authorized(self):
        password=os.getenv('DEMO_PASSWORD')
        if not password: return True
        expected='Basic '+base64.b64encode(('demo:'+password).encode()).decode()
        if hmac.compare_digest(self.headers.get('Authorization',''),expected): return True
        self.send_response(401); self.send_header('WWW-Authenticate','Basic realm="InvoiceIQ demo"'); self.send_header('Content-Length','0'); self.end_headers(); return False

if __name__=='__main__':
    engine.init(); port=int(os.getenv('PORT','8765')); host=os.getenv('HOST','127.0.0.1'); print(f'InvoiceIQ running at http://{host}:{port}',flush=True); ThreadingHTTPServer((host,port),Handler).serve_forever()
