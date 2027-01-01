"""Bounded, password-free sandbox; never mount the authenticated workspace DB."""
import collections
import os
import threading
import time
from http.cookies import SimpleCookie
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import app
import engine
import workflow

LIMIT = 2 * 1024 * 1024
MAX_RUNS = 100
MAX_DB = 80 * 1024 * 1024
LOCK = threading.Lock()
REQUESTS = collections.deque()
INGEST = collections.deque()
DISABLED_POST = {
    '/api/integration/email', '/api/email/upload', '/api/procurement/import',
    '/api/workflow/registry', '/api/workflow/policy',
    '/api/communications/approve', '/api/auth/login', '/api/auth/logout',
}
DISABLED_GET = {'/api/backup'}
NOTICE = b'''<p id="public-upload-notice" role="note" class="muted" style="margin:10px 0 0;font-size:12px;line-height:1.5"><strong>Demo workspace.</strong> Upload non-confidential test invoices only (2 MB each). Documents and processing history are visible to other visitors.</p>'''
BASE_ROLE = workflow.role_for


def demo_role(headers):
    """Use a separate cookie from the authenticated workspace on this hostname."""
    cookie = SimpleCookie()
    try:
        cookie.load(headers.get('Cookie', ''))
        value = cookie['iq_demo_role'].value
    except (KeyError, ValueError):
        value = ''
    return BASE_ROLE({'Cookie': 'iq_role=' + value})


def permit(deque, cap, seconds):
    now = time.monotonic()
    while deque and now - deque[0] >= seconds:
        deque.popleft()
    if len(deque) >= cap:
        return False
    deque.append(now)
    return True


class DemoHandler(app.Handler):
    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    def send_header(self, keyword, value):
        if keyword.lower() == 'set-cookie' and value.startswith('iq_role='):
            value = value.replace('iq_role=', 'iq_demo_role=', 1)
        super().send_header(keyword, value)

    def do_GET(self):
        path = urlparse(self.path).path
        if path in DISABLED_GET or path.startswith('/api/communications/export/'):
            return self.send({'error': 'Export is disabled in the shared public sandbox.'}, 403)
        if path == '/':
            html = (app.ROOT / 'index.html').read_bytes()
            upload_marker = b'<input type="file" id="file" accept="application/pdf" hidden>'
            if upload_marker in html:
                html = html.replace(upload_marker, upload_marker + NOTICE, 1)
            else:
                # Keep the disclosure visible if a future UI changes the upload markup.
                html = html.replace(b'<main class="main">', b'<main class="main">' + NOTICE, 1)
            html = html.replace(b'10 MB', b'2 MB').replace(b'f.size>10*1024*1024', b'f.size>2*1024*1024')
            return self.send(html, mime='text/html; charset=utf-8')
        return super().do_GET()

    def do_POST(self):
        path = urlparse(self.path).path
        if path in DISABLED_POST:
            return self.send({'error': 'This action is available only in the protected workspace.'}, 403)
        try:
            n = int(self.headers.get('Content-Length', '0'))
        except ValueError:
            return self.send({'error': 'Invalid request size'}, 400)
        if n < 0 or n > LIMIT:
            return self.send({'error': 'Public demo requests are limited to 2 MB.'}, 413)
        creates = path == '/api/upload' or path.startswith('/api/sample/') or path in (
            '/api/workflow/correct', '/api/workflow/retry')
        if not LOCK.acquire(blocking=False):
            return self.send({'error': 'Demo busy; please retry shortly.'}, 429)
        try:
            if not permit(REQUESTS, 30, 60):
                return self.send({'error': 'Public demo request limit reached; retry in one minute.'}, 429)
            if creates:
                if not permit(INGEST, 12, 60):
                    return self.send({'error': 'Public demo processing limit reached; retry in one minute.'}, 429)
                with engine.connect() as conn:
                    count = conn.execute('SELECT COUNT(*) FROM runs').fetchone()[0]
                    size = conn.execute('PRAGMA page_count').fetchone()[0] * conn.execute('PRAGMA page_size').fetchone()[0]
                if count >= MAX_RUNS or size >= MAX_DB:
                    return self.send({'error': 'Public demo capacity reached. Existing results remain viewable.'}, 429)
            return super().do_POST()
        finally:
            LOCK.release()


class DemoServer(ThreadingHTTPServer):
    slots = threading.BoundedSemaphore(16)
    daemon_threads = True

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()


def main():
    # Refuse startup if somebody accidentally gives this public sandbox secrets
    # or the original workspace's database/identity configuration.
    names = ('DEMO_PASSWORD', 'GEMINI_API_KEY', 'OPENAI_API_KEY', 'INVOICEIQ_INGEST_TOKEN',
             'INVOICEIQ_USERS_JSON', 'INVOICEIQ_ROLE_ANALYST', 'INVOICEIQ_ROLE_MANAGER',
             'INVOICEIQ_ROLE_AUDITOR', 'INVOICEIQ_ROLE_ADMIN')
    if any(os.getenv(k) for k in names):
        raise RuntimeError('Secret configuration is not allowed in public demo')
    if Path(engine.DB).resolve() != Path('/demo-data/demo.sqlite3').resolve():
        raise RuntimeError('Public demo requires its isolated database path')
    workflow.role_for = demo_role
    app.WORKERS = threading.BoundedSemaphore(1)
    engine.init()
    workflow.init()
    app.controls.recover_interrupted()
    threading.Thread(target=app.ops.worker, daemon=True).start()
    threading.Thread(target=app.integrations.worker, daemon=True).start()
    DemoServer(('0.0.0.0', 8765), DemoHandler).serve_forever()


if __name__ == '__main__':
    main()
