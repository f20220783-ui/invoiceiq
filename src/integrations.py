"""Bounded email intake, approval-gated communication drafts and procurement import."""
import csv, hashlib, io, json, os, re, time, zipfile
from email import policy
from email.parser import BytesParser
from email.message import EmailMessage
import engine, ops, workflow

MAX_PDF=10*1024*1024
MAX_MAIL=30*1024*1024
MAX_SHEET=2*1024*1024
HEADERS=('kind','id','name','status','vendor_id','amount','description','currency')

def init(c):
    c.executescript("""CREATE TABLE IF NOT EXISTS email_intake(
        run_id INTEGER PRIMARY KEY REFERENCES runs(id), source_key TEXT UNIQUE NOT NULL,
        sender TEXT NOT NULL, message_id TEXT NOT NULL, channel TEXT NOT NULL,
        created TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS communications(
        id INTEGER PRIMARY KEY AUTOINCREMENT,run_id INTEGER NOT NULL REFERENCES runs(id),
        kind TEXT NOT NULL, audience TEXT NOT NULL, recipient TEXT NOT NULL,
        subject TEXT NOT NULL, body TEXT NOT NULL, status TEXT NOT NULL,
        created TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(run_id,kind));
    """)

def address(value):
    s=str(value or '').strip()
    if len(s)>254 or not re.fullmatch(r'[A-Za-z0-9.!#$%&\x27*+/=?^_`{|}~-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,63}',s):
        raise ValueError('A single valid sender email address is required')
    return s.lower()

def attachment(filename,data):
    if not 0<len(data)<=MAX_PDF: raise ValueError('Each PDF must be at most 10 MB')
    ops.validate_pdf(data)
    return re.sub(r'[^a-zA-Z0-9._ -]','_',str(filename or 'invoice.pdf'))[:180] or 'invoice.pdf',data

def parse_email(raw):
    if not 0<len(raw)<=MAX_MAIL: raise ValueError('Email must be at most 30 MB')
    msg=BytesParser(policy=policy.default).parsebytes(raw)
    frm=msg.get('From')
    if not frm or len(frm.addresses)!=1: raise ValueError('Email must have one sender')
    sender=address(frm.addresses[0].addr_spec)
    mid=str(msg.get('Message-ID') or ('sha256:'+hashlib.sha256(raw).hexdigest()))
    pdfs=[]
    for part in msg.iter_attachments():
        name=part.get_filename() or ''
        if part.get_content_type()=='application/pdf' or name.lower().endswith('.pdf'):
            pdfs.append(attachment(name,part.get_payload(decode=True) or b''))
    if not 1<=len(pdfs)<=2: raise ValueError('Email must contain one or two PDF attachments')
    return sender,mid,pdfs

def ingest(sender,mid,pdfs,channel):
    sender=address(sender);mid=str(mid).strip()
    if not 1<=len(mid)<=500 or any(ord(x)<32 for x in mid): raise ValueError('Invalid message identifier')
    out=[]
    with engine.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        for filename,data in pdfs:
            digest=hashlib.sha256(data).hexdigest()
            key=hashlib.sha256((sender+'\n'+mid+'\n'+digest).encode()).hexdigest()
            old=c.execute('SELECT run_id FROM email_intake WHERE source_key=?',(key,)).fetchone()
            if old:
                out.append({'id':old['run_id'],'new':False});continue
            rid=c.execute('INSERT INTO runs(filename,digest,source) VALUES(?,?,?)',(filename,digest,data)).lastrowid
            c.execute('INSERT INTO email_intake(run_id,source_key,sender,message_id,channel) VALUES(?,?,?,?,?)',(rid,key,sender,mid,channel))
            workflow.audit(c,rid,'analyst' if channel=='eml' else 'integration','Email intake','PDF attached to email; sender identity not independently verified')
            add_notice(c,rid,'Receipt','Vendor',sender,'Invoice received - reference #'+str(rid),'Your invoice PDF has been received for validation. This is not an approval or payment confirmation.')
            out.append({'id':rid,'new':True})
    return out

