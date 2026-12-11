"""Compare data expansion on a fresh repository-disjoint holdout, without promotion."""
import argparse, hashlib, json, os
from pathlib import Path
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.metrics import average_precision_score, f1_score, brier_score_loss
from xgboost import XGBClassifier
from scripts.train_domain_candidate import collect as collect_prior
from scripts.train_context_grouped import fit, apply
from scripts.evaluate_actual_commits import metrics

ROOT=Path(__file__).resolve().parents[1]
CONFIG=json.loads((ROOT/'docs/research/expansion-v2-plan.json').read_text())

def operating_points(y,p,budget=.20):
    """Select thresholds only on development predictions; ties favor precision."""
    y=np.asarray(y);p=np.asarray(p)
    if set(y)!={0,1} or not np.isfinite(p).all():raise ValueError('Both classes and finite scores required')
    cuts=np.unique(np.r_[p,np.nextafter(p.max(),np.inf)])
    rows=[]
    for cut in cuts:
        a=p>=cut;tp=int(sum(a & (y==1)));fp=int(sum(a & (y==0)))
        rows.append({'threshold':float(cut),'recall':tp/int(sum(y==1)),
                     'precision':tp/max(tp+fp,1),'false_positive_rate':fp/int(sum(y==0)),
                     'f1':float(f1_score(y,a,zero_division=0))})
    return {'max_f1':max(rows,key=lambda r:(r['f1'],r['precision'],r['threshold'])),
            'fpr_budget':max((r for r in rows if r['false_positive_rate']<=budget),
                             key=lambda r:(r['recall'],r['precision'],r['threshold']))}

def assemble(new,old,prior):
    previous=[r for r in collect_prior(old,prior) if r['split']=='development']
    declared={r['repo'].lower():r for r in CONFIG['sources']}
    seen={(r['repo'].lower(),r['head_sha'].lower()) for r in previous}
    oldrepos={r['repo'].lower() for r in previous}
    if oldrepos & set(declared):raise ValueError('Expansion overlaps historical development repositories')
    hashes={r['diff_sha256'] for r in previous if r.get('diff_sha256')}
    fresh=[];skips={'duplicate':0,'cross_split_digest':0}
    # Development first, so holdout duplicates cannot displace development rows.
    rows=[json.loads(line) for file in sorted(Path(new).rglob('vectors.jsonl')) for line in file.read_text().splitlines() if line.strip()]
    for r in sorted(rows,key=lambda r:(r['split']!='development',r['repo'],r['head_sha'])):
        repo=r['repo'].lower();expected=declared.get(repo)
        if not expected or any(r[k]!=expected[k] for k in ('split','domain')):raise ValueError('Undeclared source or split')
        if len(r['features'])!=7 or r['label'] not in (0,1) or not np.isfinite(r['features']).all():raise ValueError('Invalid numeric vector')
        key=(repo,r['head_sha'].lower());digest=r['diff_sha256']
        if key in seen or digest in hashes:
            skips['duplicate']+=1
            if r['split']=='holdout':skips['cross_split_digest']+=1
            continue
        seen.add(key);hashes.add(digest);fresh.append(r)
    return previous,[r for r in fresh if r['split']=='development'],[r for r in fresh if r['split']=='holdout'],skips

def arrays(rows):
    return np.asarray([r['features'] for r in rows],dtype=float),np.asarray([r['label'] for r in rows]),np.asarray([r['repo'].lower() for r in rows])

def model(kind,y):
    if kind=='random_forest':return RandomForestClassifier(n_estimators=150,max_depth=5,class_weight='balanced',n_jobs=2,random_state=42)
    return XGBClassifier(n_estimators=150,max_depth=4,learning_rate=.05,n_jobs=2,random_state=42,scale_pos_weight=float(sum(y==0)/sum(y==1)))

