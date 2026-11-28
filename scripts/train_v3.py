"""Reproducible PR-level experiments. Run from repository root."""
import argparse
import json
from pathlib import Path
import random
import subprocess
import numpy as np
import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.metrics import average_precision_score,roc_auc_score
from src.preflight.diffs import features
from src.preflight.calibration import select_calibration
from src.preflight.artifacts import sha256_file
from src.preflight.evaluation import score_models,evaluate_scores

POOL={'aggregation':'mean','max_chunks':8,'max_length':512,'overlap':128}


def load(root,split):
    from src.preflight.dataset import load_split
    x,y=load_split(root,split)
    pairs=[(s,int(k)) for s,k in zip(x,y) if s.strip()]
    if len(pairs)!=len(x): print(f'{split}: excluded {len(x)-len(pairs)} empty cleaned diffs',flush=True)
    x,y=zip(*pairs)
    if set(y)!={0,1}: raise ValueError(f'{split}: need both classes')
    return list(x),np.asarray(y)


def write_json(path,value):
    temp=path.with_suffix(path.suffix+'.tmp'); temp.write_text(json.dumps(value,indent=2,allow_nan=False),encoding='utf-8'); temp.replace(path)


def train_codebert(x,y,v,vy,out,name):
    import torch
    from transformers import AutoTokenizer,AutoModelForSequenceClassification
    from src.preflight.codebert import CodeBERT,pooled_logits
    if not torch.cuda.is_available(): raise RuntimeError('Select a GPU or use --baseline-only.')
    device='cuda'; tokenizer=AutoTokenizer.from_pretrained(name)
    weights=torch.tensor(len(y)/(2*np.bincount(y)),dtype=torch.float32,device=device)
    best_global=-1; experiments=[]; selected=None
    for loss_name in ('weighted','focal'):
        torch.manual_seed(42); torch.cuda.manual_seed_all(42)
        model=AutoModelForSequenceClassification.from_pretrained(name,num_labels=2).to(device)
        for p in model.roberta.parameters(): p.requires_grad=False
        for p in model.roberta.encoder.layer[-2:].parameters(): p.requires_grad=True
        opt=torch.optim.AdamW((p for p in model.parameters() if p.requires_grad),lr=2e-5)
        scaler=torch.amp.GradScaler('cuda'); best=-1; stale=0
        for epoch in range(3):
            model.train(); running=0.
            for step,i in enumerate(np.random.default_rng(42+epoch).permutation(len(y)),1):
                opt.zero_grad(set_to_none=True)
                with torch.autocast('cuda',dtype=torch.float16):
                    logits,_,_=pooled_logits(model,tokenizer,x[i],device,**POOL)
                    target=torch.tensor([y[i]],device=device)
                    ce=torch.nn.functional.cross_entropy(logits.float()[None],target,reduction='none')[0]
                    loss=ce*weights[target][0]
                    if loss_name=='focal': loss=loss*(1-torch.exp(-ce))**2
                scaler.scale(loss).backward(); scaler.unscale_(opt)
                torch.nn.utils.clip_grad_norm_(model.parameters(),1.)
                scaler.step(opt); scaler.update(); running+=float(loss.detach())
                if step%100==0: print(f'{loss_name} epoch {epoch+1} PR {step}/{len(y)} loss {running/step:.4f}',flush=True)
            model.eval(); scores=[]
            with torch.inference_mode():
                for text in v:
                    logits,_,_=pooled_logits(model,tokenizer,text,device,**POOL)
                    scores.append(float(logits.softmax(-1)[1]))
            ap=float(average_precision_score(vy,scores)); roc=float(roc_auc_score(vy,scores))
            record={'loss':loss_name,'epoch':epoch+1,'train_loss':running/len(y),'validation_ap':ap,'validation_roc_auc':roc}
            experiments.append(record); print(record,flush=True)
            if ap>best_global:
                best_global=ap; selected=record
                tmp=out/'codebert_v3.pt.tmp'
                torch.save({'state_dict':model.state_dict(),'format_version':3,'model_name':name,'run_id':out.name,**POOL},tmp)
                tmp.replace(out/'codebert_v3.pt')
            write_json(out/'training_log.json',{'epochs':experiments,'selected':selected})
            if ap>best: best=ap; stale=0
            else: stale+=1
            if stale>=1: break
        del model,opt,scaler
        torch.cuda.empty_cache()
    return CodeBERT(out/'codebert_v3.pt',name),selected


