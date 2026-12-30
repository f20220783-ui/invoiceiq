"""Audited policy versions, conservative duplicate triage, source highlighting and retries."""
import json, re, difflib, time, urllib.error, socket, hashlib, csv, io, shutil, subprocess, tempfile, os
from pathlib import Path
from datetime import datetime
from decimal import InvalidOperation
import engine
DEFAULT={'version':1,'manager_paise':2500000,'dual_paise':5000000,'fuzzy_similarity':85,'fuzzy_amount_pct':2,'fuzzy_date_days':7,'require_itemization':False,'strict_po_reference':False}
def init(c):
    c.executescript("""CREATE TABLE IF NOT EXISTS ix_policy(version INTEGER PRIMARY KEY, config TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS ix_retries(old_id INTEGER PRIMARY KEY,new_id INTEGER UNIQUE NOT NULL,created TEXT DEFAULT CURRENT_TIMESTAMP);""")
    c.execute('INSERT OR IGNORE INTO ix_policy(version,config) VALUES(1,?)',(json.dumps(DEFAULT),))
def policy(c=None):
    if c is None:
        with engine.connect() as db: return policy(db)
    return json.loads(c.execute('SELECT config FROM ix_policy ORDER BY version DESC LIMIT 1').fetchone()[0])
def save_policy(role,obj):
    import workflow
    workflow.require(role,'policy'); note=workflow.note_for(obj)
    fields=('manager_paise','dual_paise','fuzzy_similarity','fuzzy_amount_pct','fuzzy_date_days')
    for k in fields:
        if type(obj.get(k)) is not int: raise ValueError('Enter whole numbers for all numeric settings')
    m,d,sim,pct,days=[obj[k] for k in fields]
    if not 0<=m<=d<=100000000000 or d<=0: raise ValueError('Approval thresholds must be ordered, nonnegative, and within INR 1 billion')
    if not 70<=sim<=100 or not 0<=pct<=10 or not 0<=days<=30: raise ValueError('Fuzzy limits: similarity 70-100%, amount 0-10%, date 0-30 days')
    for k in ('require_itemization','strict_po_reference'):
        if type(obj.get(k)) is not bool: raise ValueError('Invalid validation switch')
    with engine.connect() as c:
        c.execute('BEGIN IMMEDIATE'); old=policy(c)
        if obj.get('version')!=old['version']: raise ValueError('Policy changed; reload before saving')
        new={k:obj[k] for k in fields+('require_itemization','strict_po_reference')};new['version']=old['version']+1
        c.execute('INSERT INTO ix_policy(version,config) VALUES(?,?)',(new['version'],json.dumps(new)))
        workflow.audit(c,None,role,'Policy updated',note,old,new)
    return new
def norm(s): return re.sub(r'[^a-z0-9]','',str(s or '').casefold())
def date(s):
    try: return datetime.strptime(str(s),'%Y-%m-%d').date()
    except ValueError: return None
def fuzzy(c,rid,f,total,po,pol):
    if not f.get('vendor_id') or not f.get('invoice_number') or not f.get('currency') or not total or total<=0:return []
    number=norm(f['invoice_number']); now=date(f.get('invoice_date')); hits=[]
    if not number:return []
    for r in c.execute("SELECT id,invoice_number,total,po_number,payload FROM runs WHERE status='Approved' AND vendor_id=? AND id!=? ORDER BY id DESC LIMIT 500",(f['vendor_id'],rid)):
        p=json.loads(r['payload']); previous=p.get('fields',{});old=norm(r['invoice_number'])
        if not old or previous.get('currency')!=f['currency'] or not r['total'] or r['total']<=0:continue
        sim=round(difflib.SequenceMatcher(None,number,old,autojunk=False).ratio()*100,1)
        delta=round(abs(total-r['total'])/r['total']*100,2);then=date(previous.get('invoice_date'));gap=abs((now-then).days) if now and then else None
        same_po=bool(po and po==r['po_number'])
        exact=number==old
        # Normalized identical identifier or strong corroboration on identifier, PO, date and amount.
        if exact or (sim>=pol['fuzzy_similarity'] and same_po and gap is not None and gap<=pol['fuzzy_date_days'] and delta<=pol['fuzzy_amount_pct']):
            hits.append({'id':r['id'],'invoice_number':r['invoice_number'],'total':r['total'],'po_number':r['po_number'],'invoice_date':previous.get('invoice_date'),'similarity':sim,'amount_delta_pct':delta,'date_gap_days':gap,'same_po':same_po,'reason':'Normalized identifier matches' if exact else 'Similar identifier + same PO + close amount and date'})
    return sorted(hits,key=lambda x:(-x['similarity'],x['amount_delta_pct'],x['id']))[:20]
