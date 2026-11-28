"""Held-out evaluation shared by the training script and artifact replay CLI."""
from time import perf_counter
import numpy as np
from sklearn.metrics import (roc_auc_score,average_precision_score,precision_recall_fscore_support,
                             confusion_matrix,brier_score_loss,precision_recall_curve,auc,log_loss)
from .calibration import calibrate
from .diffs import features


def metrics(y,p,threshold=.5,latency=None):
    y=np.asarray(y); p=np.asarray(p,dtype=float)
    if set(y)!={0,1} or len(y)!=len(p) or not np.isfinite(p).all() or ((p<0)|(p>1)).any(): raise ValueError('invalid binary evaluation data')
    pred=p>=threshold
    precision,recall,f1,_=precision_recall_fscore_support(y,pred,average='binary',zero_division=0)
    pr,re,_=precision_recall_curve(y,p)
    report=dict(roc_auc=float(roc_auc_score(y,p)),average_precision=float(average_precision_score(y,p)),pr_auc=float(auc(re,pr)),precision=float(precision),recall=float(recall),f1=float(f1),confusion_matrix=confusion_matrix(y,pred,labels=[0,1]).tolist(),brier=float(brier_score_loss(y,p)),log_loss=float(log_loss(y,p,labels=[0,1])),threshold=float(threshold))
    if latency is not None:
        t=np.asarray(latency,dtype=float)
        report['latency_ms']={'mean':float(t.mean()),'p50':float(np.percentile(t,50)),'p95':float(np.percentile(t,95)),'n':len(t)}
    return report


def score_one(mode,model,text):
    if mode in ('codebert','codebert_v2'): return model.score(text)[0]
    return float(model.predict_proba([text] if mode=='tfidf' else [features(text)])[0,1])


def score_models(models,texts,measure=False):
    """Single PR at a time, warm model; GPU scalar extraction synchronizes latency."""
    result={}; latency={}
    for mode,model in models.items():
        if measure and texts: score_one(mode,model,texts[0]) # exclude warm-up
        p=[]; times=[]
        for text in texts:
            start=perf_counter(); p.append(score_one(mode,model,text)); times.append((perf_counter()-start)*1000)
        result[mode]=np.asarray(p); latency[mode]=np.asarray(times)
    if 'codebert' in result and 'tfidf' in result:
        result['hybrid']=(result['codebert']+result['tfidf'])/2
        latency['hybrid']=latency['codebert']+latency['tfidf'] # sequential component estimate, not API latency
    return result,latency


def evaluate_scores(labels,scores,params,timing):
    output={}
    for mode,p in scores.items():
        cfg=params.get(mode,{'method':'identity','threshold':.5})
        t=timing.get(mode)
        output[mode]=metrics(labels,[calibrate(v,cfg) for v in p],cfg.get('threshold',.5),t)
        output[mode]['calibration_method']=cfg.get('method','platt')
        output[mode]['calibration_available']=mode in params
        output[mode]['raw_brier']=float(brier_score_loss(labels,p))
        if mode=='hybrid': output[mode]['latency_note']='sum of sequential component latencies; excludes HTTP and static analysis'
    return output
