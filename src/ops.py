"""Optional named authentication, review assignment, SLA escalation and portable backup."""
import os, json, re, secrets, hashlib, hmac, time, threading, sqlite3, tempfile, contextvars
from datetime import datetime, timezone
from http.cookies import SimpleCookie
from pathlib import Path
import engine

ACTOR=contextvars.ContextVar('actor',default=None)
LOCK=threading.Lock()
SESSIONS={}
FAILURES={}
TTL=8*3600
def users():
    raw=os.getenv('INVOICEIQ_USERS_JSON','')
    if not raw:return {}
    u=json.loads(raw)
    if not isinstance(u,dict) or not u:raise ValueError('Invalid named account configuration')
    for name,x in u.items():
        if not re.fullmatch(r'[a-zA-Z0-9_.-]{1,40}',name) or x.get('role') not in ('analyst','manager','auditor','admin') or not re.fullmatch(r'[0-9a-f]{32}:[0-9a-f]{64}',x.get('password_hash','')):raise ValueError('Invalid named account configuration')
    if not any(x['role']=='admin' for x in u.values()):raise ValueError('Named accounts require an administrator')
    return u
def named():return bool(os.getenv('INVOICEIQ_USERS_JSON',''))
def hash_password(password,salt=None):
    salt=salt or secrets.token_hex(16)
    return salt+':'+hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt),600000).hex()
def login(name,password,key):
    if not named():raise PermissionError('Named authentication is disabled')
    if not isinstance(name,str) or not isinstance(password,str) or len(name)>40 or len(password)>256:raise PermissionError('Invalid credentials')
    now=time.time()
    with LOCK:
        for k,v in list(FAILURES.items()):
            if v[1]<now:FAILURES.pop(k,None)
        count,until=FAILURES.get(key,(0,now+300))
        if count>=8:raise PermissionError('Too many attempts; wait five minutes')
        if len(FAILURES)>=10000 and key not in FAILURES:raise PermissionError('Login temporarily unavailable')
        FAILURES[key]=(count+1,until)
    entry=users().get(name);stored=entry['password_hash'] if entry else '0'*32+':'+'0'*64
    valid=hmac.compare_digest(hash_password(password,stored.split(':')[0]),stored)
    if not entry or not valid:raise PermissionError('Invalid credentials')
    token=secrets.token_urlsafe(32)
    with LOCK:
        FAILURES.pop(key,None)
        for k,v in list(SESSIONS.items()):
            if v[1]<now:SESSIONS.pop(k,None)
        if len(SESSIONS)>=10000:raise PermissionError('Session capacity reached')
        SESSIONS[hashlib.sha256(token.encode()).hexdigest()]=(name,now+TTL)
    return token
def session_key(headers):
    try:
        c=SimpleCookie();c.load(headers.get('Cookie',''));return hashlib.sha256(c['iq_user'].value.encode()).hexdigest()
    except (KeyError,ValueError,TypeError):return ''
def identity(headers):
    if not named():return None
    with LOCK: record=SESSIONS.get(session_key(headers))
    if record and record[1]>time.time():
        x=users().get(record[0])
        if x:return {'name':record[0],'role':x['role']}
    return None
def logout(headers):
    with LOCK:SESSIONS.pop(session_key(headers),None)
def actor(role):return ACTOR.get() or role
def owners(role):
    if named():return [{'id':name,'label':name,'role':x['role']} for name,x in users().items() if x['role']==role]
    return [{'id':role,'label':{'analyst':'Finance Analyst','manager':'Finance Manager'}[role],'role':role}]
def required_role(p):
    w=p.get('workflow',{});req=w.get('required',[]);a=w.get('approvals',[])
    return req[len(a)] if len(a)<len(req) else 'analyst'
def init(c):
    c.execute("""CREATE TABLE IF NOT EXISTS exception_owners(run_id INTEGER PRIMARY KEY,owner TEXT NOT NULL,role TEXT NOT NULL,created TEXT DEFAULT CURRENT_TIMESTAMP,FOREIGN KEY(run_id) REFERENCES runs(id))""")
    c.execute("""CREATE TABLE IF NOT EXISTS escalations(run_id INTEGER PRIMARY KEY,created TEXT DEFAULT CURRENT_TIMESTAMP,FOREIGN KEY(run_id) REFERENCES runs(id))""")
