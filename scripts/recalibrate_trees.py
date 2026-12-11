"""Exploratory monotonic recalibration of the already fitted tree benchmark.
Only validation labels fit calibration/threshold; test evaluates the fixed protocol.
"""
import argparse
import json
from pathlib import Path
import joblib
import numpy as np
from scipy.optimize import minimize
from scipy.special import expit
from sklearn.metrics import (average_precision_score, brier_score_loss, confusion_matrix,
                             f1_score, precision_score, recall_score, roc_auc_score)
from scripts.benchmark_trees import load, logits


def fit_monotonic(raw, y):
    z=logits(np.asarray(raw,dtype=float)).ravel(); y=np.asarray(y,dtype=float)
    if len(z)!=len(y) or set(y)!={0,1}: raise ValueError('calibration needs both classes')
    def objective(w):
        a,b=w; u=a*z+b; e=expit(u)-y
        return float(np.logaddexp(0,u).sum()-y@u+.5*a*a), np.array([e@z+a,e.sum()])
    opt=minimize(objective,[1.,0.],jac=True,method='L-BFGS-B',bounds=[(.001,None),(None,None)])
    if not opt.success: raise ValueError('monotonic calibration optimization failed')
    return {'method':'platt','a':float(opt.x[0]),'b':float(opt.x[1])}


def apply(raw,p):
    return expit(p['a']*logits(np.asarray(raw,dtype=float)).ravel()+p['b'])


def run(data,models,out):
    _,_,_,_=load(data,'train'); v,vy,_,_=load(data,'val'); t,ty,_,_=load(data,'test')
    a=len(v)//2; b=a+(len(v)-a)//2
    report={'protocol':'Fixed previously fitted models; positive-slope Platt fit on middle chronological validation block, F1 threshold on final block; previously examined held-out data, exploratory follow-up only','counts':{'calibration':b-a,'threshold':len(v)-b,'test':len(ty),'test_failures':int(sum(ty))},'models':{}}
    for name in ('random_forest','xgboost'):
        model=joblib.load(Path(models)/(name+'.joblib')) # trusted local artifacts only
        p=fit_monotonic(model.predict_proba(v[a:b])[:,1],vy[a:b])
        q=apply(model.predict_proba(v[b:])[:,1],p)
        threshold=float(max(np.unique(q),key=lambda z:(f1_score(vy[b:],q>=z,zero_division=0),z)))
        raw=model.predict_proba(t)[:,1]; score=apply(raw,p); pred=score>=threshold
        report['models'][name]={'calibration':{**p,'threshold':threshold},'roc_auc':float(roc_auc_score(ty,score)),'average_precision':float(average_precision_score(ty,score)),'raw_roc_auc':float(roc_auc_score(ty,raw)),'raw_average_precision':float(average_precision_score(ty,raw)),'brier':float(brier_score_loss(ty,score)),'precision':float(precision_score(ty,pred,zero_division=0)),'recall':float(recall_score(ty,pred,zero_division=0)),'f1':float(f1_score(ty,pred,zero_division=0)),'confusion_matrix':confusion_matrix(ty,pred,labels=[0,1]).tolist()}
    out=Path(out);out.mkdir(parents=True,exist_ok=False);(out/'monotonic-calibration.json').write_text(json.dumps(report,indent=2,allow_nan=False));return report


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--data',required=True);p.add_argument('--models',required=True);p.add_argument('--out',required=True);a=p.parse_args();print(json.dumps(run(a.data,a.models,a.out),indent=2))
