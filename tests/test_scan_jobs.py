import time
from api.scan_jobs import ScanJobs

def test_job_lifecycle_and_cache(tmp_path):
    jobs=ScanJobs(tmp_path/'jobs.sqlite')
    try:
        def run(progress):
            progress('Downloading snapshots')
            return {'head_sha':'a'*40,'analyzed':1,'requested':1,'current_complete':True}
        job=jobs.submit('owner/repo',run,'immutable-release-key')
        for _ in range(100):
            r=jobs.get(job)
            if r['status']=='completed':break
            time.sleep(.02)
        assert r['status']=='completed' and r['result']['analyzed']==1
        assert jobs.submit('owner/repo',lambda _: (_ for _ in ()).throw(AssertionError()),'immutable-release-key')==job
        assert jobs.get('invalid') is None
        jobs.pool.shutdown(wait=True)
        other=ScanJobs(tmp_path/'jobs.sqlite')
        try:assert other.get(job)['result']['head_sha']=='a'*40
        finally:other.pool.shutdown(wait=True)
    finally:jobs.pool.shutdown(wait=True)

def test_failed_job_is_explicit(tmp_path):
    jobs=ScanJobs(tmp_path/'jobs.sqlite')
    try:
        def fail(progress):raise RuntimeError('private source must not enter error response')
        job=jobs.submit('owner/repo',fail)
        for _ in range(100):
            r=jobs.get(job)
            if r['status']=='failed':break
            time.sleep(.02)
        assert r['status']=='failed' and 'private source' not in r['error']
        assert 'result' not in r
    finally:jobs.pool.shutdown(wait=True)
