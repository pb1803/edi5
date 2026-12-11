"""Resume a fixed public CI collection plan using retained numeric artifacts."""
import argparse,hashlib,json
from pathlib import Path
from scripts.mine_ci_expansion import GitHub,mine
from src.preflight.diffs import clean_diff,features
ROOT=Path(__file__).resolve().parents[1]
CONFIG=json.loads((ROOT/'docs/research/expansion-v2-plan.json').read_text())

def run(existing,out,raw_root,limit):
    existing=Path(existing);out=Path(out);raw_root=Path(raw_root)
    out.mkdir(parents=True,exist_ok=True);raw_root.mkdir(parents=True,exist_ok=True)
    records={}
    for p in sorted(existing.rglob('vectors.jsonl')):
        for line in p.read_text().splitlines():
            r=json.loads(line);records[(r['repo'].lower(),r['head_sha'].lower())]=r
    api=GitHub()
    sources=sorted(CONFIG['sources'],key=lambda r:r['split']!='holdout')
    results=[]
    for s in sources:
        repo=s['repo'];slug=s['slug'];current=sum(k[0]==repo.lower() for k in records)
        if current>=limit:continue
        dest=out/slug;dest.mkdir(exist_ok=True)
        raw=raw_root/slug
        summary=mine([repo],raw,limit-current,CONFIG['scan_limit'],exclude_heads=set(records),api=api)
        rows=[]
        for line in (raw/'records.jsonl').read_text().splitlines():
            r=json.loads(line);d=clean_diff(r['diff_text'])
            if not d.strip():continue
            item={k:r[k] for k in ('repo','head_sha','label','pr_number','merge_base_sha','label_source','checks','license','created_at')}
            item.update(domain=s['domain'],split=s['split'],features=features(d),diff_sha256=hashlib.sha256(d.encode()).hexdigest())
            records[(repo.lower(),r['head_sha'].lower())]=item;rows.append(item)
        (dest/'vectors.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in rows))
        (dest/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
        (raw/'records.jsonl').unlink()
        results.append({'repository':repo,'previous':current,'new':len(rows),'status':summary['status']})
        print(json.dumps(results[-1]),flush=True)
        if summary['status']=='partial':break
    report={'source_run':48725113540,'sources':results,'combined_unique_heads':len(records),'target_per_repository':limit,'note':'Numeric features and evidence identifiers only; raw diffs discarded.'}
    (out/'resume-summary.json').write_text(json.dumps(report,indent=2)+'\n')
    return report
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('existing','out','raw-root'):p.add_argument('--'+name,required=True)
    p.add_argument('--limit',type=int,default=60)
    a=p.parse_args()
    if not 1<=a.limit<=CONFIG['limit_per_repo']:raise ValueError('Invalid target')
    print(json.dumps(run(a.existing,a.out,a.raw_root,a.limit),indent=2))