def add_notice(c,rid,kind,audience,recipient,subject,body):
    c.execute('INSERT OR IGNORE INTO communications(run_id,kind,audience,recipient,subject,body,status) VALUES(?,?,?,?,?,?,?)',
        (rid,kind,audience,recipient,subject,body,'Draft' if audience=='Vendor' else 'Open'))

def sync():
    """Idempotent internal alerts and vendor drafts, including later review transitions."""
    with engine.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        rows=c.execute("""SELECT r.id,r.status,r.payload,e.sender FROM runs r LEFT JOIN email_intake e ON e.run_id=r.id
         WHERE r.status IN ('Review','Approved','Rejected','Error') AND NOT EXISTS
         (SELECT 1 FROM communications n WHERE n.run_id=r.id AND n.kind='Decision: '||r.status)""").fetchall()
        for r in rows:
            rid=r['id'];status=r['status'];p=json.loads(r['payload']);reason=str(p.get('reason','No reason available'))[:500]
            add_notice(c,rid,'Decision: '+status,'Internal','Finance workspace','Invoice #'+str(rid)+' - '+status,reason+' Review the original evidence in InvoiceIQ. No payment has been initiated.')
            if r['sender'] and status=='Review' and not p.get('workflow',{}).get('required'):
                add_notice(c,rid,'Vendor follow-up','Vendor',r['sender'],'Invoice #'+str(rid)+' - clarification requested','We could not complete validation of your invoice. Please confirm the invoice number, date, purchase order and total against the original. Do not send bank details. A finance reviewer must verify this request before it is released.')
        for r in c.execute("SELECT r.id FROM runs r JOIN escalations e ON e.run_id=r.id WHERE r.status='Review'").fetchall():
            add_notice(c,r['id'],'SLA escalation','Internal','Finance manager','Invoice #'+str(r['id'])+' - overdue review','The 24-hour review SLA has been exceeded. Review ownership and evidence; no approval is bypassed.')

def worker():
    while True:
        try: sync()
        except Exception: pass
        time.sleep(10)

def snapshot():
    with engine.connect() as c:
        mail=[dict(r) for r in c.execute('SELECT e.run_id,e.sender,e.channel,e.created,r.filename,r.status FROM email_intake e JOIN runs r ON r.id=e.run_id ORDER BY e.run_id DESC LIMIT 100')]
        notices=[dict(r) for r in c.execute('SELECT * FROM communications ORDER BY id DESC LIMIT 200')]
    return {'mail':mail,'notices':notices,'webhook_enabled':len(os.getenv('INVOICEIQ_INGEST_TOKEN',''))>=32}

def approve_notice(role,obj):
    workflow.require(role,'manager_signoff');note=workflow.note_for(obj)
    with engine.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        r=c.execute('SELECT * FROM communications WHERE id=?',(int(obj['id']),)).fetchone()
        if not r or r['audience']!='Vendor' or r['status']!='Draft': raise ValueError('Only a pending vendor draft can be approved')
        if r['kind']=='Vendor follow-up' and c.execute('SELECT status FROM runs WHERE id=?',(r['run_id'],)).fetchone()[0]!='Review':
            raise ValueError('Invoice is no longer in review; do not release this draft')
        c.execute("UPDATE communications SET status='Approved for manual send' WHERE id=?",(r['id'],))
        workflow.audit(c,r['run_id'],role,'Communication approved',note,{'status':'Draft'},{'status':'Approved for manual send','notice_id':r['id']})
    return {'ok':True}

def export_notice(role,ident):
    workflow.require(role,'manager_signoff')
    with engine.connect() as c:
        r=c.execute('SELECT * FROM communications WHERE id=?',(ident,)).fetchone()
        if not r or r['status']!='Approved for manual send': raise ValueError('Manager approval required before export')
        if r['kind']=='Vendor follow-up' and c.execute('SELECT status FROM runs WHERE id=?',(r['run_id'],)).fetchone()[0]!='Review': raise ValueError('Invoice no longer in review')
    msg=EmailMessage();msg['To']=r['recipient'];msg['Subject']=r['subject'];msg.set_content(r['body'])
    return msg.as_bytes()

