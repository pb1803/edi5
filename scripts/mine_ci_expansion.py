"""Collect exact-head public CI labels and bounded diffs; no repository code execution.
Run in Colab or a network-enabled shell. Keep raw diffs private and inspect licensing.
"""
import argparse,hashlib,json,os,re,time
from pathlib import Path
from collections import Counter
from urllib.parse import quote
import requests
from src.preflight.github_snapshot import validate_repo,SHA

DEFAULT_REPOS=['openai/swarm','openai/openai-agents-python','langchain-ai/langgraph','huggingface/transformers','paulmillr/noble-hashes','wevm/viem','vitejs/vite','pallets/click','pallets/itsdangerous','sindresorhus/ky','wevm/abitype']
from src.preflight.ci_outcomes import CI,ADMIN,label_checks,label_workflow_runs

def rate_limit_delay(headers,exhausted=False,now=None):
    now=time.time() if now is None else now
    try:
        if exhausted:return max(1,float(headers['X-RateLimit-Reset'])-now+5)
        return max(60,float(headers.get('Retry-After',60))+5)
    except (KeyError,ValueError,TypeError):
        return 3605 if exhausted else 65

class GitHub:
    def __init__(self):
        self.session=requests.Session();self.session.headers.update({'Accept':'application/vnd.github+json','User-Agent':'Preflight-academic-CI-research','X-GitHub-Api-Version':'2022-11-28'});token=os.getenv('GITHUB_TOKEN')
        if token:self.session.headers['Authorization']='Bearer '+token
        self.wait_budget=max(0,min(14400,int(os.getenv('PREFLIGHT_RATE_WAIT_SECONDS','0'))))
    def get(self,path,params=None,accept=None,limit=4_000_000):
        headers={'Accept':accept} if accept else {}
        while True:
            delay=None
            with self.session.get('https://api.github.com'+path,params=params,headers=headers,timeout=(5,20),allow_redirects=False,stream=True) as response:
                exhausted=response.status_code==403 and response.headers.get('X-RateLimit-Remaining')=='0'
                limited=exhausted or response.status_code==429 or (response.status_code==403 and 'Retry-After' in response.headers)
                if limited:
                    delay=rate_limit_delay(response.headers,exhausted)
                else:
                    response.raise_for_status()
                    if response.status_code!=200:raise ValueError('unexpected GitHub response')
                    data=bytearray()
                    for chunk in response.iter_content(65536):
                        data.extend(chunk)
                        if len(data)>limit:raise ValueError('response exceeds size limit')
                    return bytes(data).decode('utf-8') if accept else json.loads(data)
            if delay is None or delay>self.wait_budget:raise RuntimeError('GitHub rate limit exhausted; preserve partial run')
            self.wait_budget-=delay
            print('Respecting GitHub retry interval:',round(delay),'seconds',flush=True)
            time.sleep(delay)
    def pages(self,path,field=None,**params):
        for page in range(1,6):
            d=self.get(path,{**params,'per_page':100,'page':page});rows=d[field] if field else d
            yield from rows
            if len(rows)<100:return
        raise ValueError('pagination cap reached')