def transient(exc):
    if isinstance(exc,urllib.error.HTTPError): return exc.code in (408,429,500,502,503,504)
    return isinstance(exc,(urllib.error.URLError,TimeoutError,socket.timeout,ConnectionError))
def retry_ai(fn,record,sleep=time.sleep):
    for attempt in range(1,4):
        started=time.perf_counter()
        try:
            result=fn();record.append({'attempt':attempt,'outcome':'Success','elapsed_ms':round((time.perf_counter()-started)*1000,1)});return result
        except Exception as e:
            temporary=transient(e);code=e.code if isinstance(e,urllib.error.HTTPError) else type(e).__name__
            record.append({'attempt':attempt,'outcome':'Transient failure' if temporary else 'Non-retryable failure','code':code,'elapsed_ms':round((time.perf_counter()-started)*1000,1)})
            if not temporary or attempt==3: raise
            delay=.5*2**(attempt-1)
            if isinstance(e,urllib.error.HTTPError) and e.headers:
                try:
                    retry_after=float(e.headers.get('Retry-After','0'))
                    if retry_after>5:
                        record[-1]['retry_after_seconds']=retry_after
                        raise e
                    delay=max(delay,retry_after)
                except ValueError:pass
            sleep(delay)
def source_doc(rid):
    with engine.connect() as c:
        row=c.execute('SELECT source,payload FROM runs WHERE id=?',(rid,)).fetchone()
        if not row: raise ValueError('Run not found')
        return row['source'],json.loads(row['payload'])
def ocr_words(page):
    import fitz
    if not shutil.which('tesseract'):return []
    # Bound rendering and OCR work per page; source-text search remains authoritative.
    scale=min(200/72,2400/max(page.rect.width,page.rect.height));pix=page.get_pixmap(matrix=fitz.Matrix(scale,scale),alpha=False)
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/'page.png';pix.save(str(path))
        try:r=subprocess.run(['tesseract',str(path),'stdout','--psm','6','tsv'],capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=20,env={**os.environ,'OMP_THREAD_LIMIT':'1'})
        except (OSError,subprocess.TimeoutExpired):return []
    if r.returncode:return []
    words=[]
    for row in csv.DictReader(io.StringIO(r.stdout),delimiter='\t'):
        if row.get('level')!='5' or not row.get('text','').strip():continue
        try:
            x,y,w,h=(int(row[k]) for k in ('left','top','width','height'))
            rect=fitz.Rect(x/scale,y/scale,(x+w)/scale,(y+h)/scale)*page.derotation_matrix
            words.append((row['text'].strip(),rect))
        except (ValueError,KeyError):continue
    return words
def ocr_match(words,excerpt):
    target=excerpt.split()
    if not target:return []
    values=[w[0] for w in words];out=[]
    for i in range(max(0,len(values)-len(target)+1)):
        if values[i:i+len(target)]==target:out.extend(w[1] for w in words[i:i+len(target)])
    return out
def field_rects(doc,p,key,ocr_cache=None,only_page=None):
    excerpt=p.get('evidence',{}).get(key)
    if not isinstance(excerpt,str) or not excerpt.strip() or excerpt.startswith('Operator correction') or excerpt not in p.get('source_text',''): return []
    hits=[]
    for i,page in enumerate(doc):
        if only_page is not None and i!=only_page:continue
        rects=page.search_for(excerpt);method='PDF text layer'
        if not rects and p.get('method')=='Tesseract OCR' and i<3 and ocr_cache is not None:
            if i not in ocr_cache:ocr_cache[i]=ocr_words(page)
            rects=ocr_match(ocr_cache[i],excerpt);method='OCR token boxes'
        if rects: hits.append((i,rects,method))
    return hits