def assign(role,obj):
    import workflow
    workflow.require(role,'assign')
    rid=int(obj['id']);note=workflow.note_for(obj);owner=str(obj.get('owner',''))
    with engine.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        r=c.execute('SELECT status,payload FROM runs WHERE id=?',(rid,)).fetchone()
        if not r or r['status']!='Review':raise ValueError('Only open review invoices can be assigned')
        target=required_role(json.loads(r['payload']))
        if owner not in [x['id'] for x in owners(target)]:raise ValueError('Choose a reviewer for the current stage')
        old=c.execute('SELECT * FROM exception_owners WHERE run_id=?',(rid,)).fetchone()
        c.execute('INSERT INTO exception_owners(run_id,owner,role) VALUES(?,?,?) ON CONFLICT(run_id) DO UPDATE SET owner=excluded.owner,role=excluded.role,created=CURRENT_TIMESTAMP',(rid,owner,target))
        workflow.audit(c,rid,role,'Exception assigned',note,dict(old) if old else None,{'owner':owner,'role':target})
    return {'id':rid,'owner':owner,'role':target}
def check_owner(c,rid,role):
    if not named():return
    r=c.execute('SELECT owner,role FROM exception_owners WHERE run_id=?',(rid,)).fetchone()
    if r and r['role']==role and any(x['id']==r['owner'] for x in owners(role)) and r['owner']!=actor(role):
        raise PermissionError('This review is assigned to another reviewer; ask the manager to reassign it')
def retention():
    # Review recommendation, not an automatic deletion rule; financial audit history stays intact.
    days=int(os.getenv('INVOICEIQ_RETENTION_REVIEW_DAYS','90'))
    if not 30<=days<=3650:days=90
    with engine.connect() as c:
        count=c.execute("SELECT COUNT(*) FROM runs WHERE datetime(created)<=datetime('now',?) AND status NOT IN ('Processing','Review')",(f'-{days} days',)).fetchone()[0]
    return {'review_days':days,'completed_records_due':count}
def sweep():
    import workflow
    with engine.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        # Audit only once per run. Escalation never changes authorization or current stage.
        rows=c.execute("SELECT id FROM runs WHERE status='Review' AND datetime(created)<=datetime('now','-24 hours') AND id NOT IN (SELECT run_id FROM escalations)").fetchall()
        for r in rows:
            c.execute('INSERT INTO escalations(run_id) VALUES(?)',(r['id'],))
            workflow.audit(c,r['id'],'system','SLA escalated','24h review SLA exceeded; notify manager via workspace queue.',None,{'escalated':True})
    return len(rows)
def worker():
    while True:
        try:sweep()
        except Exception:pass
        time.sleep(60)
def snapshot():
    with engine.connect() as c:
        rows=c.execute("SELECT id,status,payload,created FROM runs WHERE status='Review' ORDER BY created,id").fetchall()
        assigned={x['run_id']:dict(x) for x in c.execute('SELECT * FROM exception_owners')}
        escalated={x['run_id']:x['created'] for x in c.execute('SELECT * FROM escalations')}
    now=datetime.now(timezone.utc); result=[]
    for r in rows:
        target=required_role(json.loads(r['payload'])); a=assigned.get(r['id'])
        if a and (a['role']!=target or not any(x['id']==a['owner'] for x in owners(target))):a=None
        try:age=max(0,(now-datetime.fromisoformat(r['created']).replace(tzinfo=timezone.utc)).total_seconds()/3600)
        except ValueError:age=0
        result.append({'id':r['id'],'stage_role':target,'owner':a['owner'] if a else None,'age_hours':round(age,1),'escalated_at':escalated.get(r['id']),'sla_breach':age>=24})
    return result
def backup():
    # Consistent copy includes invoice source BLOBs and audit history, but never environment secrets.
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/'snapshot.sqlite3'
        with engine.connect() as source:
            dest=sqlite3.connect(path)
            try:
                source.backup(dest)
                if dest.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise RuntimeError('Backup integrity check failed')
            finally:dest.close()
        return path.read_bytes()
def validate_pdf(data):
    if not data.startswith(b'%PDF-'):raise ValueError('Expected PDF document')
    try:
        import fitz
    except ImportError:
        if os.getenv('RENDER'):raise ValueError('PDF validation unavailable')
        return
    try:
        with fitz.open(stream=data,filetype='pdf') as doc:
            if doc.needs_pass or not 1<=len(doc)<=20:raise ValueError('PDF must be unencrypted and contain 1–20 pages')
            if doc.embfile_count():raise ValueError('PDF attachments are not supported')
            for page in doc:
                if max(page.rect.width,page.rect.height)>2400 or min(page.rect.width,page.rect.height)<10:raise ValueError('Unsupported PDF page dimensions')
    except (RuntimeError,ValueError) as e:raise ValueError('Invalid, encrypted or unsupported PDF') from e
