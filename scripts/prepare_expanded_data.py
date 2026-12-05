"""Build new, repository-disjoint model-ready splits; original Drive data is read-only."""
import argparse,hashlib,json
from pathlib import Path
from datetime import datetime,timezone
from collections import Counter
from src.preflight.diffs import clean_diff


def read(p):
    with Path(p).open(encoding='utf-8') as f:return [json.loads(s) for s in f if s.strip()]

def date(row):
    v=row['created_at'];return datetime.fromtimestamp(float(v)/1000,timezone.utc) if isinstance(v,(int,float)) else datetime.fromisoformat(v.replace('Z','+00:00'))

def key(r):return (r['repo'],int(r['pr_number']))

def run(old,new,holdout,out):
    old=Path(old);holdout=set(holdout);seen_ids=set();seen_diffs=set();train_pool=[];test=[]
    def locate(split):
        p=old/f'{split}_model.jsonl';return p if p.exists() else Path(str(p)+'.bin')
    # Prevent any reuse of historical validation/test examples in the new train set.
    for split in ('val','test'):
        for r in read(locate(split)):
            seen_ids.add(key(r));seen_diffs.add(hashlib.sha256(clean_diff(r['diff_text']).encode()).hexdigest())
    def accept(r,dest):
        if r.get('label') not in (0,1) or not isinstance(r.get('diff_text'),str):return
        d=clean_diff(r['diff_text']);digest=hashlib.sha256(d.encode()).hexdigest()
        if not d.strip() or key(r) in seen_ids or digest in seen_diffs:return
        date(r);seen_ids.add(key(r));seen_diffs.add(digest);dest.append({**r,'diff_text':d,'diff_char_len':len(d)})
    for r in read(locate('train')):
        if r['repo'] not in holdout:accept(r,train_pool)
    for r in read(new):accept(r,test if r['repo'] in holdout else train_pool)
    train_pool.sort(key=date);test.sort(key=date);cut=int(len(train_pool)*.8);splits={'train':train_pool[:cut],'val':train_pool[cut:],'test':test}
    for name,rows in splits.items():
        counts=Counter(r['label'] for r in rows)
        if len(rows)<20 or min(counts.get(0,0),counts.get(1,0))<5:raise ValueError(f'{name}: too few labeled examples for reliable experiment: {dict(counts)}')
    assert not (set(r['repo'] for r in splits['train']+splits['val'])&set(r['repo'] for r in test))
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    report={'protocol':'training pool = original train + new non-holdout repositories; chronological 80/20 train/val; fresh held-out repositories excluded entirely from training and validation; historical val/test exact duplicates excluded','holdout':sorted(holdout),'splits':{}}
    for name,rows in splits.items():
        with (out/f'{name}_model.jsonl').open('w',encoding='utf-8') as f:
            for r in rows:f.write(json.dumps(r,ensure_ascii=False)+'\n')
        report['splits'][name]={'count':len(rows),'labels':dict(Counter(r['label'] for r in rows)),'repositories':dict(Counter(r['repo'] for r in rows)),'first':date(rows[0]).isoformat(),'last':date(rows[-1]).isoformat()}
    (out/'manifest.json').write_text(json.dumps(report,indent=2));return report

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--old-data',required=True);p.add_argument('--new-data',required=True);p.add_argument('--holdout-repo',nargs='+',required=True);p.add_argument('--out',required=True);a=p.parse_args();print(json.dumps(run(a.old_data,a.new_data,a.holdout_repo,a.out),indent=2))
