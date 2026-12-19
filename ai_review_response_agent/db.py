"""Local record storage and audit logging for the Agent 4 review workflow.

SQLite keeps generated drafts, human decisions, and publishing outcomes
together so a later run can avoid reusing recent replies.
"""
import re
import sqlite3
from datetime import datetime, timezone
import os

DB_PATH = lambda: os.getenv('DB_PATH', 'agent4.sqlite3')
def connect():
    conn=sqlite3.connect(DB_PATH(), timeout=15)
    conn.row_factory=sqlite3.Row
    conn.execute('PRAGMA journal_mode=WAL')
    conn.execute("""CREATE TABLE IF NOT EXISTS records (
        row_id TEXT PRIMARY KEY, review_id TEXT, business_name TEXT, brand_name TEXT,
        review_text TEXT, sentiment TEXT, response TEXT, status TEXT,
        guardrail TEXT, guardrail_reason TEXT, uniqueness_score REAL,
        similarity_method TEXT, approval TEXT, approver TEXT, approved_at TEXT,
        publishing_status TEXT, error TEXT, updated_at TEXT,
        location_id TEXT DEFAULT '', language TEXT DEFAULT '', published_at TEXT DEFAULT '',
        reviewer_name TEXT DEFAULT '', review_date TEXT DEFAULT '')""")
    # Add optional fields when opening databases made by older app versions.
    # ALTER TABLE preserves the existing reviews and audit history during upgrades.
    existing={row['name'] for row in conn.execute('PRAGMA table_info(records)')}
    for column in ('location_id','language','published_at','reviewer_name','review_date'):
        if column not in existing:
            conn.execute(f"ALTER TABLE records ADD COLUMN {column} TEXT DEFAULT ''")
    conn.execute("""CREATE TABLE IF NOT EXISTS audit (
        id INTEGER PRIMARY KEY AUTOINCREMENT, row_id TEXT, action TEXT, actor TEXT,
        old_response TEXT, new_response TEXT, timestamp TEXT)""")
    return conn

def now(): return datetime.now(timezone.utc).isoformat(timespec='seconds')

def save(r):
    """Save one row without replacing a different processing run.

    The run-specific row ID lets duplicate review IDs and reruns keep their own
    approval and publishing history instead of overwriting an earlier record.
    """
    cols=['row_id','review_id','business_name','brand_name','review_text','sentiment','response','status',
          'guardrail','guardrail_reason','uniqueness_score','similarity_method','approval','approver',
          'approved_at','publishing_status','error','updated_at','location_id','language','published_at',
          'reviewer_name','review_date']
    data={c:r.get(c,'') for c in cols};data['updated_at']=now()
    with connect() as cn:
        cn.execute('INSERT INTO records ('+','.join(cols)+') VALUES ('+','.join(['?']*len(cols))+') '
                   +'ON CONFLICT(row_id) DO UPDATE SET '+','.join(f'{c}=excluded.{c}' for c in cols if c!='row_id'),
                   [data[c] for c in cols])

def all_records():
    with connect() as cn: return [dict(r) for r in cn.execute('SELECT * FROM records ORDER BY updated_at DESC, row_id')]

def previous_responses(brand, location_id=''):
    """Return a bounded sample of recent replies across the whole account.

    Comparing across stores and brands helps catch wording that is being reused
    elsewhere, while the limit keeps local similarity checks manageable.
    """
    with connect() as cn:
        # Compare across brands and stores, not only within the current brand.
        # Recent global history keeps the check bounded for a local SQLite DB.
        rows=cn.execute('SELECT response FROM records WHERE response != ? AND status=? '
                        'ORDER BY updated_at DESC LIMIT 200', ('','generated'))
        return [r[0] for r in rows]

def decision(row_id, actor, action, edited, override_flagged=False):
    """Record a human decision after repeating critical approval checks.

    These checks live in the database layer too, so an alternate UI or a future
    caller cannot bypass the public-reply safeguards by skipping the app form.
    """
    if action not in ('approve','reject'): raise ValueError('Unsupported action')
    if not actor.strip(): raise ValueError('Approver name required')
    with connect() as cn:
        row=cn.execute('SELECT * FROM records WHERE row_id=?',(row_id,)).fetchone()
        if not row: raise ValueError('Unknown row')
        if row['status']!='generated': raise ValueError('This record has no generated reply')
        new=edited.strip()
        if action=='approve' and not new: raise ValueError('Empty reply cannot be approved')
        if action=='approve' and re.search(
                r'\b(we have (?:already )?(?:investigated|resolved|fixed|refunded)|we (?:guarantee|promise)|'
                r'we are taking immediate action|our team has been disciplined|you will receive a refund)\b',
                new, re.I):
            raise ValueError('Unsupported operational claims or promises cannot be approved')
        if action=='approve' and (re.search(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}',new) or
                                  re.search(r'(?<!\d)(?:\+?\d[\d ()-]{8,}\d)(?!\d)',new)):
            raise ValueError('Customer contact details cannot be published in a reply')
        if action=='approve' and row['guardrail']=='flagged' and not override_flagged:
            raise ValueError('This flagged reply requires an explicit human review override.')
        cn.execute('UPDATE records SET response=?, approval=?, approver=?, approved_at=?, updated_at=? WHERE row_id=?',
                   (new, 'approved' if action=='approve' else 'rejected', actor, now(),now(),row_id))
        cn.execute('INSERT INTO audit(row_id,action,actor,old_response,new_response,timestamp) VALUES (?,?,?,?,?,?)',
                   (row_id,'approve_with_human_review' if action=='approve' and override_flagged else action,
                    actor,row['response'],new,now()))

def audit_history():
    with connect() as cn: return [dict(r) for r in cn.execute('SELECT * FROM audit ORDER BY id DESC')]

def save_publish_status(row_id, actor, status, published_at='', error=''):
    """Persist an explicit GBP publish attempt for an already-approved reply.

    Pending moderation and failed attempts are kept as statuses, with an audit
    entry, rather than being mistaken for a successfully published response.
    """
    if status not in ('published','pending','failed'):
        raise ValueError('Invalid publishing status')
    if not actor.strip(): raise ValueError('Publisher name required')
    with connect() as cn:
        row=cn.execute('SELECT * FROM records WHERE row_id=?',(row_id,)).fetchone()
        if not row: raise ValueError('Unknown row')
        if row['approval']!='approved': raise ValueError('Only approved replies may be published')
        if row['status']!='generated': raise ValueError('This record has no generated reply')
        if row['publishing_status']=='published': raise ValueError('This reply is already marked published')
        cn.execute('UPDATE records SET publishing_status=?, published_at=?, error=?, updated_at=? WHERE row_id=?',
                   (status,published_at,error[:750],now(),row_id))
        cn.execute('INSERT INTO audit(row_id,action,actor,old_response,new_response,timestamp) VALUES (?,?,?,?,?,?)',
                   (row_id,'gbp_publish_'+status,actor,row['response'],row['response'],now()))
