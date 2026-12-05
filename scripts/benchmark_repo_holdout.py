"""Exploratory repository-disjoint benchmark; no test-based selection."""
import argparse, hashlib, json, time
from pathlib import Path
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import average_precision_score, roc_auc_score, precision_score, recall_score, f1_score, brier_score_loss, confusion_matrix
from sklearn.pipeline import make_pipeline
from xgboost import XGBClassifier
from src.preflight.diffs import clean_diff, features
from scripts.benchmark_trees import logits
SEED='preflight-repo-holdout-20261205:'

def run(data,out):
    rows=[];seen=set();digests=set()
    for split in ('train','val','test'):
        p=Path(data)/f'{split}_model.jsonl'
        if not p.exists():p=Path(str(p)+'.bin')
        for line in p.open(encoding='utf-8'):
            r=json.loads(line);d=clean_diff(r['diff_text']);key=(r['repo'],r['pr_number']);digest=hashlib.sha256(d.encode()).hexdigest()
            if not d.strip() or key in seen or digest in digests:continue
            seen.add(key);digests.add(digest);rows.append((r,d))
    repos=sorted({r['repo'] for r,d in rows},key=lambda n:hashlib.sha256((SEED+n).encode()).hexdigest())
    if len(repos)<6:raise ValueError('need at least six repositories')
    groups={'test':repos[:2],'val':repos[2:4],'train':repos[4:]}
    def pack(names):
        arr=sorted([(r,d) for r,d in rows if r['repo'] in names],key=lambda q:q[0]['created_at']);return ([d[:10_000]+d[-10_000:] if len(d)>20_000 else d for r,d in arr],np.asarray([features(d) for r,d in arr]),np.asarray([r['label'] for r,d in arr]))
    train,val,test=(pack(groups[k]) for k in ('train','val','test'))
    a=len(val[2])//3;b=2*a
    for y in (train[2],val[2][:a],val[2][a:b],val[2][b:],test[2]):
        if len(np.unique(y))!=2:raise ValueError('each split/block must contain both classes')
    report={'protocol':'Exploratory whole-repository holdout: fixed SHA-256 repository ordering, no overlapping repositories or exact PR/diff duplicates; fixed model configurations; validation first third selects ensemble weights, second third fits calibration, last third selects F1 threshold; test only for evaluation. Existing original dataset was previously examined; this is not a new external dataset. Positive-slope Platt required; negative slope rejected.', 'seed':SEED,'repositories':groups,'counts':{k:{'rows':int(len(z[2])),'failures':int(sum(z[2]))} for k,z in zip(('train','val','test'),(train,val,test))},'models':{}}
    specs={
       'tfidf_word':(make_pipeline(TfidfVectorizer(ngram_range=(1,2),max_features=20000,min_df=2,sublinear_tf=True),LogisticRegression(class_weight='balanced',solver='liblinear',max_iter=200,random_state=42)),0),
       'tfidf_char':(make_pipeline(TfidfVectorizer(analyzer='char',ngram_range=(3,5),max_features=20000,min_df=2,sublinear_tf=True),LogisticRegression(class_weight='balanced',solver='liblinear',max_iter=200,random_state=42)),0),
       'random_forest':(RandomForestClassifier(n_estimators=250,max_depth=6,class_weight='balanced',random_state=42,n_jobs=2),1),
       'xgboost':(XGBClassifier(n_estimators=250,max_depth=6,learning_rate=.05,scale_pos_weight=float(sum(train[2]==0)/sum(train[2]==1)),random_state=42,n_jobs=2),1)}
    vpred={};tpred={};fit={}
    for name,(model,i) in specs.items():
        start=time.perf_counter();model.fit(train[i],train[2]);fit[name]=time.perf_counter()-start
        vpred[name]=model.predict_proba(val[i])[:,1];tpred[name]=model.predict_proba(test[i])[:,1]
        print(name,'fit',round(fit[name],2),'selection AP',round(average_precision_score(val[2][:a],vpred[name][:a]),4),flush=True)
    text_v=(vpred['tfidf_word']+vpred['tfidf_char'])/2;text_t=(tpred['tfidf_word']+tpred['tfidf_char'])/2
    tree_v=(vpred['random_forest']+vpred['xgboost'])/2;tree_t=(tpred['random_forest']+tpred['xgboost'])/2
    weights=(.25,.5,.75,1.0);trials=[{'text_weight':w,'validation_ap':float(average_precision_score(val[2][:a],(w*text_v+(1-w)*tree_v)[:a]))} for w in weights]
    w=max(trials,key=lambda x:x['validation_ap'])['text_weight'];report['hybrid_selection']=trials;report['hybrid_text_weight']=w
    vpred['hybrid_cpu']=w*text_v+(1-w)*tree_v;tpred['hybrid_cpu']=w*text_t+(1-w)*tree_t;fit['hybrid_cpu']=sum(fit.values())
    for name,raw in tpred.items():
        vv=vpred[name];cal=LogisticRegression().fit(logits(vv[a:b]),val[2][a:b]);slope=float(cal.coef_[0,0]);intercept=float(cal.intercept_[0]);ok=slope>0
        transform=lambda p:cal.predict_proba(logits(p))[:,1] if ok else p
        q=transform(vv[b:]);threshold=float(max(np.unique(q),key=lambda t:(f1_score(val[2][b:],q>=t,zero_division=0),t)));p=transform(raw);y=test[2];pred=p>=threshold
        report['models'][name]={'raw_roc_auc':float(roc_auc_score(y,raw)),'raw_average_precision':float(average_precision_score(y,raw)),'roc_auc':float(roc_auc_score(y,p)),'average_precision':float(average_precision_score(y,p)),'precision':float(precision_score(y,pred,zero_division=0)),'recall':float(recall_score(y,pred,zero_division=0)),'f1':float(f1_score(y,pred,zero_division=0)),'brier':float(brier_score_loss(y,p)),'confusion_matrix':confusion_matrix(y,pred,labels=[0,1]).tolist(),'calibration':{'applied':ok,'a':slope,'b':intercept,'threshold':threshold},'fit_seconds':fit[name]}
    out=Path(out);out.mkdir(parents=True,exist_ok=False);(out/'repository-holdout.json').write_text(json.dumps(report,indent=2,allow_nan=False));return report

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--data',required=True);p.add_argument('--out',required=True);a=p.parse_args();run(a.data,a.out)
