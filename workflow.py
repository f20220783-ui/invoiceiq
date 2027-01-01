"""Synthetic AP workflow: authorization, approval routing, revision history and readiness."""
import json, os, secrets, hmac, hashlib, time, re
from datetime import datetime, timezone, timedelta
from http.cookies import SimpleCookie
import engine, ops
ROLES=('analyst','manager','auditor','admin')
PERMISSIONS={'analyst':{'intake','correct','review','analyst_signoff'},'manager':{'manager_signoff','readiness','assign'},'auditor':set(),'admin':{'registry','readiness','policy','assign','backup'}}
SECRET=secrets.token_bytes(32)
def secure_mode(): return ops.named() or any(os.getenv('INVOICEIQ_ROLE_'+r.upper()) for r in ROLES)
def session(role,code):
    if ops.named():raise PermissionError('Role switching disabled for named accounts')
    if role not in ROLES: raise ValueError('Unknown role')
    if secure_mode():
        key=os.getenv('INVOICEIQ_ROLE_'+role.upper())
        if not key or not hmac.compare_digest(str(code or ''),key): raise PermissionError('Invalid role access code')
    raw=f'{role}:{int(time.time())+8*3600}:{secrets.token_hex(8)}'
    return raw+'.'+hmac.new(SECRET,raw.encode(),hashlib.sha256).hexdigest()
def role_for(headers):
    if ops.named():
        user=ops.identity(headers)
        return user['role'] if user else 'auditor'
    try:
        c=SimpleCookie(); c.load(headers.get('Cookie','')); t=c['iq_role'].value; raw,mac=t.rsplit('.',1)
        r,exp,_=raw.split(':')
        if r in ROLES and int(exp)>time.time() and hmac.compare_digest(mac,hmac.new(SECRET,raw.encode(),hashlib.sha256).hexdigest()): return r
    except (KeyError,ValueError,TypeError): pass
    return 'auditor' if secure_mode() else 'analyst'
def require(role,permission):
    if permission not in PERMISSIONS.get(role,set()): raise PermissionError('This action is not permitted for the '+role+' role')
def init():
    with engine.connect() as c:
        c.executescript("""CREATE TABLE IF NOT EXISTS workflow_audit(id INTEGER PRIMARY KEY AUTOINCREMENT,run_id INTEGER,actor TEXT NOT NULL,action TEXT NOT NULL,note TEXT NOT NULL,before_json TEXT,after_json TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS readiness(run_id INTEGER PRIMARY KEY,actor TEXT NOT NULL,note TEXT NOT NULL,created TEXT DEFAULT CURRENT_TIMESTAMP,FOREIGN KEY(run_id) REFERENCES runs(id));
        CREATE TABLE IF NOT EXISTS revisions(old_id INTEGER UNIQUE,new_id INTEGER UNIQUE,actor TEXT,note TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);""")
        ops.init(c)
        import integrations
        integrations.init(c)
def audit(c,rid,actor,action,note,before=None,after=None):
    c.execute('INSERT INTO workflow_audit(run_id,actor,action,note,before_json,after_json) VALUES(?,?,?,?,?,?)',(rid,ops.actor(actor),action,note,json.dumps(before) if before is not None else None,json.dumps(after) if after is not None else None))
def note_for(obj):
    n=obj.get('note','')
    if not isinstance(n,str) or not 3<=len(n.strip())<=1000: raise ValueError('Enter a reason (3-1000 characters)')
    return n.strip()
def route(total,corrected=False,policy=None):
    from controls import DEFAULT
    pol=policy or DEFAULT
    return (['analyst','manager'] if total>=pol['dual_paise'] else ['manager']) if corrected or total>=pol['manager_paise'] else []
def append_event(c,rid,stage,status,detail):
    c.execute('INSERT INTO events(run_id,stage,status,detail) VALUES(?,?,?,?)',(rid,stage,status,detail))