def fit_development(rows,kind):
    x,y,g=arrays(rows)
    folds=list(StratifiedGroupKFold(5,shuffle=True,random_state=42).split(x,y,g))
    ci=np.concatenate([v for _,v in folds[:3]]);ti=np.concatenate([v for _,v in folds[3:]])
    if set(g[ci])&set(g[ti]) or any(len(set(y[t]))<2 for t,_ in folds) or min(np.bincount(y[ci],minlength=2))<10 or min(np.bincount(y[ti],minlength=2))<10:raise ValueError('Insufficient grouped development classes')
    oof=np.zeros(len(y))
    for tr,va in folds:
        m=model(kind,y[tr]);m.fit(x[tr],y[tr]);oof[va]=m.predict_proba(x[va])[:,1]
    cal=fit(oof[ci],y[ci]);q=apply(oof[ti],cal)
    meta={'calibration':cal,'development_average_precision':float(average_precision_score(y[ti],q)),
          'operating_points':operating_points(y[ti],q,CONFIG['development_fpr_budget']),
          'fold_repositories':[sorted(set(g[v])) for _,v in folds]}
    m=model(kind,y);m.fit(x,y);return m,meta

def counts(rows):
    return {'n':len(rows),'failures':int(sum(r['label'] for r in rows)),'repositories':sorted({r['repo'] for r in rows})}

def enough(rows,n,c):
    return len(rows)>=n and min(sum(r['label']==1 for r in rows),sum(r['label']==0 for r in rows))>=c

def run(new,old,prior,out):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    base,added,test,skips=assemble(new,old,prior)
    dev=base+added
    report={'status':'insufficient evidence','source_run':os.getenv('GITHUB_RUN_ID'),'plan':CONFIG,
            'counts':{'prior':counts(base),'added':counts(added),'expanded':counts(dev),'holdout':counts(test),
                      'holdout_domains':{d:counts([r for r in test if r['domain']==d]) for d in ('ai','web','web3')}},
            'dataset_sha256':hashlib.sha256(json.dumps([base,added,test],sort_keys=True).encode()).hexdigest(),
            'deduplication':skips,'limitations':['Historical context rows lack diff hashes; repository/SHA deduplication is available for them.','CI outcomes may reflect infrastructure or flaky checks; not causal failure labels.','Development FPR budget is not a guaranteed external FPR.'],'models':{}}
    def save():
        (out/'metrics.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n');print(json.dumps(report,indent=2,allow_nan=False))
    if not enough(base,200,20) or not enough(added,200,20) or not enough(test,100,15) or len({r['repo'] for r in test})<3 or any(not enough([r for r in test if r['domain']==d],15,2) for d in ('ai','web','web3')):
        report['reason']='Insufficient new development or independent holdout evidence';save();return report
    assert not {r['repo'].lower() for r in dev}&{r['repo'].lower() for r in test}
    trained={}
    # Freeze all choices before accessing holdout metrics.
    for scope,rows in [('prior',base),('expanded',dev)]:
        for kind in ('random_forest','xgboost'):
            m,meta=fit_development(rows,kind);trained[scope+'_'+kind]=(m,meta)
    report['selected_on_development']=max((k for k in trained if k.startswith('expanded_')),key=lambda k:(trained[k][1]['operating_points']['fpr_budget']['recall'],trained[k][1]['development_average_precision']))
    x,y,_=arrays(test)
    for name,(m,meta) in trained.items():
        p=apply(m.predict_proba(x)[:,1],meta['calibration'])
        results={}
        for point,v in meta['operating_points'].items():
            cut=v['threshold'];pred=p>=cut
            results[point]={**metrics(y,pred,p),'brier':float(brier_score_loss(y,p)),
                            'threshold':cut,'domains':{d:metrics(y[idx],pred[idx],p[idx]) for d in ('ai','web','web3') if (idx:=np.asarray([r['domain']==d for r in test])).any()}}
        file=out/(name+'.json')
        if name.endswith('xgboost'):m.save_model(file)
        else:
            trees=[]
            for est in m.estimators_:
                t=est.tree_;trees.append([[int(t.feature[i]),float(t.threshold[i]),int(t.children_left[i]),int(t.children_right[i]),float(t.value[i,0,1]/t.value[i,0].sum())] for i in range(t.node_count)])
            file.write_text(json.dumps(trees,separators=(',',':')))
        report['models'][name]={**meta,'holdout':results,'artifact_sha256':hashlib.sha256(file.read_bytes()).hexdigest()}
    report['always_pass']=metrics(y,[False]*len(y))
    report['status']='completed research experiment; not promoted';save();return report

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('new','old','prior','out'):p.add_argument('--'+name,required=True)
    a=p.parse_args();run(a.new,a.old,a.prior,a.out)
