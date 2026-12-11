"""Compare RF/XGB on identical historical splits. Run: python -m scripts.benchmark_trees --data DIR --out NEW_DIR"""
import argparse, hashlib, json, platform, time
from pathlib import Path
import numpy as np
import joblib, sklearn, xgboost
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, roc_auc_score, roc_curve, precision_recall_curve, confusion_matrix, precision_score, recall_score, f1_score, brier_score_loss, auc)
from sklearn.inspection import permutation_importance
from sklearn.calibration import calibration_curve
from src.preflight.diffs import clean_diff, features

NAMES=['files_with_additions','added_lines','deleted_lines','total_changed_lines','touches_test_with_additions','extensions_with_additions','diff_chars']

def load(root,split):
    p=Path(root)/f'{split}_model.jsonl'
    if not p.exists(): p=Path(str(p)+'.bin')
    rows=[json.loads(s) for s in p.open(encoding='utf-8') if s.strip()]
    xs=[]; ys=[]; ids=[]; keys=[]
    for r in rows:
        d=clean_diff(r['diff_text'])
        if not d.strip(): continue
        y=r['label']
        if y not in (0,1): raise ValueError('invalid label')
        xs.append(features(d)); ys.append(y); ids.append((r['repo'],r['pr_number'])); keys.append(hashlib.sha256(d.encode()).hexdigest())
    return np.asarray(xs),np.asarray(ys),ids,keys

def logits(p):
    p=np.clip(p,1e-6,1-1e-6);return np.log(p/(1-p)).reshape(-1,1)

def run(data,out):
    x,y,ids1,k1=load(data,'train'); v,vy,ids2,k2=load(data,'val'); t,ty,ids3,k3=load(data,'test')
    for a,b in [(ids1,ids2),(ids1,ids3),(ids2,ids3),(k1,k2),(k1,k3),(k2,k3)]:
        if set(a)&set(b): raise ValueError('cross-split duplicate')
    # Chronological validation blocks: model selection, calibration, threshold. Never tune on test.
    a=len(v)//2; b=a+(len(v)-a)//2
    assert all(len(np.unique(z))==2 for z in (y,vy[:a],vy[a:b],vy[b:],ty))
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    report={'protocol':'same 7 legacy diff features; 6 candidates per family; validation AP selection; Platt fit on next validation block; F1 threshold on final validation block; test used only for evaluation; previously examined holdout','counts':{'train':len(y),'val':len(vy),'test':len(ty),'selection':a,'calibration':b-a,'threshold':len(v)-b,'test_failures':int(sum(ty))},'features':NAMES,'versions':{'python':platform.python_version(),'sklearn':sklearn.__version__,'xgboost':xgboost.__version__},'models':{}}
    for name in ('random_forest','xgboost'):
        trials=[]; best=None
        configs=[{'n_estimators':n,'max_depth':d} for n in (100,250) for d in (3,6,10)]
        for config in configs:
            model=(RandomForestClassifier(**config,class_weight='balanced',random_state=42,n_jobs=2) if name=='random_forest' else xgboost.XGBClassifier(**config,learning_rate=.05,scale_pos_weight=float(sum(y==0)/sum(y==1)),random_state=42,n_jobs=2))
            start=time.perf_counter();model.fit(x,y); fit_ms=(time.perf_counter()-start)*1000
            ap=float(average_precision_score(vy[:a],model.predict_proba(v[:a])[:,1])); trials.append({'params':config,'validation_ap':ap,'fit_ms':fit_ms})
            if best is None or ap>best[0]:best=(ap,model,config,fit_ms)
        _,model,config,fit_ms=best
        cal=LogisticRegression().fit(logits(model.predict_proba(v[a:b])[:,1]),vy[a:b]); cp=cal.predict_proba(logits(model.predict_proba(v[b:])[:,1]))[:,1]
        threshold=float(max(np.unique(cp),key=lambda q:(f1_score(vy[b:],cp>=q,zero_division=0),q)))
        raw=model.predict_proba(t)[:,1]; p=cal.predict_proba(logits(raw))[:,1]; pred=p>=threshold
        # Warm single-PR latency including Platt transform, not HTTP or feature extraction.
        model.predict_proba(t[:1]); times=[]
        for row in t:
            start=time.perf_counter(); cal.predict_proba(logits(model.predict_proba(row.reshape(1,-1))[:,1]));times.append((time.perf_counter()-start)*1000)
        fpr,tpr,_=roc_curve(ty,p); prec,rec,_=precision_recall_curve(ty,p); obs,est=calibration_curve(ty,p,n_bins=8,strategy='quantile')
        importance=permutation_importance(model,t,ty,scoring='average_precision',n_repeats=5,random_state=42,n_jobs=1)
        artifact=out/(name+'.joblib');joblib.dump(model,artifact,compress=3)
        # Curve points retained at up to 48 uniform indices for compact display.
        def curve(a,b):
            idx=np.unique(np.linspace(0,len(a)-1,min(len(a),48)).round().astype(int));return [[round(float(a[i]),5),round(float(b[i]),5)] for i in idx]
        report['models'][name]={'selected_params':config,'trials':trials,'raw_roc_auc':float(roc_auc_score(ty,raw)),'raw_average_precision':float(average_precision_score(ty,raw)),'roc_auc':float(roc_auc_score(ty,p)),'average_precision':float(average_precision_score(ty,p)),'pr_auc':float(auc(rec,prec)),'precision':float(precision_score(ty,pred,zero_division=0)),'recall':float(recall_score(ty,pred,zero_division=0)),'f1':float(f1_score(ty,pred,zero_division=0)),'confusion_matrix':confusion_matrix(ty,pred,labels=[0,1]).tolist(),'brier':float(brier_score_loss(ty,p)),'raw_brier':float(brier_score_loss(ty,raw)),'calibration':{'method':'platt','a':float(cal.coef_[0,0]),'b':float(cal.intercept_[0]),'threshold':threshold},'fit_ms':fit_ms,'latency_ms':{'mean':float(np.mean(times)),'p95':float(np.percentile(times,95))},'artifact_bytes':artifact.stat().st_size,'importance':[{'feature':n,'mean':float(m),'std':float(s)} for n,m,s in zip(NAMES,importance.importances_mean,importance.importances_std)],'roc':curve(fpr,tpr),'pr':curve(rec,prec),'reliability':curve(est,obs)}
    (out/'tree-benchmark.json').write_text(json.dumps(report,indent=2,allow_nan=False));return report

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--data',required=True);p.add_argument('--out',required=True);a=p.parse_args();run(a.data,a.out)
