"""Research-only domain adaptation. Predeclared repository holdouts; no raw diff artifact or auto-promotion."""
import argparse,hashlib,json,os
from pathlib import Path
from collections import Counter
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.metrics import average_precision_score,f1_score,brier_score_loss
from xgboost import XGBClassifier
from scripts.train_context_grouped import fit,apply
from scripts.evaluate_actual_commits import metrics
from src.preflight.benchmark_models import load_benchmark
from src.preflight.calibration import calibrate

HOLDOUT={'run-llama/llama_index','agno-agi/agno','ethers-io/ethers.js','ethereumjs/ethereumjs-monorepo'}
DEVELOPMENT={'openai/openai-agents-python','langchain-ai/langsmith-sdk','wevm/viem','wevm/wagmi'}
NAMES=['files_with_additions','added_lines','deleted_lines','total_changed_lines','touches_test_with_additions','extensions_with_additions','diff_chars']

def collect(new,prior):
    rows=[];seen=set();digests=set()
    # The previous pypa/build test was already inspected. Do not turn it into development data.
    for file in sorted(Path(prior).rglob('context.jsonl')):
        for line in file.read_text().splitlines():
            r=json.loads(line)
            if r['repo']=='pypa/build' or r['repo'] in HOLDOUT or r['repo'] in DEVELOPMENT:continue
            key=(r['repo'],r['head_sha'])
            if key in seen:continue
            if r.get('schema_version')!=1 or len(r['features'])!=20:raise ValueError('Prior feature schema mismatch')
            seen.add(key);rows.append({**r,'features':r['features'][:7],'split':'development','domain':'historical'})
    for file in sorted(Path(new).rglob('vectors.jsonl')):
        for line in file.read_text().splitlines():
            r=json.loads(line);repo=r['repo'];key=(repo,r['head_sha']);digest=r['diff_sha256']
            expected='holdout' if repo in HOLDOUT else 'development' if repo in DEVELOPMENT else None
            if expected!=r['split'] or not expected:raise ValueError('Repository split mismatch')
            if key in seen or digest in digests:continue
            seen.add(key);digests.add(digest);rows.append(r)
    if any(len(r['features'])!=7 or r['label'] not in (0,1) or not np.isfinite(r['features']).all() for r in rows):raise ValueError('Invalid feature vector')
    return rows