def evidence(rid):
    import fitz
    src,p=source_doc(rid)
    with fitz.open(stream=src,filetype='pdf') as doc:
        if doc.needs_pass or len(doc)>20:raise ValueError('Document cannot be previewed')
        fields={};ocr_cache={}
        for k in engine.FIELDS:
            hits=field_rects(doc,p,k,ocr_cache)
            fields[k]={'value':p.get('fields',{}).get(k),'excerpt':p.get('evidence',{}).get(k),'pages':[{'page':i+1,'rectangles':len(rects),'method':method} for i,rects,method in hits]}
        return {'fields':fields,'page_count':len(doc),'method':p.get('method'),'note':'Exact PDF text search; OCR token-box matching on the first three scanned pages when available. Corrected or unlocated fields have no verified coordinates.'}
def evidence_png(rid,key,page_num):
    import fitz
    if key not in engine.FIELDS: raise ValueError('Unknown field')
    src,p=source_doc(rid)
    with fitz.open(stream=src,filetype='pdf') as doc:
        if doc.needs_pass or len(doc)>20: raise ValueError('Document cannot be previewed')
        i=page_num-1;hits={j:rects for j,rects,_ in field_rects(doc,p,key,{},i)}
        if i not in hits: raise ValueError('No verified highlight on this page')
        page=doc[i]
        for rect in hits[i]:
            a=page.add_highlight_annot(rect);a.set_colors(stroke=(1,.76,.12));a.update(opacity=.55)
        scale=min(1.6,1600/max(page.rect.width,page.rect.height))
        return page.get_pixmap(matrix=fitz.Matrix(scale,scale),alpha=False).tobytes('png')
def recover_interrupted():
    with engine.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        for r in c.execute("SELECT id,payload FROM runs WHERE status='Processing'").fetchall():
            p=json.loads(r['payload']); p['reason']='Processing interrupted by service restart; retry from the original PDF.';p['recoverable']=True
            c.execute("UPDATE runs SET status='Error',stage='Processing interrupted',payload=? WHERE id=?",(json.dumps(p),r['id']))
            c.execute("INSERT INTO events(run_id,stage,status,detail) VALUES(?,?,?,?)",(r['id'],'Processing interrupted','Error',p['reason']))
def prepare_retry(role,obj):
    import workflow
    workflow.require(role,'intake');rid=int(obj['id']);note=workflow.note_for(obj)
    with engine.connect() as c:
        c.execute('BEGIN IMMEDIATE');r=c.execute('SELECT * FROM runs WHERE id=?',(rid,)).fetchone()
        if not r: raise ValueError('Run not found')
        p=json.loads(r['payload']);retryable=r['status']=='Error' or (r['status']=='Review' and p.get('ai_retryable') and not p.get('workflow',{}).get('required'))
        if not retryable: raise ValueError('Only failed or transient AI-fallback review runs can be retried')
        if c.execute('SELECT 1 FROM ix_retries WHERE old_id=?',(rid,)).fetchone():raise ValueError('This run already has a retry')
        parent=rid;count=0
        while True:
            prior=c.execute('SELECT old_id FROM ix_retries WHERE new_id=?',(parent,)).fetchone()
            if not prior:break
            count+=1;parent=prior[0]
        if count>=2: raise ValueError('Retry limit reached (two manual retries)')
        new=c.execute('INSERT INTO runs(filename,digest,source) VALUES(?,?,?)',(r['filename'],r['digest'],r['source'])).lastrowid
        c.execute('INSERT INTO ix_retries VALUES(?,?,CURRENT_TIMESTAMP)',(rid,new))
        p['retry_run']=new;p['reason']='Superseded by retry #'+str(new)+'; original evidence retained.'
        c.execute("UPDATE runs SET status='Superseded',stage='Retry',payload=? WHERE id=?",(json.dumps(p),rid))
        workflow.audit(c,rid,role,'Retry queued',note,{'status':r['status']},{'retry_run':new})
        c.execute('INSERT INTO events(run_id,stage,status,detail) VALUES(?,?,?,?)',(rid,'Retry','Superseded',p['reason']))
    return new

