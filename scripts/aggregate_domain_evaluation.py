"""Aggregate actual external evaluation outputs; never invent missing labels."""
import argparse,json,os
from pathlib import Path
from scripts.evaluate_actual_commits import metrics

def aggregate(root):
    groups={'ai':[],'web3':[]};seen=set();digests=set();sources={}
    for p in sorted(Path(root).rglob('actual-commit-evaluation.json')):
        domain=next((d for d in groups if any(x.startswith('domain-'+d+'-') for x in p.parts)),None)
        if not domain:continue
        report=json.loads(p.read_text())
        for row in report['records']:
            key=(row['repo'].lower(),row['head_sha']);digest=row['diff_sha256']
            if key in seen or digest in digests:continue
            seen.add(key);digests.add(digest);groups[domain].append(row)
        source=next(x for x in p.parts if x.startswith('domain-'+domain+'-'))
        sources[source]=report.get('skips',{})
    def summarize(rows):
        y=[r['label'] for r in rows]
        return {'n':len(y),'failures':sum(y),'always_pass':metrics(y,[False]*len(y)),
                'primary':metrics(y,[r['ml_alert'] for r in rows],[r['probability'] for r in rows]),
                **{k:metrics(y,[r['comparators'][k]['alert'] for r in rows],[r['comparators'][k]['score'] for r in rows]) for k in ('random_forest','xgboost')}}
    all_rows=groups['ai']+groups['web3']
    return {'protocol':'Frozen CPU models, exact-head natural CI outcomes, diff-only, no fitting, deduplicated repository SHA and diff hash. Preflight checks excluded as labels. CI failures may be infrastructure-related.',
            'source_run':os.getenv('GITHUB_RUN_ID'),'overall':summarize(all_rows),'domains':{k:summarize(v) for k,v in groups.items()},
            'repositories':{repo:summarize([r for r in all_rows if r['repo']==repo]) for repo in sorted({r['repo'] for r in all_rows})},'skips':sources,'records':all_rows}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--out',required=True);a=p.parse_args()
    report=aggregate(a.root);Path(a.out).write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k!='records'},indent=2))
    if not report['records']:raise SystemExit('No actual eligible CI outcomes retrieved')