def run(data,out,baseline_only=False,name='microsoft/codebert-base',v2_checkpoint=None):
    random.seed(42); np.random.seed(42)
    # Validate data and split before allocating output directory; never overwrite.
    x,y=load(data,'train'); v,vy=load(data,'val'); t,ty=load(data,'test')
    cut=len(v)//2; vc,cy=v[cut:],vy[cut:]
    if set(vy[:cut])!={0,1} or min(np.bincount(cy,minlength=2))<2: raise ValueError('insufficient validation examples per class')
    out=Path(out); out.mkdir(parents=True,exist_ok=False)
    write_json(out/'run_status.json',{'status':'running','run_id':out.name})
    tf=make_pipeline(TfidfVectorizer(ngram_range=(1,2),min_df=2,max_features=60000,sublinear_tf=True),LogisticRegression(max_iter=500,class_weight='balanced',random_state=42))
    tf.fit(x,y); joblib.dump(tf,out/'tfidf.joblib')
    from xgboost import XGBClassifier
    xgb=XGBClassifier(n_estimators=150,max_depth=4,learning_rate=.05,scale_pos_weight=float((y==0).sum()/(y==1).sum()),random_state=42,n_jobs=2)
    xgb.fit(np.asarray([features(s) for s in x]),y); joblib.dump(xgb,out/'xgboost.joblib')
    models={'tfidf':tf,'xgboost':xgb}; selected=None; skipped={}; device='cpu'
    if not baseline_only:
        models['codebert'],selected=train_codebert(x,y,v[:cut],vy[:cut],out,name); device=models['codebert'].device
        if v2_checkpoint:
            from src.preflight.codebert import CodeBERT
            try: models['codebert_v2']=CodeBERT(v2_checkpoint,name)
            except Exception as exc: skipped['codebert_v2']=f'{type(exc).__name__}: checkpoint unavailable or incompatible'
    c,_=score_models(models,vc); params={}; comparisons={}
    for mode,p in c.items(): params[mode],comparisons[mode]=select_calibration(p,cy)
    # Only now evaluate test. No model/threshold/calibrator choices depend on test.
    test,timing=score_models(models,t,measure=True)
    bindings={k:sha256_file(out/f) for k,f in [('tfidf','tfidf.joblib'),('xgboost','xgboost.joblib'),('codebert','codebert_v3.pt')] if (out/f).is_file()}
    params['_meta']={'format_version':3,'run_id':out.name,'sha256':bindings,'hybrid':'mean_codebert_tfidf','model_name':name}
    report={'available':True,'split':'held-out test','run_id':out.name,'device':device,'counts':{'train':len(x),'validation':len(v),'checkpoint_selection':cut,'calibration':len(vc),'test':len(t)},'models':evaluate_scores(ty,test,params,timing),'selected_checkpoint':selected,'calibration_comparison':comparisons,'skipped':skipped,'latency_protocol':'warm single PR, preprocessing of cleaned diff already done, model scoring only; hybrid sums sequential component times'}
    try: report['git_commit']=subprocess.check_output(['git','rev-parse','HEAD'],text=True,stderr=subprocess.DEVNULL).strip()
    except (OSError,subprocess.CalledProcessError): report['git_commit']=None
    write_json(out/'calibration.json',params); write_json(out/'metrics.json',report)
    write_json(out/'run_status.json',{'status':'complete','run_id':out.name})
    print(json.dumps(report,indent=2),flush=True); return report

if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('--data',required=True); parser.add_argument('--out',required=True); parser.add_argument('--baseline-only',action='store_true'); parser.add_argument('--model-name',default='microsoft/codebert-base'); parser.add_argument('--v2-checkpoint'); a=parser.parse_args(); run(a.data,a.out,a.baseline_only,a.model_name,a.v2_checkpoint)
