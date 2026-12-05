"""Train a repository-context classifier only when enough independently labeled rows exist.
Compare matched diff-only versus diff+context XGBoost on unseen repositories.
"""
import argparse,json,hashlib
from pathlib import Path
from collections import Counter
import numpy as np
import joblib
from sklearn.metrics import average_precision_score,roc_auc_score,precision_recall_fscore_support,confusion_matrix,brier_score_loss
from sklearn.linear_model import LogisticRegression
from xgboost import XGBClassifier
from src.preflight.context_features import NAMES,SCHEMA_VERSION
from scripts.prepare_expanded_data import date


def logits(p):
    p=np.clip(p,1e-6,1-1e-6);return np.log(p/(1-p)).reshape(-1,1)

def run(path,holdout,out):
    with Path(path).open() as f:rows=[json.loads(l) for l in f if l.strip()]
    if any(r.get('schema_version')!=SCHEMA_VERSION or len(r.get('features',[]))!=len(NAMES) or r.get('label') not in (0,1) for r in rows):raise ValueError('schema/label mismatch')
    keys=[(r['repo'],r['head_sha']) for r in rows]
    if len(keys)!=len(set(keys)):raise ValueError('duplicate commit')
    held=set(holdout);pool=sorted([r for r in rows if r['repo'] not in held],key=date);test=sorted([r for r in rows if r['repo'] in held],key=date);cut=int(len(pool)*.8);train,val=pool[:cut],pool[cut:];mid=len(val)//2
    # Small pilot rows are insufficient for a robust learned repository model.
    for name,rs,minimum,min_class in [('train',train,200,20),('validation calibration',val[:mid],25,5),('validation threshold',val[mid:],25,5),('unseen repository test',test,50,10)]:
        c=Counter(r['label'] for r in rs)
        if len(rs)<minimum or min(c.get(0,0),c.get(1,0))<min_class:raise ValueError(f'{name}: insufficient independent labels ({dict(c)}); collect more data')
    out=Path(out);out.mkdir(parents=True,exist_ok=False);result={'schema_version':SCHEMA_VERSION,'holdout_repos':sorted(held),'counts':{'train':len(train),'val':len(val),'test':len(test)},'models':{},'protocol':'fixed matched XGBoost; training only on non-holdout repos; chronological validation; separate calibration and threshold blocks; one held-out repository-disjoint evaluation'}
    for mode,n in [('diff_only',7),('repository_context',len(NAMES))]:
        arr=lambda rs:np.asarray([r['features'][:n] for r in rs],dtype=float)
        lab=lambda rs:np.asarray([r['label'] for r in rs],dtype=int)
        y=lab(train);m=XGBClassifier(n_estimators=150,max_depth=4,learning_rate=.05,n_jobs=2,random_state=42,scale_pos_weight=float(sum(y==0)/sum(y==1)));m.fit(arr(train),y)
        cal=LogisticRegression().fit(logits(m.predict_proba(arr(val[:mid]))[:,1]),lab(val[:mid]));q=cal.predict_proba(logits(m.predict_proba(arr(val[mid:]))[:,1]))[:,1];vy=lab(val[mid:]);threshold=float(max(np.unique(q),key=lambda t:(precision_recall_fscore_support(vy,q>=t,average='binary',zero_division=0)[2],t)))
        ty=lab(test);raw=m.predict_proba(arr(test))[:,1];p=cal.predict_proba(logits(raw))[:,1];pr,rec,f1,_=precision_recall_fscore_support(ty,p>=threshold,average='binary',zero_division=0);file=out/(mode+'.ubj');m.save_model(file)
        result['models'][mode]={'features':NAMES[:n],'roc_auc':float(roc_auc_score(ty,p)),'raw_roc_auc':float(roc_auc_score(ty,raw)),'average_precision':float(average_precision_score(ty,p)),'precision':float(pr),'recall':float(rec),'f1':float(f1),'brier':float(brier_score_loss(ty,p)),'confusion_matrix':confusion_matrix(ty,p>=threshold,labels=[0,1]).tolist(),'calibration':{'method':'platt','a':float(cal.coef_[0,0]),'b':float(cal.intercept_[0]),'threshold':threshold},'sha256':hashlib.sha256(file.read_bytes()).hexdigest()}
    (out/'metrics.json').write_text(json.dumps(result,indent=2,allow_nan=False));return result

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--data',required=True);p.add_argument('--holdout-repo',nargs='+',required=True);p.add_argument('--out',required=True);a=p.parse_args();print(json.dumps(run(a.data,a.holdout_repo,a.out),indent=2))
