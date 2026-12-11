"""Bounded single-process public repository job queue; no raw source persistence."""
import json,os,re,sqlite3,time,uuid,zlib
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from functools import lru_cache
from pathlib import Path
from threading import BoundedSemaphore,Lock

TTL=86400
MAX_RECORDS=24
MAX_RESULT=2_000_000
CI_CACHE_SECONDS=120
MAX_CI_RECORDS=100
ACTIVE=('queued','running')

class Busy(Exception):pass

class ScanJobs:
    def __init__(self,path):
        self.path=str(path);Path(self.path).parent.mkdir(parents=True,exist_ok=True)
        self.lock=Lock();self.capacity=BoundedSemaphore(3)
        self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='preflight-public')
        # This service runs one worker process. Interrupted jobs cannot be silently marked successful.
        with closing(self.connect()) as c,c:
            c.execute("""CREATE TABLE IF NOT EXISTS scans(
                id TEXT PRIMARY KEY, repository TEXT NOT NULL, cache_key TEXT,
                status TEXT NOT NULL, phase TEXT NOT NULL, updated REAL NOT NULL,
                result BLOB, error TEXT)""")
            c.execute("""CREATE TABLE IF NOT EXISTS ci_observations(
                repository TEXT NOT NULL, sha TEXT NOT NULL, observed REAL NOT NULL,
                result TEXT NOT NULL, PRIMARY KEY(repository,sha))""")
            c.execute("UPDATE scans SET status='failed',phase='Interrupted',error='Service restarted; submit a new scan.' WHERE status IN ('queued','running')")
    def connect(self):
        c=sqlite3.connect(self.path,timeout=5);c.row_factory=sqlite3.Row;return c
    def prune(self,c):
        c.execute("DELETE FROM scans WHERE status NOT IN ('queued','running') AND updated<?",(time.time()-TTL,))
        c.execute("DELETE FROM scans WHERE id IN (SELECT id FROM scans WHERE status NOT IN ('queued','running') ORDER BY updated DESC LIMIT -1 OFFSET ?)",(MAX_RECORDS,))
    def prune_ci(self,c):
        c.execute('DELETE FROM ci_observations WHERE observed<?',(time.time()-TTL,))
        c.execute('DELETE FROM ci_observations WHERE rowid IN (SELECT rowid FROM ci_observations ORDER BY observed DESC LIMIT -1 OFFSET ?)',(MAX_CI_RECORDS,))
    def ci_observation(self,repository,sha):
        with closing(self.connect()) as c,c:
            self.prune_ci(c)
            row=c.execute('SELECT observed,result FROM ci_observations WHERE repository=? AND sha=?',(repository.lower(),sha.lower())).fetchone()
            if not row or time.time()-row['observed']>CI_CACHE_SECONDS:return None
            return {**json.loads(row['result']),'observed_at':row['observed'],'cached':True}
    def record_ci_observation(self,result):
        # Only retain evidence for a known exact-head outcome. Pending or ambiguous
        # checks must not inherit an earlier pass/fail after a fresh observation.
        repository=result['repository'].lower();sha=result['head_sha'].lower();now=time.time()
        if not re.fullmatch(r'[a-f0-9]{40}',sha):raise ValueError('Invalid observation SHA')
        record={k:result[k] for k in ('repository','head_sha','status','label','source','checks','scope')}
        with closing(self.connect()) as c,c:
            self.prune_ci(c)
            if (record['status'],record['label']) in (('success',0),('failure',1)):
                encoded=json.dumps(record,ensure_ascii=False,allow_nan=False)
                if len(encoded.encode())<=100_000:
                    c.execute('INSERT OR REPLACE INTO ci_observations VALUES(?,?,?,?)',(repository,sha,now,encoded))
                    self.prune_ci(c)
                else:c.execute('DELETE FROM ci_observations WHERE repository=? AND sha=?',(repository,sha))
            else:c.execute('DELETE FROM ci_observations WHERE repository=? AND sha=?',(repository,sha))
        return {**record,'observed_at':now,'cached':False}
    def get(self,job):
        if not re.fullmatch(r'[a-f0-9]{32}',job):return None
        with closing(self.connect()) as c,c:
            self.prune(c);row=c.execute('SELECT * FROM scans WHERE id=?',(job,)).fetchone()
            if not row:return None
            r={'id':row['id'],'repository':row['repository'],'status':row['status'],'phase':row['phase'],'updated_at':row['updated'],'error':row['error']}
            if row['result'] is not None:r['result']=json.loads(zlib.decompress(row['result']))
            return r
    def submit(self,repository,run,cache_key=None):
        with self.lock:
            with closing(self.connect()) as c,c:
                self.prune(c)
                if cache_key:
                    row=c.execute("SELECT id FROM scans WHERE cache_key=? AND status IN ('completed','queued','running') ORDER BY updated DESC LIMIT 1",(cache_key,)).fetchone()
                    if row:return row['id']
                if not self.capacity.acquire(blocking=False):raise Busy('Public scan queue is full; retry later.')
                job=uuid.uuid4().hex
                try:c.execute("INSERT INTO scans VALUES(?,?,?,?,?,?,NULL,NULL)",(job,repository,cache_key,'queued','Queued',time.time()))
                except Exception:self.capacity.release();raise
            try:self.pool.submit(self.work,job,run)
            except Exception:
                self.capacity.release()
                self.update(job,'failed','Failed',error='Unable to start scan worker.')
                raise
            return job
    def update(self,job,status,phase,result=None,error=None,cacheable=True):
        with closing(self.connect()) as c,c:
            c.execute('UPDATE scans SET status=?,phase=?,updated=?,result=?,error=?,cache_key=CASE WHEN ? THEN cache_key ELSE NULL END WHERE id=?',(status,phase,time.time(),result,error,cacheable,job))
    def work(self,job,run):
        def progress(phase):self.update(job,'running',phase[:180])
        try:
            progress('Starting scan')
            result=run(progress)
            blob=zlib.compress(json.dumps(result,ensure_ascii=False,allow_nan=False).encode())
            if len(blob)>MAX_RESULT:raise ValueError('Analysis report exceeds storage limit; reduce commit count.')
            self.update(job,'completed','Completed',blob,cacheable=bool(result.get('current_complete') and not result.get('history_fetch_error') and result.get('requested')==result.get('analyzed')))
        except Exception as exc:
            detail=getattr(exc,'detail',None)
            # Only controlled API messages and bounded known errors; no traceback or source.
            error=detail if isinstance(detail,str) else 'Scan failed ('+type(exc).__name__+').'
            self.update(job,'failed','Failed',error=error[:240])
        finally:self.capacity.release()

@lru_cache(maxsize=1)
def scan_jobs():
    # On free Render the filesystem is ephemeral. Local operators can set a durable path.
    default=Path.home()/'.cache/preflight/public-scans.sqlite3'
    return ScanJobs(os.getenv('PREFLIGHT_SCAN_DB',str(default)))