def signoff(role,obj):
    rid=int(obj['id']); note=note_for(obj); require(role,role+'_signoff')
    with engine.connect() as c:
        c.execute('BEGIN IMMEDIATE'); r=c.execute('SELECT * FROM runs WHERE id=?',(rid,)).fetchone()
        if not r or r['status']!='Review': raise ValueError('Run is not awaiting approval')
        p=json.loads(r['payload']); f=p['fields']; wf=p.get('workflow',{}); steps=wf.get('required',[]); approvals=wf.get('approvals',[])
        if len(approvals)>=len(steps) or steps[len(approvals)]!=role: raise ValueError('Not the current approval stage')
        ops.check_owner(c,rid,role)
        if obj.get('decision') not in ('approve','reject'): raise ValueError('Choose approve or reject')
        old=json.loads(json.dumps(wf))
        status='Review'
        if obj['decision']=='reject': status='Rejected'; reason='Rejected by '+role+': '+note; wf['state']='Rejected'
        else:
            if any(x['status']!='Passed' for x in p['checks']): raise ValueError('Unresolved controls')
            approvals.append({'role':role,'actor':ops.actor(role),'note':note,'at':datetime.now(timezone.utc).isoformat()}); wf['approvals']=approvals
            if len(approvals)<len(steps): reason='Awaiting '+steps[len(approvals)]+' approval'; wf['state']=reason
            else:
                po=c.execute('SELECT * FROM pos WHERE id=?',(r['po_number'],)).fetchone(); v=c.execute('SELECT * FROM vendors WHERE id=?',(r['vendor_id'],)).fetchone()
                if not po or not v or v['status']!='Approved' or v['name'].casefold()!=str(f['vendor_name']).casefold() or po['vendor_id']!=r['vendor_id'] or po['currency']!=f['currency']: raise ValueError('Vendor or PO changed; route invoice for correction')
                dup=c.execute("SELECT id FROM runs WHERE id!=? AND status='Approved' AND (digest=? OR (vendor_id=? AND invoice_number=? COLLATE NOCASE))",(rid,r['digest'],r['vendor_id'],r['invoice_number'])).fetchone()
                if dup: raise ValueError('Duplicate already approved; reject this invoice')
                import controls
                matches=controls.fuzzy(c,rid,f,r['total'],r['po_number'],p.get('policy_config',controls.DEFAULT))
                if any(x['id'] not in p.get('fuzzy_acknowledged',[]) for x in matches):raise ValueError('A new potential duplicate appeared; approval blocked. Reject and reprocess for review.')
                used=c.execute("SELECT COALESCE(SUM(total),0) FROM runs WHERE po_number=? AND status='Approved'",(r['po_number'],)).fetchone()[0]; remaining=po['amount']-used
                if not r['total'] or r['total']>remaining: raise ValueError('PO balance changed; approval blocked')
                receipt=engine.three_way(c,r['po_number'],p.get('items',[]))
                if receipt and receipt['status']!='Passed': raise ValueError('Receipt availability changed; approval blocked')
                p['three_way']=receipt; p['balance']={'authorized':po['amount'],'previous':used,'remaining_before':remaining,'invoice':r['total'],'remaining_after':remaining-r['total']}
                status='Approved'; reason='All staged approvals and refreshed financial controls passed. No payment initiated.'; wf['state']='Approved'
        p['workflow']=wf;p['reason']=reason
        c.execute('UPDATE runs SET status=?,stage=?,payload=? WHERE id=?',(status,'Workflow approval',json.dumps(p),rid))
        append_event(c,rid,'Workflow approval',status,role+': '+note)
        audit(c,rid,role,'Approval sign-off' if obj['decision']=='approve' else 'Approval rejected',note,old,wf)
    return engine.get_run(rid)
def correct(role,obj):
    require(role,'correct'); rid=int(obj['id']);note=note_for(obj); changes=obj.get('fields')
    if not isinstance(changes,dict) or not changes or any(k not in engine.FIELDS or not isinstance(v,str) or len(v)>200 for k,v in changes.items()): raise ValueError('Invalid field changes')
    with engine.connect() as c:
        c.execute('BEGIN IMMEDIATE'); r=c.execute('SELECT * FROM runs WHERE id=?',(rid,)).fetchone()
        if not r or r['status']!='Review': raise ValueError('Only review invoices can be corrected')
        p=json.loads(r['payload'])
        if p.get('workflow',{}).get('required'): raise ValueError('Pending approvals must be completed or rejected, not edited')
        ops.check_owner(c,rid,role)
        old=p.get('fields',{}); actual={k:v.strip() for k,v in changes.items() if v.strip()!=str(old.get(k) or '')}
        if not actual: raise ValueError('No field changed')
        # Header corrections only, immutable original PDF and item lines. Mandatory manager review after validation.
        new=c.execute('INSERT INTO runs(filename,digest,source) VALUES(?,?,?)',(r['filename'],r['digest'],r['source'])).lastrowid
        c.execute('INSERT INTO revisions(old_id,new_id,actor,note) VALUES(?,?,?,?)',(rid,new,ops.actor(role),note))
        p['reason']='Superseded by revision #'+str(new);c.execute('UPDATE runs SET status=?,stage=?,payload=? WHERE id=?',('Superseded','Revision',json.dumps(p),rid))
        append_event(c,rid,'Revision','Superseded',p['reason'])
        audit(c,rid,role,'Correction submitted',note,old,{**old,**actual,'revision_run':new})
        audit(c,new,role,'Revision created',note,old,{**old,**actual,'original_run':rid})
    engine.run(new,workflow=True,corrections={**p.get("corrections",{}),**actual},revision_of=rid)
    return engine.get_run(new)
def mark_ready(role,obj):
    require(role,'readiness');rid=int(obj['id']);note=note_for(obj)
    with engine.connect() as c:
        c.execute('BEGIN IMMEDIATE');r=c.execute('SELECT * FROM runs WHERE id=?',(rid,)).fetchone()
        if not r or r['status']!='Approved': raise ValueError('Only approved invoices can be marked payment-ready')
        if c.execute('SELECT 1 FROM readiness WHERE run_id=?',(rid,)).fetchone(): raise ValueError('Already marked payment-ready')
        v=c.execute('SELECT status FROM vendors WHERE id=?',(r['vendor_id'],)).fetchone()
        if not v or v['status']!='Approved': raise ValueError('Vendor no longer approved')
        c.execute('INSERT INTO readiness(run_id,actor,note) VALUES(?,?,?)',(rid,ops.actor(role),note));audit(c,rid,role,'Marked payment-ready',note,None,{'ready':True});append_event(c,rid,'Payment readiness','Ready',role+': '+note)
    return {'id':rid,'ready':True}
