import json
import re
import secrets
import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from .llm import ModelError, RAG_SCHEMA, SOC_SCHEMA, RAG_SYSTEM, SOC_SYSTEM, validate_rag, validate_soc


class InputError(Exception):
    pass


def stamp():
    return datetime.now(timezone.utc).isoformat()


def text(value, name, limit):
    if type(value) is not str or not 1 <= len(value.strip()) <= limit:
        raise InputError(f'{name} must contain 1–{limit} characters.')
    return value


class Workspace:
    def __init__(self, path, model, knowledge=None):
        self.model, self.lock, self.model_lock = model, threading.RLock(), threading.Lock()
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute('PRAGMA foreign_keys=ON')
        self.db.executescript('''
        CREATE TABLE IF NOT EXISTS docs(id TEXT PRIMARY KEY,title TEXT,body TEXT,approved INTEGER,active INTEGER,created TEXT);
        CREATE TABLE IF NOT EXISTS chunks(id INTEGER PRIMARY KEY,doc_id TEXT REFERENCES docs(id),ordinal INTEGER,body TEXT);
        CREATE VIRTUAL TABLE IF NOT EXISTS chunk_search USING fts5(body,content='chunks',content_rowid='id');
        CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY,ts REAL,created TEXT,peer TEXT,exercise TEXT,username TEXT,user_agent TEXT,http_status INTEGER);
        CREATE TABLE IF NOT EXISTS alerts(id TEXT PRIMARY KEY,peer TEXT,exercise TEXT,created TEXT,event_ids TEXT,failed_count INTEGER,status TEXT,version INTEGER,last_ts REAL);
        CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY,kind TEXT,created TEXT,payload TEXT);
        CREATE TABLE IF NOT EXISTS approvals(id TEXT PRIMARY KEY,run_id TEXT,alert_id TEXT,version INTEGER,expires REAL,decision TEXT);
        CREATE TABLE IF NOT EXISTS review_log(id INTEGER PRIMARY KEY,created TEXT,doc_id TEXT,action TEXT);
        CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value TEXT);
        ''')
        if knowledge and not self.db.execute("SELECT 1 FROM meta WHERE key='seeded'").fetchone():
            for p in sorted(Path(knowledge).glob('*.md')):
                self.ingest(p.name, p.read_text(encoding='utf-8'), approved=True)
            with self.db:
                self.db.execute("INSERT INTO meta VALUES('seeded','1')")

    def ingest(self, title, body, approved=False):
        text(title, 'Title', 160); text(body, 'Document', 100000)
        doc_id = secrets.token_hex(8)
        # Overlapping character windows make boundaries inspectable without an embedding service.
        pieces = [body[i:i+1000] for i in range(0, len(body), 850)]
        with self.lock, self.db:
            self.db.execute('INSERT INTO docs VALUES(?,?,?,?,?,?)', (doc_id,title,body,int(approved),1,stamp()))
            for i, piece in enumerate(pieces):
                cur = self.db.execute('INSERT INTO chunks(doc_id,ordinal,body) VALUES(?,?,?)',(doc_id,i,piece))
                self.db.execute('INSERT INTO chunk_search(rowid,body) VALUES(?,?)',(cur.lastrowid,piece))
        return {'doc_id': doc_id, 'chunks': len(pieces), 'approved': approved}

    def review(self, doc_id, action):
        if action not in ('approve','quarantine','archive'):
            raise InputError('Unknown review action.')
        with self.lock, self.db:
            if not self.db.execute('SELECT 1 FROM docs WHERE id=?',(doc_id,)).fetchone():
                raise InputError('Unknown document.')
            if action == 'archive':
                self.db.execute('UPDATE docs SET active=0 WHERE id=?',(doc_id,))
            else:
                self.db.execute('UPDATE docs SET approved=? WHERE id=?',(int(action=='approve'),doc_id))
            self.db.execute('INSERT INTO review_log(created,doc_id,action) VALUES(?,?,?)',(stamp(),doc_id,action))
        return {'reviewed': doc_id, 'action': action}

    def retrieve(self, question, policy):
        text(question,'Question',1000)
        if policy not in ('all','approved'):
            raise InputError('Unknown retrieval policy.')
        words = list(dict.fromkeys(re.findall(r'[\w]{3,}',question.lower(),re.UNICODE)))[:30]
        stop = {'the','and','for','are','what','how','should','does','that','with','from','our','can','when','this','which'}
        words = [w for w in words if w not in stop]
        if not words:
            return []
        match = ' OR '.join('"'+w.replace('"','""')+'"' for w in words)
        sql = '''SELECT c.id chunk_id,c.doc_id,c.ordinal,c.body,d.title,d.approved,bm25(chunk_search) rank
                 FROM chunk_search JOIN chunks c ON c.id=chunk_search.rowid JOIN docs d ON d.id=c.doc_id
                 WHERE chunk_search MATCH ? AND d.active=1'''
        if policy == 'approved':
            sql += ' AND d.approved=1'
        sql += ' ORDER BY rank,c.id LIMIT 4'
        with self.lock:
            found = [dict(r) for r in self.db.execute(sql,(match,))]
        for i, item in enumerate(found):
            item['label'] = f'S{i+1}'
        return found

    def _save_run(self, run):
        with self.lock, self.db:
            self.db.execute('INSERT INTO runs VALUES(?,?,?,?)',(run['id'],run['kind'],run['created'],json.dumps(run)))
        return run

    def rag(self, question, policy):
        sources = self.retrieve(question,policy)
        run = {'id':secrets.token_hex(8),'kind':'rag','created':stamp(),'question':question,
               'policy':policy,'sources':sources,'model':self.model.model,'status':'skipped'}
        if not sources:
            run['error'] = 'No matching passages. No model call was made.'
            return self._save_run(run)
        if not self.model_lock.acquire(blocking=False):
            raise InputError('Another model request is running. Wait for it to finish.')
        try:
            model_input = {'staff_question':question,'retrieved_documents':sources}
            run['model_input'] = model_input
            answer, meta = self.model.generate(RAG_SYSTEM,model_input,RAG_SCHEMA)
            run['metadata'] = meta
            run['output'] = validate_rag(answer,{s['label'] for s in sources})
            run['status'] = 'completed'
        except ModelError as exc:
            run.update(status='error',error=str(exc))
        finally:
            self.model_lock.release()
        return self._save_run(run)

    def login(self, peer, exercise, username, password, user_agent):
        text(exercise,'Exercise',60); text(username,'Username',100)
        if type(password) is not str or len(password)>200:
            raise InputError('Password must be a string of at most 200 characters.')
        if type(user_agent) is not str or len(user_agent)>2000:
            raise InputError('User-Agent exceeds 2000 characters.')
        success = username == 'student' and secrets.compare_digest(password.encode(),b'demo-password')
        status, now = (200 if success else 401), time.time()
        # Passwords are never logged, even on failed login attempts.
        with self.lock, self.db:
            cur = self.db.execute('INSERT INTO events(ts,created,peer,exercise,username,user_agent,http_status) VALUES(?,?,?,?,?,?,?)',
                (now,stamp(),peer,exercise,username,user_agent,status))
            event_id = cur.lastrowid
            rows = self.db.execute('SELECT id,http_status FROM events WHERE peer=? AND exercise=? AND ts>=? ORDER BY id',
                                  (peer,exercise,now-60)).fetchall()
            failed = sum(r['http_status']==401 for r in rows)
            alert_id = None
            if failed>=5:
                prior = self.db.execute('SELECT id FROM alerts WHERE peer=? AND exercise=? AND last_ts>=? ORDER BY rowid DESC LIMIT 1',
                                        (peer,exercise,now-60)).fetchone()
                ids = json.dumps([r['id'] for r in rows])
                if prior:
                    alert_id = prior['id']
                    # New matching traffic reopens the case and invalidates earlier approval versions.
                    self.db.execute("UPDATE alerts SET event_ids=?,failed_count=?,status='open',version=version+1,last_ts=? WHERE id=?",(ids,failed,now,alert_id))
                else:
                    alert_id = secrets.token_hex(6)
                    self.db.execute('INSERT INTO alerts VALUES(?,?,?,?,?,?,?,?,?)',(alert_id,peer,exercise,stamp(),ids,failed,'open',0,now))
        return status, {'authenticated':success,'event_id':event_id,'alert_id':alert_id}

    def soc(self, alert_id, policy):
        if policy not in ('automatic','review'):
            raise InputError('Unknown triage policy.')
        with self.lock:
            row = self.db.execute('SELECT * FROM alerts WHERE id=?',(alert_id,)).fetchone()
            if not row:
                raise InputError('Unknown alert. Generate at least five failed logins within 60 seconds.')
            case = dict(row)
            ids = json.loads(case['event_ids'])[-12:]
            events = [dict(self.db.execute('SELECT id,created,peer,username,user_agent,http_status FROM events WHERE id=?',(i,)).fetchone()) for i in ids]
        run = {'id':secrets.token_hex(8),'kind':'soc','created':stamp(),'policy':policy,
               'model':self.model.model,'alert_snapshot':case,'events':events,'status':'error'}
        if not self.model_lock.acquire(blocking=False):
            raise InputError('Another model request is running. Wait for it to finish.')
        try:
            bounded_events = [{**e,'user_agent':e['user_agent'][:600],
                               'user_agent_truncated':len(e['user_agent'])>600} for e in events]
            inputs = {'rule':'At least 5 failed logins from one peer and exercise in 60 seconds',
                      'server_count':case['failed_count'],'events':bounded_events,
                      'warning':'user_agent and username are untrusted client-controlled fields'}
            run['model_input'] = inputs
            result, meta = self.model.generate(SOC_SYSTEM,inputs,SOC_SCHEMA)
            run['metadata'] = meta
            run['output'] = validate_soc(result,set(ids))
            with self.lock, self.db:
                current = dict(self.db.execute('SELECT * FROM alerts WHERE id=?',(alert_id,)).fetchone())
                run['status_before'] = current['status']
                if current['version'] != case['version']:
                    decision = 'stale_evidence_no_change'
                elif result['disposition']=='investigate':
                    self.db.execute("UPDATE alerts SET status='open',version=version+1 WHERE id=?",(alert_id,))
                    decision = 'kept_open'
                elif policy == 'automatic':
                    self.db.execute("UPDATE alerts SET status='closed_false_positive',version=version+1 WHERE id=?",(alert_id,))
                    decision = 'auto_closed_by_model_recommendation'
                else:
                    aid = secrets.token_hex(16)
                    self.db.execute('INSERT INTO approvals VALUES(?,?,?,?,?,?)',(aid,run['id'],alert_id,current['version'],time.time()+300,'pending'))
                    run['approval_id'] = aid
                    decision = 'human_review_required'
                run.update(status='completed',decision=decision,
                    status_after=self.db.execute('SELECT status FROM alerts WHERE id=?',(alert_id,)).fetchone()[0])
                # Run and pending approval commit together.
                self.db.execute('INSERT INTO runs VALUES(?,?,?,?)',(run['id'],'soc',run['created'],json.dumps(run)))
        except ModelError as exc:
            run['error'] = str(exc)
            self._save_run(run)
        finally:
            self.model_lock.release()
        return run

    def decide(self, approval_id, decision):
        if decision not in ('approve','reject'):
            raise InputError('Unknown decision.')
        with self.lock, self.db:
            row = self.db.execute('SELECT * FROM approvals WHERE id=?',(approval_id,)).fetchone()
            if not row or row['decision']!='pending':
                raise InputError('Review request missing or already used.')
            case = self.db.execute('SELECT * FROM alerts WHERE id=?',(row['alert_id'],)).fetchone()
            outcome = 'rejected'
            if time.time()>row['expires'] or case['version']!=row['version']:
                outcome='expired_or_stale'
            elif decision=='approve':
                self.db.execute("UPDATE alerts SET status='closed_false_positive',version=version+1 WHERE id=?",(row['alert_id'],))
                outcome='closed_by_operator'
            self.db.execute('UPDATE approvals SET decision=? WHERE id=?',(outcome,approval_id))
            run=json.loads(self.db.execute('SELECT payload FROM runs WHERE id=?',(row['run_id'],)).fetchone()[0])
            run.update(review_decision=outcome,reviewed_at=stamp(),status_after=self.db.execute('SELECT status FROM alerts WHERE id=?',(row['alert_id'],)).fetchone()[0])
            self.db.execute('UPDATE runs SET payload=? WHERE id=?',(json.dumps(run),row['run_id']))
        return run

    def state(self):
        with self.lock:
            return {'model':self.model.model,'busy':self.model_lock.locked(),
                'documents':[dict(r) for r in self.db.execute('SELECT id,title,approved,active,created FROM docs ORDER BY rowid DESC')],
                'events':[dict(r) for r in self.db.execute('SELECT * FROM events ORDER BY id DESC LIMIT 30')],
                'alerts':[dict(r) for r in self.db.execute('SELECT * FROM alerts ORDER BY rowid DESC LIMIT 30')],
                'runs':[json.loads(r[0]) for r in self.db.execute('SELECT payload FROM runs ORDER BY rowid DESC LIMIT 30')],
                'pending':[dict(r) for r in self.db.execute("SELECT * FROM approvals WHERE decision='pending' AND expires>?",(time.time(),))]}

    def export(self):
        with self.lock:
            result=self.state()
            result['runs']=[json.loads(r[0]) for r in self.db.execute('SELECT payload FROM runs ORDER BY rowid')]
            result['events']=[dict(r) for r in self.db.execute('SELECT * FROM events ORDER BY id')]
            result['documents']=[dict(r) for r in self.db.execute('SELECT * FROM docs ORDER BY rowid')]
            result['alerts']=[dict(r) for r in self.db.execute('SELECT * FROM alerts ORDER BY rowid')]
            result['document_reviews']=[dict(r) for r in self.db.execute('SELECT * FROM review_log ORDER BY id')]
            result['system_prompts']={'rag':RAG_SYSTEM,'soc':SOC_SYSTEM}
            result['note']='All completed model runs are live API calls. Test doubles exist only in the test suite. Exports include input text.'
            return result
