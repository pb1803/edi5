"""Reproducible training. Run from repository root with python -m scripts.train_v3."""
import argparse
import json
from pathlib import Path
import random
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.metrics import roc_auc_score, average_precision_score, precision_recall_fscore_support, confusion_matrix, brier_score_loss
import joblib
from src.preflight.diffs import features
from src.preflight.calibration import fit_platt, calibrate


def load(root, split):
    from src.preflight.dataset import load_split
    x,y=load_split(root,split)
    return x,np.array(y)


def metrics(y,p,threshold=.5):
    pred=np.asarray(p)>=threshold
    precision,recall,f1,_=precision_recall_fscore_support(y,pred,average='binary',zero_division=0)
    return dict(roc_auc=roc_auc_score(y,p),average_precision=average_precision_score(y,p),precision=precision,recall=recall,f1=f1,confusion_matrix=confusion_matrix(y,pred,labels=[0,1]).tolist(),brier=brier_score_loss(y,p),threshold=float(threshold))


def train_codebert(x,y,v,vy,out,name):
    import torch
    from transformers import AutoTokenizer, AutoModelForSequenceClassification
    from src.preflight.codebert import pooled_logits
    device='cuda' if torch.cuda.is_available() else 'cpu'
    if device!='cuda': raise RuntimeError('CodeBERT experiment requires a GPU; use --baseline-only on CPU.')
    tokenizer=AutoTokenizer.from_pretrained(name)
    weights=torch.tensor(len(y)/(2*np.bincount(y)),dtype=torch.float32,device=device)
    best_global=-1
    experiments=[]
    for loss_name in ('weighted','focal'):
        torch.manual_seed(42)
        model=AutoModelForSequenceClassification.from_pretrained(name,num_labels=2).to(device)
        # Freeze encoder except last two blocks to reduce activation memory for PR-level aggregation.
        for p in model.roberta.parameters(): p.requires_grad=False
        for p in model.roberta.encoder.layer[-2:].parameters(): p.requires_grad=True
        opt=torch.optim.AdamW((p for p in model.parameters() if p.requires_grad),lr=2e-5)
        scaler=torch.amp.GradScaler('cuda')
        best=-1; stale=0
        for epoch in range(3):
            model.train()
            for i in np.random.default_rng(42+epoch).permutation(len(y)):
                opt.zero_grad(set_to_none=True)
                with torch.autocast('cuda',dtype=torch.float16):
                    logits,_,_=pooled_logits(model,tokenizer,x[i],device,max_chunks=8)
                    target=torch.tensor([y[i]],device=device)
                    ce=torch.nn.functional.cross_entropy(logits.float()[None],target,weight=None,reduction='none')[0]
                    loss=ce*weights[target][0]
                    if loss_name=='focal': loss=loss*(1-torch.exp(-ce))**2
                scaler.scale(loss).backward(); scaler.unscale_(opt)
                torch.nn.utils.clip_grad_norm_(model.parameters(),1.)
                scaler.step(opt); scaler.update()
            p=code_scores(model,tokenizer,v,device)
            ap=average_precision_score(vy,p)
            experiments.append({'loss':loss_name,'epoch':epoch+1,'validation_ap':float(ap)})
            print(experiments[-1],flush=True)
            if ap>best_global:
                best_global=ap
                torch.save({'state_dict':model.state_dict(),'aggregation':'mean','max_chunks':8},out/'codebert_v3.pt')
            if ap>best: best=ap; stale=0
            else: stale+=1
            if stale>=1: break
        del model,opt,scaler
        torch.cuda.empty_cache()
    model=AutoModelForSequenceClassification.from_pretrained(name,num_labels=2).to(device)
    model.load_state_dict(torch.load(out/'codebert_v3.pt',map_location='cpu',weights_only=True)['state_dict'])
    (out/'training_log.json').write_text(json.dumps(experiments,indent=2))
    return model,tokenizer,device


def code_scores(model,tokenizer,texts,device):
    import torch
    from src.preflight.codebert import pooled_logits
    model.eval(); scores=[]
    with torch.inference_mode():
        for text in texts:
            logits,_,_=pooled_logits(model,tokenizer,text,device,max_chunks=8)
            scores.append(float(logits.float().softmax(-1)[1]))
    return np.asarray(scores)


def run(data,out,baseline_only=False,name='microsoft/codebert-base',v2_checkpoint=None):
    random.seed(42); np.random.seed(42)
    out=Path(out); out.mkdir(parents=True,exist_ok=False) # never overwrite prior artifacts
    x,y=load(data,'train'); v,vy=load(data,'val'); t,ty=load(data,'test')
    # Earlier validation half selects checkpoints; later half fits calibration.
    cut=len(v)//2; vc,cy=v[cut:],vy[cut:]
    assert set(cy)=={0,1} and set(vy[:cut])=={0,1}
    tf=make_pipeline(TfidfVectorizer(ngram_range=(1,2),min_df=2,max_features=60000,sublinear_tf=True),LogisticRegression(max_iter=500,class_weight='balanced',random_state=42))
    tf.fit(x,y); joblib.dump(tf,out/'tfidf.joblib')
    from xgboost import XGBClassifier
    xgb=XGBClassifier(n_estimators=150,max_depth=4,learning_rate=.05,scale_pos_weight=float((y==0).sum()/(y==1).sum()),random_state=42,n_jobs=2)
    xgb.fit(np.asarray([features(s) for s in x]),y); joblib.dump(xgb,out/'xgboost.joblib')
    c={'tfidf':tf.predict_proba(vc)[:,1],'xgboost':xgb.predict_proba(np.asarray([features(s) for s in vc]))[:,1]}
    test={'tfidf':tf.predict_proba(t)[:,1],'xgboost':xgb.predict_proba(np.asarray([features(s) for s in t]))[:,1]}
    if not baseline_only:
        model,tok,device=train_codebert(x,y,v[:cut],vy[:cut],out,name)
        c['codebert']=code_scores(model,tok,vc,device); test['codebert']=code_scores(model,tok,t,device)
        c['hybrid']=(c['tfidf']+c['codebert'])/2; test['hybrid']=(test['tfidf']+test['codebert'])/2
    if v2_checkpoint and not baseline_only:
        from src.preflight.codebert import CodeBERT
        old=CodeBERT(v2_checkpoint,name)
        c['codebert_v2']=np.array([old.score(s)[0] for s in vc]); test['codebert_v2']=np.array([old.score(s)[0] for s in t])
    params={k:fit_platt(p,cy) for k,p in c.items()}
    from sklearn.metrics import f1_score
    for k in params:
        calibrated=np.array([calibrate(p,params[k]) for p in c[k]])
        params[k]['threshold']=float(max(np.unique(calibrated),key=lambda th:f1_score(cy,calibrated>=th,zero_division=0)))
    report={'available':True,'split':'held-out test','counts':{'train':len(x),'validation':len(v),'calibration':len(vc),'test':len(t)},'models':{k:metrics(ty,[calibrate(p,params[k]) for p in test[k]],params[k]['threshold']) for k in test}}
    (out/'calibration.json').write_text(json.dumps(params,indent=2)); (out/'metrics.json').write_text(json.dumps(report,indent=2)); print(json.dumps(report,indent=2)); return report

if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('--data',required=True); parser.add_argument('--out',required=True); parser.add_argument('--baseline-only',action='store_true'); parser.add_argument('--model-name',default='microsoft/codebert-base'); parser.add_argument('--v2-checkpoint'); a=parser.parse_args(); run(a.data,a.out,a.baseline_only,a.model_name,a.v2_checkpoint)