def registry(role,obj):
    require(role,'registry');note=note_for(obj); ident=str(obj.get('id','')).strip().upper()
    if not re.fullmatch(r'[A-Z0-9-]{3,30}',ident): raise ValueError('Use a valid ID (letters, digits, hyphens)')
    with engine.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        if obj.get('kind')=='vendor':
            name=str(obj.get('name','')).strip();status=obj.get('status')
            if not 2<=len(name)<=120 or status not in ('Approved','Blocked'): raise ValueError('Invalid vendor details')
            prior=c.execute('SELECT * FROM vendors WHERE id=?',(ident,)).fetchone()
            if prior and prior['name']!=name and c.execute('SELECT 1 FROM runs WHERE vendor_id=?',(ident,)).fetchone(): raise ValueError('Cannot rename a vendor with recorded invoice history')
            c.execute('INSERT INTO vendors VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name,status=excluded.status',(ident,name,status))
            after={'id':ident,'name':name,'status':status}
        elif obj.get('kind')=='po':
            vendor=str(obj.get('vendor_id','')).strip().upper();description=str(obj.get('description','')).strip();amount=engine.cents(obj.get('amount'))
            if not 2<=len(description)<=180 or amount<=0: raise ValueError('Invalid PO amount or description')
            v=c.execute('SELECT * FROM vendors WHERE id=?',(vendor,)).fetchone()
            if not v or v['status']!='Approved': raise ValueError('Choose an approved vendor')
            prior=c.execute('SELECT * FROM pos WHERE id=?',(ident,)).fetchone()
            if prior and (prior['vendor_id']!=vendor or prior['currency']!='INR'): raise ValueError('Existing PO vendor/currency cannot change')
            used=c.execute("SELECT COALESCE(SUM(total),0) FROM runs WHERE po_number=? AND status='Approved'",(ident,)).fetchone()[0]
            if amount<used: raise ValueError('PO cannot be reduced below approved commitments')
            c.execute('INSERT INTO pos VALUES(?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET amount=excluded.amount,description=excluded.description',(ident,vendor,'INR',amount,description))
            after={'id':ident,'vendor_id':vendor,'currency':'INR','amount':amount,'description':description}
        else: raise ValueError('Unknown registry kind')
        audit(c,None,role,'Registry '+obj['kind'],note,dict(prior) if prior else None,after)
    return after
def snapshot(role):
    now=datetime.now(timezone.utc)
    with engine.connect() as c:
        rows=c.execute('SELECT id,created,filename,status,stage,invoice_number,vendor_id,po_number,total,payload FROM runs ORDER BY id DESC LIMIT 100').fetchall()
        ready={x['run_id']:dict(x) for x in c.execute('SELECT * FROM readiness')}
        rev={x['new_id']:x['old_id'] for x in c.execute('SELECT * FROM revisions')}
        events=[dict(x) for x in c.execute('SELECT * FROM workflow_audit ORDER BY id DESC LIMIT 200')]
    runs=[]
    for row in rows:
        d=dict(row);p=json.loads(d.pop('payload')); wf=p.get('workflow',{});steps=wf.get('required',[]);ap=wf.get('approvals',[]); nxt=steps[len(ap)] if d['status']=='Review' and len(ap)<len(steps) else None
        try: age=max(0,round((now-datetime.fromisoformat(d['created']).replace(tzinfo=timezone.utc)).total_seconds()/3600,1))
        except (ValueError,TypeError): age=0
        try: due=(datetime.strptime(p['fields']['invoice_date'],'%Y-%m-%d').date()+timedelta(days=30)); overdue=(now.date()-due).days
        except (KeyError,TypeError,ValueError): due=None; overdue=None
        d.update(next_role=nxt,approvals=ap,required=steps,reason=p.get('reason','Processing'),age_hours=age,sla_breach=d['status']=='Review' and age>=24,due_date=str(due) if due else None,days_overdue=max(0,overdue) if overdue is not None else None,ready=ready.get(d['id']),revision_of=rev.get(d['id']),fields=p.get('fields',{}),policy_version=p.get('policy_config',{}).get('version'),retryable=(d['status']=='Error' or (d['status']=='Review' and p.get('ai_retryable') and not nxt)))
        runs.append(d)
    import controls
    reg=engine.dashboard()
    return {'role':role,'permissions':sorted(PERMISSIONS[role]),'demo_roles':not secure_mode(),'runs':runs,'audit':events,'vendors':reg['vendors'],'pos':reg['pos'],'sla_hours':24,'payment_terms_days':30,'policy':controls.policy(),'named_accounts':ops.named(),'actor':ops.actor(role),'assignments':ops.snapshot(),'reviewers':{r:ops.owners(r) for r in ('analyst','manager')},'backup_enabled':True,'retention':ops.retention()}
