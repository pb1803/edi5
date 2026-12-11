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


def test_ci_observation_cache_is_exact_head_bounded_and_expires(tmp_path,monkeypatch):
    import api.scan_jobs as module
    clock=[10000.0]
    monkeypatch.setattr(module.time,'time',lambda:clock[0])
    jobs=ScanJobs(tmp_path/'jobs.sqlite')
    try:
        outcome={'repository':'Owner/Repo','head_sha':'a'*40,'status':'failure','label':1,'source':'check-runs','checks':[{'id':1,'name':'test','conclusion':'failure'}],'scope':'Exact-head evidence'}
        fresh=jobs.record_ci_observation(outcome)
        assert fresh['observed_at']==clock[0] and fresh['cached'] is False
        cached=jobs.ci_observation('owner/repo','a'*40)
        assert cached['label']==1 and cached['cached'] is True
        assert jobs.ci_observation('owner/repo','b'*40) is None
        assert jobs.ci_observation('other/repo','a'*40) is None
        clock[0]+=module.CI_CACHE_SECONDS+1
        assert jobs.ci_observation('owner/repo','a'*40) is None
        jobs.record_ci_observation(outcome)
        jobs.record_ci_observation({**outcome,'status':'unknown','label':None,'checks':[]})
        assert jobs.ci_observation('owner/repo','a'*40) is None
        monkeypatch.setattr(module,'MAX_CI_RECORDS',2)
        for char in 'abc':
            clock[0]+=1
            jobs.record_ci_observation({**outcome,'head_sha':char*40})
        assert jobs.ci_observation('owner/repo','a'*40) is None
        assert jobs.ci_observation('owner/repo','c'*40)['label']==1
    finally:jobs.pool.shutdown(wait=True)
