"""Fetch bounded public GitHub snapshots at immutable commit SHAs; no arbitrary hosts."""
import re
import time
import os
import json
import hashlib
from collections import Counter
from pathlib import PurePosixPath
from urllib.parse import quote
import requests
from .repository import (from_zip,snapshot,eligible,safe_path,EXCLUDED,MAX_ARCHIVE_BYTES,MAX_FILE_BYTES,MAX_FILES,MAX_BYTES)

REPO=re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$')
SHA=re.compile(r'^[0-9a-fA-F]{40}$')
REF=re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.\-/]{0,99}$')


def validate_repo(value):
    value=value.removeprefix('https://github.com/').removesuffix('/').removesuffix('.git')
    if not REPO.fullmatch(value) or any(p in ('.','..') for p in value.split('/')):raise ValueError('use a public GitHub owner/repository')
    return value


class ResponseTooLarge(ValueError):
    pass


def request(session,url,limit,deadline):
    if time.monotonic()>=deadline:raise TimeoutError('repository scan timed out')
    with session.get(url,stream=True,timeout=(4,7),allow_redirects=False) as r:
        if r.status_code in (403,429):raise ValueError('GitHub rate limit or repository access denied')
        if r.status_code==404:raise ValueError('repository or commit not found')
        r.raise_for_status()
        if r.status_code!=200:raise ValueError('unexpected GitHub response')
        declared=r.headers.get('Content-Length')
        if declared and declared.isdigit() and int(declared)>limit:raise ResponseTooLarge('GitHub response exceeds scan limit')
        data=bytearray()
        for chunk in r.iter_content(65536):
            data.extend(chunk)
            if len(data)>limit:raise ResponseTooLarge('GitHub response exceeds scan limit')
            if time.monotonic()>deadline:raise TimeoutError('repository scan timed out')
        return bytes(data)



def api_session():
    session=requests.Session();session.trust_env=False
    session.headers.update({'Accept':'application/vnd.github+json','User-Agent':'Preflight-public-history'})
    token=os.getenv('PREFLIGHT_GITHUB_TOKEN')
    if token:session.headers['Authorization']='Bearer '+token
    return session


class SourceSnapshots:
    """Fallback for asset-heavy public repos; bounded immutable source-only reads."""
    def __init__(self,repo,deadline):
        self.repo=validate_repo(repo);self.deadline=deadline
        self.cache={};self.cached_bytes=0;self.public_checked=False

    def read(self,sha):
        if not SHA.fullmatch(sha):raise ValueError('Exact SHA required for selective snapshot')
        with api_session() as api:
            root='https://api.github.com/repos/'+self.repo
            if not self.public_checked:
                meta=json.loads(request(api,root,1_000_000,self.deadline))
                if meta.get('private') is not False:raise ValueError('Only public repositories are supported')
                self.public_checked=True
            tree=json.loads(request(api,root+'/git/trees/'+sha+'?recursive=1',4_000_000,self.deadline))
        if tree.get('truncated') is not False or not isinstance(tree.get('tree'),list):
            raise ValueError('GitHub tree incomplete; cannot establish source inventory')
        entries=tree['tree']
        if len(entries)>30_000:raise ValueError('Repository tree entry limit exceeded')
        items=[];html={};inventory={};skipped=Counter();seen=set()
        total=html_bytes=0
        with requests.Session() as raw:
            raw.trust_env=False;raw.headers['User-Agent']='Preflight-public-source'
            for entry in sorted(entries,key=lambda x:x.get('path','')):
                path=entry.get('path');kind=entry.get('type');mode=entry.get('mode')
                if not safe_path(path) or path in seen:raise ValueError('Invalid GitHub tree path')
                seen.add(path)
                if kind=='tree':continue
                supported=eligible(path)
                extra=(not supported and PurePosixPath(path).suffix.lower()=='.html' and not (set(PurePosixPath(path).parts)&EXCLUDED))
                if not (supported or extra):continue
                oid=entry.get('sha','');size=entry.get('size',0)
                if not SHA.fullmatch(oid) or not isinstance(size,int) or size<0:raise ValueError('Invalid GitHub blob metadata')
                if supported:inventory[path]=oid
                if kind!='blob' or mode not in ('100644','100755'):
                    if supported:skipped['non_regular']+=1
                    continue
                if size>MAX_FILE_BYTES:
                    if supported:skipped['file_size']+=1
                    continue
                if supported and len(items)>=MAX_FILES:skipped['file_count']+=1;continue
                if supported and total+size>MAX_BYTES:skipped['total_bytes']+=1;continue
                if extra and (len(html)>=24 or html_bytes+size>300_000):continue
                try:
                    if oid in self.cache:text=self.cache[oid]
                    else:
                        data=request(raw,'https://raw.githubusercontent.com/'+self.repo+'/'+sha+'/'+quote(path,safe='/'),MAX_FILE_BYTES,self.deadline)
                        if len(data)!=size or hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()!=oid:
                            raise ValueError('Git blob integrity mismatch')
                        text=data.decode('utf-8')
                        if '\x00' in text:
                            if supported:skipped['binary']+=1
                            continue
                        if self.cached_bytes+size<=6_000_000 and len(self.cache)<1500:
                            self.cache[oid]=text;self.cached_bytes+=size
                except (ValueError,UnicodeError,requests.RequestException,TimeoutError):
                    if supported:skipped['unreadable']+=1
                    continue
                if supported:items.append((path,text));total+=size
                else:html[path]=text;html_bytes+=size
        if inventory and not items:raise ValueError('No supported source files could be retrieved within limits')
        result=snapshot(items,inventory=inventory,skipped=skipped,eligible_count=len(inventory))
        result.architecture_files=html
        return result

def fetch_pair(repo,head='HEAD',base=None, *, exact_verified=False):
    repo=validate_repo(repo)
    if not REF.fullmatch(head) or '..' in head or (base and (not REF.fullmatch(base) or '..' in base)):raise ValueError('invalid commit/branch ref')
    if exact_verified and (not SHA.fullmatch(head) or not base or not SHA.fullmatch(base)):
        raise ValueError('verified snapshot mode requires exact base and head SHAs')
    deadline=time.monotonic()+35
    with api_session() as session:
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
    # Never send the metadata token to codeload or raw source hosts.
    with requests.Session() as session:
        session.trust_env=False;session.headers['User-Agent']='Preflight-public-source'
        def archive(sha):return from_zip(request(session,f'https://codeload.github.com/{repo}/zip/{sha}',MAX_ARCHIVE_BYTES,deadline))
        try:return repo,b['sha'],h['sha'],archive(b['sha']),archive(h['sha'])
        except ResponseTooLarge:
            reader=SourceSnapshots(repo,deadline)
            return repo,b['sha'],h['sha'],reader.read(b['sha']),reader.read(h['sha'])