def mine(repos,out,limit=50,scan_limit=150,metadata_only=False,exclude_heads=None,api=None):
    out=Path(out);out.mkdir(parents=True,exist_ok=False);api=api or GitHub();exclude_heads=exclude_heads or set();summary={'protocol':'latest substantive completed exact-head check runs (workflow-run fallback if no relevant checks); timeout=failure; no canceled/ambiguous outcomes; PR compare diff at exact head/merge-base; metadata-only runs do not fetch diffs','metadata_only':metadata_only,'sources':{},'accepted':0,'labels':{'0':0,'1':0},'started_at':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'status':'running'};seen=set();hashes=set()
    def save(): (out/'summary.json').write_text(json.dumps(summary,indent=2))
    save()
    with (out/'records.jsonl').open('w',encoding='utf-8') as f:
        try:
            for repo in repos:
                repo=validate_repo(repo);counts=Counter();summary['sources'][repo]=dict(counts)
                try:
                    meta=api.get('/repos/'+repo);summary['sources'][repo]={'license':(meta.get('license') or {}).get('spdx_id'),'language':meta.get('language')}
                    # Source selection is recent closed PRs, not selected using the CI outcome.
                    for pr in api.pages('/repos/'+repo+'/pulls',state='closed',sort='created',direction='desc'):
                        if counts['scanned']>=scan_limit or counts['accepted']>=limit:break
                        counts['scanned']+=1;sha=pr.get('head',{}).get('sha','');base=pr.get('base',{}).get('sha','');key=(repo,pr.get('number'))
                        if (repo.lower(),sha.lower()) in exclude_heads:counts['already_collected']+=1;continue
                        if key in seen or not SHA.fullmatch(sha) or not SHA.fullmatch(base):counts['invalid']+=1;continue
                        try:
                            checks=list(api.pages(f'/repos/{repo}/commits/{sha}/check-runs','check_runs',filter='latest'));label,selected=label_checks(checks,sha)
                            label_source='check-runs'
                            relevant=any(c.get('head_sha')==sha and CI.search(c.get('name','')) and not ADMIN.search(c.get('name','')) for c in checks)
                            if label is None and not relevant:
                                runs=list(api.pages(f'/repos/{repo}/actions/runs','workflow_runs',head_sha=sha));label,selected=label_workflow_runs(runs,sha);label_source='workflow-runs'
                            if label is None:counts['unlabeled']+=1;continue
                            row={'repo':repo,'pr_number':pr['number'],'head_sha':sha,'base_sha':base,'created_at':pr['created_at'],'label':label,'label_source':label_source,'checks':selected,'license':summary['sources'][repo]['license']}
                            if not metadata_only:
                                comparison=api.get(f'/repos/{repo}/compare/{base}...{sha}')
                                merge=(comparison.get('merge_base_commit') or {}).get('sha','');files=comparison.get('files') or []
                                if not SHA.fullmatch(merge) or not files or len(files)>=300:counts['unsupported_diff']+=1;continue
                                diff=api.get(f'/repos/{repo}/compare/{merge}...{sha}',accept='application/vnd.github.diff',limit=300_000)
                                if not diff.startswith('diff --git ') or 'GIT binary patch' in diff:counts['unsupported_diff']+=1;continue
                                digest=hashlib.sha256(diff.encode()).hexdigest()
                                if digest in hashes:counts['duplicate_diff']+=1;continue
                                hashes.add(digest);row.update({'merge_base_sha':merge,'diff_text':diff,'diff_char_len':len(diff)})
                            seen.add(key);f.write(json.dumps(row,ensure_ascii=False)+'\n');f.flush();counts['accepted']+=1;counts[f'label_{label}']+=1;summary['accepted']+=1;summary['labels'][str(label)]+=1
                        except (ValueError,requests.RequestException) as exc:counts['request_or_format_error']+=1;print(f'{repo} PR {pr.get("number")}: {type(exc).__name__}',flush=True)
                        summary['sources'][repo].update(counts);save()
                except (ValueError,requests.RequestException) as exc:counts['source_error']+=1;print(f'{repo}: {type(exc).__name__}',flush=True)
                summary['sources'][repo].update(counts);save()
            summary['status']='complete'
        except RuntimeError as exc:summary['status']='partial';summary['stop_reason']=str(exc)
        finally:save()
    return summary

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--repos',nargs='+',default=DEFAULT_REPOS);p.add_argument('--out',required=True);p.add_argument('--limit',type=int,default=50);p.add_argument('--scan-limit',type=int,default=150);p.add_argument('--metadata-only',action='store_true');a=p.parse_args();assert 1<=a.limit<=500 and a.limit<=a.scan_limit<=500;print(json.dumps(mine(a.repos,a.out,a.limit,a.scan_limit,a.metadata_only),indent=2))
