"""Compute exact-commit repository features from a private expanded PR dataset."""
import argparse,json,time
from pathlib import Path
from collections import Counter, defaultdict, deque
from src.preflight.github_snapshot import fetch_pair
from src.preflight.repository import compare
from src.preflight.context_features import vector,NAMES,SCHEMA_VERSION


def interleave_records(stream):
    """Round-robin repositories without using CI outcome for ordering."""
    groups=defaultdict(deque)
    for line in stream:
        row=json.loads(line)
        groups[row.get('repo','')].append(row)
    while groups:
        for repo in list(groups):
            yield groups[repo].popleft()
            if not groups[repo]:del groups[repo]


def run(records,out,limit):
    out=Path(out);out.mkdir(parents=True,exist_ok=False);counts=Counter();seen=set();start=time.monotonic()
    with Path(records).open(encoding='utf-8') as f,(out/'context.jsonl').open('w',encoding='utf-8') as writer:
        for row in interleave_records(f):
            if counts['attempted']>=limit:break
            key=(row.get('repo'),row.get('head_sha'))
            if key in seen or row.get('label') not in (0,1) or not row.get('merge_base_sha') or not row.get('diff_text'):continue
            seen.add(key);counts['attempted']+=1
            try:
                repo,base,head,a,b=fetch_pair(row['repo'],row['head_sha'],row['merge_base_sha'],exact_verified=True);assert head==row['head_sha'] and base==row['merge_base_sha']
                r=compare(a,b)
                if not r['coverage']['complete_supported_scope']:counts['partial_scope']+=1;continue
                x=vector(row['diff_text'],r)
                record={'repo':repo,'head_sha':head,'base_sha':base,'pr_number':row['pr_number'],'created_at':row['created_at'],'label':row['label'],'schema_version':SCHEMA_VERSION,'features':x}
                writer.write(json.dumps(record)+'\n');writer.flush();counts['accepted']+=1;counts[f'label_{row["label"]}']+=1
            except Exception as exc:counts['error']+=1;print(type(exc).__name__,flush=True)
    report={'schema_version':SCHEMA_VERSION,'features':NAMES,'counts':dict(counts),'duration_seconds':time.monotonic()-start,'note':'Complete supported-file snapshots only; graph features are static and do not incorporate CI labels.'}
    (out/'summary.json').write_text(json.dumps(report,indent=2));return report

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--records',required=True);p.add_argument('--out',required=True);p.add_argument('--limit',type=int,default=100);a=p.parse_args();print(json.dumps(run(a.records,a.out,a.limit),indent=2))
