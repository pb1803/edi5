"""Fetch bounded public GitHub snapshots at immutable commit SHAs; no arbitrary hosts."""
import re
import time
import requests
from .repository import from_zip,MAX_ARCHIVE_BYTES

REPO=re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$')
SHA=re.compile(r'^[0-9a-fA-F]{40}$')
REF=re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.\-/]{0,99}$')


def validate_repo(value):
    value=value.removeprefix('https://github.com/').removesuffix('/').removesuffix('.git')
    if not REPO.fullmatch(value) or any(p in ('.','..') for p in value.split('/')):raise ValueError('use a public GitHub owner/repository')
    return value


def request(session,url,limit,deadline):
    if time.monotonic()>=deadline:raise TimeoutError('repository scan timed out')
    with session.get(url,stream=True,timeout=(4,7),allow_redirects=False) as r:
        if r.status_code in (403,429):raise ValueError('GitHub rate limit or repository access denied')
        if r.status_code==404:raise ValueError('repository or commit not found')
        r.raise_for_status()
        if r.status_code!=200:raise ValueError('unexpected GitHub response')
        data=bytearray()
        for chunk in r.iter_content(65536):
            data.extend(chunk)
            if len(data)>limit:raise ValueError('GitHub response exceeds scan limit')
            if time.monotonic()>deadline:raise TimeoutError('repository scan timed out')
        return bytes(data)


def fetch_pair(repo,head='HEAD',base=None, *, exact_verified=False):
    import json
    from urllib.parse import quote
    repo=validate_repo(repo)
    if not REF.fullmatch(head) or '..' in head or (base and (not REF.fullmatch(base) or '..' in base)):raise ValueError('invalid commit/branch ref')
    if exact_verified and (not SHA.fullmatch(head) or not base or not SHA.fullmatch(base)):
        raise ValueError('verified snapshot mode requires exact base and head SHAs')
    deadline=time.monotonic()+35
    with requests.Session() as session:
        session.trust_env=False;session.headers.update({'Accept':'application/vnd.github+json','User-Agent':'Preflight-academic-repository-scan'})
        def commit(ref):
            d=json.loads(request(session,f'https://api.github.com/repos/{repo}/commits/{quote(ref,safe="")}',2_000_000,deadline))
            if not SHA.fullmatch(d.get('sha','')):raise ValueError('invalid commit response')
            return d
        # Batch mining already verifies the exact head and merge-base via GitHub compare.
        # Avoid two redundant unauthenticated API requests per sample. Archive URLs
        # remain fixed to public codeload, no credentials or redirects.
        # A pair of full immutable hashes needs no branch/parent resolution.
        # Public codeload itself validates archive availability for this repository.
        # Never attach credentials or accept arbitrary hosts.
        pinned=bool(base and SHA.fullmatch(head) and SHA.fullmatch(base))
        h={'sha':head.lower()} if pinned else commit(head)
        b={'sha':base.lower()} if pinned else (commit(base) if base else (h.get('parents') or [{}])[0])
        if not SHA.fullmatch(b.get('sha','')):raise ValueError('head has no parent; specify a base commit')
        def archive(sha):return from_zip(request(session,f'https://codeload.github.com/{repo}/zip/{sha}',MAX_ARCHIVE_BYTES,deadline))
        return repo,b['sha'],h['sha'],archive(b['sha']),archive(h['sha'])
