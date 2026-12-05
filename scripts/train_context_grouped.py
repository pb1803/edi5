"""Exploratory grouped cross-fitting, retaining the predeclared repository holdout."""
import argparse, hashlib, json
from pathlib import Path
import numpy as np
from scipy.optimize import minimize
from scipy.special import expit
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import roc_auc_score, average_precision_score, f1_score, brier_score_loss, precision_score, recall_score, confusion_matrix
from xgboost import XGBClassifier

def apply(raw,cal):
    p=np.clip(raw,1e-6,1-1e-6);return expit(cal['a']*np.log(p/(1-p))+cal['b'])

def fit(raw,y):
    p=np.clip(raw,1e-6,1-1e-6);z=np.log(p/(1-p))
    def objective(w):
        a,b=w;u=a*z+b;e=expit(u)-y
        return float(np.logaddexp(0,u).sum()-y@u+.5*a*a),np.array([e@z+a,e.sum()])
    opt=minimize(objective,[1.,0.],jac=True,method='L-BFGS-B',bounds=[(.001,None),(None,None)])
    if not opt.success:raise ValueError('calibration failed')
    return {'method':'platt','a':float(opt.x[0]),'b':float(opt.x[1])}

def run(data,out):
    source=Path(data);rows=[json.loads(l) for l in source.read_text().splitlines() if l.strip()]
    keys={(r['repo'],r['head_sha']) for r in rows}
    if len(keys)!=len(rows) or any(r['schema_version']!=1 or r['label'] not in (0,1) or len(r['features'])!=20 for r in rows):raise ValueError('invalid or duplicate rows')
    pool=[r for r in rows if r['repo']!='pypa/build'];test=[r for r in rows if r['repo']=='pypa/build']
    def arrays(rs):return np.array([r['features'] for r in rs],dtype=float),np.array([r['label'] for r in rs]),np.array([r['repo'] for r in rs])
    X,y,g=arrays(pool);T,t,tg=arrays(test)
    if not np.isfinite(X).all() or not np.isfinite(T).all():raise ValueError('nonfinite features')
    folds=list(StratifiedGroupKFold(5,shuffle=True,random_state=42).split(X,y,g));calidx=np.concatenate([v for _,v in folds[:3]]);thridx=np.concatenate([v for _,v in folds[3:]])
    for name,labels,n,c in [('pool',y,200,20),('calibration',y[calidx],50,10),('threshold',y[thridx],50,10),('test',t,50,10)]:
        if len(labels)<n or min(sum(labels==0),sum(labels==1))<c:raise ValueError('insufficient data: '+name)
    assert not set(g[calidx])&set(g[thridx]) and not set(g)&set(tg)
    def model(kind,labels):
        if kind=='random_forest':return RandomForestClassifier(n_estimators=150,max_depth=5,class_weight='balanced',n_jobs=2,random_state=42)
        return XGBClassifier(n_estimators=150,max_depth=4,learning_rate=.05,n_jobs=2,random_state=42,scale_pos_weight=float(sum(labels==0)/sum(labels==1)))
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    report={'schema_version':1,'dataset_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'source_run':47520296959,'protocol':'Exploratory five-fold stratified repository-grouped cross-fitting on non-holdout sources; first three OOF folds calibrate, last two choose F1 threshold; full pool refit; untouched pypa/build repository test. Not chronological validation; single held-out repository; no serving selection on test.','counts':{'total':len(rows),'total_failures':int(sum(r['label'] for r in rows)),'pool':len(y),'pool_failures':int(sum(y)),'calibration':len(calidx),'calibration_failures':int(sum(y[calidx])),'threshold':len(thridx),'threshold_failures':int(sum(y[thridx])),'test':len(t),'test_failures':int(sum(t))},'fold_repos':[sorted(set(g[v])) for _,v in folds],'holdout_repos':['pypa/build'],'models':{}}
    for kind in ('random_forest','xgboost'):
        for scope,n in [('diff_only',7),('repository_context',20)]:
            oof=np.zeros(len(y))
            for tr,va in folds:
                m=model(kind,y[tr]);m.fit(X[tr,:n],y[tr]);oof[va]=m.predict_proba(X[va,:n])[:,1]
            cal=fit(oof[calidx],y[calidx]);q=apply(oof[thridx],cal);cut=float(max(np.unique(q),key=lambda z:(f1_score(y[thridx],q>=z,zero_division=0),z)))
            m=model(kind,y);m.fit(X[:,:n],y);raw=m.predict_proba(T[:,:n])[:,1];p=apply(raw,cal);pred=p>=cut;name=kind+'_'+scope
            if kind=='xgboost':
                file=out/(name+'.json');m.save_model(file)
            else:
                file=out/(name+'.json');trees=[]
                for est in m.estimators_:
                    tr=est.tree_;trees.append([[int(tr.feature[i]),float(tr.threshold[i]),int(tr.children_left[i]),int(tr.children_right[i]),float(tr.value[i,0,1]/tr.value[i,0].sum())] for i in range(tr.node_count)])
                file.write_text(json.dumps(trees,separators=(',',':')))
            report['models'][name]={'roc_auc':float(roc_auc_score(t,p)),'average_precision':float(average_precision_score(t,p)),'f1':float(f1_score(t,pred,zero_division=0)),'precision':float(precision_score(t,pred,zero_division=0)),'recall':float(recall_score(t,pred,zero_division=0)),'brier':float(brier_score_loss(t,p)),'confusion_matrix':confusion_matrix(t,pred,labels=[0,1]).tolist(),'calibration':{**cal,'threshold':cut},'features':n,'sha256':hashlib.sha256(file.read_bytes()).hexdigest()}
    (out/'metrics.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n');return report

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--data',required=True);p.add_argument('--out',required=True);a=p.parse_args();print(json.dumps(run(a.data,a.out),indent=2))