def run(new,prior,out):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    rows=collect(new,prior);dev=[r for r in rows if r['split']=='development'];test=[r for r in rows if r['split']=='holdout']
    counts=lambda rs:{'n':len(rs),'failures':sum(r['label'] for r in rs),'repositories':sorted({r['repo'] for r in rs})}
    report={'status':'insufficient evidence','protocol':'Research candidate; numeric diff features only, fixed RF/XGB hyperparameters, five repository-disjoint cross-fit folds. First three OOF folds calibrate; last two choose F1 threshold and select by AP. Full development refit. New predeclared unseen repository holdout; no tuning or promotion on test. Historical pypa/build excluded. Exact-head CI labels are not causal failure labels.',
            'source_run':os.getenv('GITHUB_RUN_ID'),'prior_source_run':47520296959,'features':NAMES,'counts':{'development':counts(dev),'holdout':counts(test),'repositories':{repo:counts([r for r in rows if r['repo']==repo]) for repo in sorted({r['repo'] for r in rows})}},'models':{}}
    def save(): (out/'metrics.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n');print(json.dumps(report,indent=2,allow_nan=False))
    def enough(rs,n,c):return len(rs)>=n and min(sum(r['label']==1 for r in rs),sum(r['label']==0 for r in rs))>=c
    if not enough(dev,200,20) or not enough(test,50,10) or not enough([r for r in test if r['domain']=='ai'],15,2) or not enough([r for r in test if r['domain']=='web3'],15,2):
        report['reason']='Insufficient independent development or domain-holdout labels; no candidate trained.';save();return report
    if set(r['repo'] for r in dev)&set(r['repo'] for r in test):raise ValueError('Repository leakage')
    X=np.asarray([r['features'] for r in dev],dtype=float);y=np.asarray([r['label'] for r in dev]);g=np.asarray([r['repo'] for r in dev])
    T=np.asarray([r['features'] for r in test],dtype=float);ty=np.asarray([r['label'] for r in test])
    folds=list(StratifiedGroupKFold(5,shuffle=True,random_state=42).split(X,y,g))
    calidx=np.concatenate([v for _,v in folds[:3]]);thridx=np.concatenate([v for _,v in folds[3:]])
    if any(len(set(y[tr]))<2 for tr,_ in folds) or min(np.bincount(y[calidx],minlength=2))<10 or min(np.bincount(y[thridx],minlength=2))<10:
        report['reason']='Insufficient classes in repository-grouped OOF blocks';save();return report
    assert not set(g[calidx])&set(g[thridx])
    report['fold_repos']=[sorted(set(g[v])) for _,v in folds]
    report['dataset_sha256']=hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest()
    def model(kind,labels):
        if kind=='random_forest':return RandomForestClassifier(n_estimators=150,max_depth=5,class_weight='balanced',n_jobs=2,random_state=42)
        return XGBClassifier(n_estimators=150,max_depth=4,learning_rate=.05,n_jobs=2,random_state=42,scale_pos_weight=float(sum(labels==0)/sum(labels==1)))
    candidates={};finals={}
    for kind in ('random_forest','xgboost'):
        oof=np.zeros(len(y))
        for tr,va in folds:
            m=model(kind,y[tr]);m.fit(X[tr],y[tr]);oof[va]=m.predict_proba(X[va])[:,1]
        cal=fit(oof[calidx],y[calidx]);q=apply(oof[thridx],cal);cut=float(max(np.unique(q),key=lambda z:(f1_score(y[thridx],q>=z,zero_division=0),z)))
        candidates[kind]={'calibration':{**cal,'threshold':cut},'development_ap':float(average_precision_score(y[thridx],q)),'development_f1':float(f1_score(y[thridx],q>=cut,zero_division=0))}
        m=model(kind,y);m.fit(X,y);finals[kind]=m
    selected=max(candidates,key=lambda k:candidates[k]['development_ap'])
    report['selected_on_development']=selected
    def summarize(p,cut):
        pred=p>=cut
        result=metrics(ty,pred,p);result['brier']=float(brier_score_loss(ty,p));result['threshold']=cut
        result['domains']={}
        for d in ('ai','web3'):
            idx=np.asarray([r['domain']==d for r in test]);result['domains'][d]=metrics(ty[idx].tolist(),pred[idx].tolist(),p[idx].tolist())
        return result
    # Test metrics are generated only after model selection is frozen.
    for kind,m in finals.items():
        meta=candidates[kind];p=apply(m.predict_proba(T)[:,1],meta['calibration'])
        report['models'][kind+'_candidate']={**meta,'holdout':summarize(p,meta['calibration']['threshold'])}
        if kind=='xgboost':
            file=out/'xgboost.json';m.save_model(file)
        else:
            file=out/'random_forest.json';trees=[]
            for est in m.estimators_:
                tr=est.tree_;trees.append([[int(tr.feature[i]),float(tr.threshold[i]),int(tr.children_left[i]),int(tr.children_right[i]),float(tr.value[i,0,1]/tr.value[i,0].sum())] for i in range(tr.node_count)])
            file.write_text(json.dumps(trees,separators=(',',':')))
        report['models'][kind+'_candidate']['artifact_sha256']=hashlib.sha256(file.read_bytes()).hexdigest()
    root=Path(__file__).resolve().parents[1]/'docs';_,frozen=load_benchmark(str(root))
    follow=json.loads((root/'research/monotonic-calibration.json').read_text())['models']
    for kind,m in frozen.items():
        cal=follow[kind]['calibration'];p=np.asarray([calibrate(float(q),cal) for q in m.predict_proba(T)[:,1]])
        report['models'][kind+'_frozen']={'holdout':summarize(p,cal['threshold'])}
    report['always_pass']=metrics(ty.tolist(),[False]*len(ty))
    report['status']='trained research candidate; not promoted';save();return report

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--new',required=True);p.add_argument('--prior',required=True);p.add_argument('--out',required=True);a=p.parse_args();run(a.new,a.prior,a.out)