def read_sheet(raw,filename):
    if not 0<len(raw)<=MAX_SHEET: raise ValueError('Spreadsheet must be at most 2 MB')
    if filename.lower().endswith('.csv'):
        try: rows=list(csv.reader(io.StringIO(raw.decode('utf-8-sig'))))
        except (UnicodeError,csv.Error): raise ValueError('Use a UTF-8 CSV file')
    elif filename.lower().endswith('.xlsx'):
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                if sum(i.file_size for i in z.infolist())>20*1024*1024: raise ValueError('Expanded spreadsheet too large')
            import openpyxl
            book=openpyxl.load_workbook(io.BytesIO(raw),read_only=True,data_only=False,keep_links=False)
            try:
                sheet=book.active
                if sheet.max_row>501 or sheet.max_column>8: raise ValueError('Spreadsheet exceeds 500 rows or 8 columns')
                rows=[]
                for row in sheet.iter_rows():
                    if any(c.data_type=='f' for c in row): raise ValueError('Spreadsheet formulas are not accepted')
                    rows.append(['' if c.value is None else str(c.value) for c in row])
            finally: book.close()
        except ImportError: raise ValueError('Install openpyxl to import XLSX')
        except (zipfile.BadZipFile,KeyError,TypeError, OSError): raise ValueError('Invalid XLSX file')
    else: raise ValueError('Use CSV or XLSX')
    if not rows or tuple(x.strip().lower() for x in rows[0])!=HEADERS: raise ValueError('Use template headers: '+', '.join(HEADERS))
    data=[dict(zip(HEADERS,r)) for r in rows[1:] if any(r) and len(r)==8]
    if any(any(r) and len(r)!=8 for r in rows[1:]) or not 1<=len(data)<=500: raise ValueError('Use 1-500 complete rows')
    return data

def import_sheet(role,raw,filename,commit):
    workflow.require(role,'registry');rows=read_sheet(raw,filename);result=[]
    # Create-only, all-or-nothing, vendors first. Existing financial records are never overwritten.
    with engine.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        indexed=list(enumerate(rows,2))
        for ix,r in sorted(indexed,key=lambda x: x[1]['kind'].strip().lower()!='vendor'):
            try:
                kind=r['kind'].strip().lower();ident=r['id'].strip().upper()
                if not re.fullmatch(r'[A-Z0-9-]{3,30}',ident): raise ValueError('Invalid ID')
                if kind=='vendor':
                    name=r['name'].strip();status=r['status'].strip()
                    if not 2<=len(name)<=120 or status not in ('Approved','Blocked'): raise ValueError('Invalid vendor name or status')
                    if c.execute('SELECT 1 FROM vendors WHERE id=?',(ident,)).fetchone(): raise ValueError('Vendor ID already exists')
                    c.execute('INSERT INTO vendors VALUES(?,?,?)',(ident,name,status))
                    after={'id':ident,'name':name,'status':status}
                elif kind=='po':
                    vendor=r['vendor_id'].strip().upper();currency=r['currency'].strip().upper();desc=r['description'].strip();amount=engine.cents(r['amount'])
                    if currency!='INR' or amount<=0 or not 2<=len(desc)<=180: raise ValueError('Invalid amount, description or currency (INR only)')
                    if c.execute('SELECT 1 FROM pos WHERE id=?',(ident,)).fetchone(): raise ValueError('PO ID already exists')
                    if not c.execute("SELECT 1 FROM vendors WHERE id=? AND status='Approved'",(vendor,)).fetchone(): raise ValueError('PO requires an approved vendor')
                    c.execute('INSERT INTO pos VALUES(?,?,?,?,?)',(ident,vendor,currency,amount,desc))
                    after={'id':ident,'vendor_id':vendor,'currency':currency,'amount':amount,'description':desc}
                else: raise ValueError('Kind must be vendor or po')
                if commit: workflow.audit(c,None,role,'Spreadsheet import '+kind,'Create-only procurement import',None,after)
                result.append({'row':ix,'kind':kind,**after})
            except (ValueError,ArithmeticError) as e: raise ValueError('Row '+str(ix)+': '+str(e)) from e
        if not commit: c.rollback()
    return {'committed':commit,'count':len(result),'records':result}
