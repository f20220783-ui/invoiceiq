"""Verify a trusted portable backup and restore to a NEW file only; run offline."""
import argparse, sqlite3
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('source');p.add_argument('destination');a=p.parse_args()
src=Path(a.source).resolve();dest=Path(a.destination).resolve()
if not src.is_file() or dest.exists():raise SystemExit('Choose an existing backup and a new destination path')
with sqlite3.connect(src.as_uri()+'?mode=ro',uri=True) as db:
    if db.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise SystemExit('Integrity check failed')
    tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not {'runs','vendors','pos','events','workflow_audit','ix_policy'}.issubset(tables):raise SystemExit('Not an InvoiceIQ snapshot')
    with dest.open('xb') as f:pass
    with sqlite3.connect(dest) as copy:db.backup(copy)
print('Verified restore created:',dest)
