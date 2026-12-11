"""Evaluate frozen serving models against new exact-head public CI outcomes.
No training, threshold tuning, source execution or publication of raw diffs.
"""
import argparse,json,os,time
from pathlib import Path
from collections import Counter,defaultdict
from sklearn.metrics import confusion_matrix,precision_score,recall_score,f1_score,accuracy_score,roc_auc_score,average_precision_score
from src.preflight.predictor import predict
from src.preflight.github_snapshot import fetch_pair
from src.preflight.repository import compare
from src.preflight.security_review import compare_security
from src.preflight.benchmark_models import scores
from src.preflight.diffs import clean_diff

def metrics(y,p,prob=None):
    if len(y)==0:return {'n':0}
    tn,fp,fn,tp=confusion_matrix(y,p,labels=[0,1]).ravel()
    out={'n':len(y),'failures':int(sum(y)),'confusion_matrix':[[int(tn),int(fp)],[int(fn),int(tp)]],'accuracy':accuracy_score(y,p),'precision':precision_score(y,p,zero_division=0),'recall':recall_score(y,p,zero_division=0),'f1':f1_score(y,p,zero_division=0),'false_positive_rate':float(fp/(fp+tn)) if fp+tn else None}
    if prob is not None and len(set(y))==2:out.update(roc_auc=roc_auc_score(y,prob),average_precision=average_precision_score(y,prob))
    return out

def run(records,out,include_snapshots=True):
    rows=[];errors=Counter()
    for line in Path(records).read_text().splitlines():
        r=json.loads(line);diff=r['diff_text'];start=time.monotonic()
        if not clean_diff(diff).strip():errors['empty_clean_diff']+=1;continue
        pred=predict(diff,[])
        if pred['model_mode']=='heuristic' or not pred['probability_calibrated']:errors['model_unavailable']+=1;continue
        p=pred['failure_probability'];threshold=pred['alert_threshold']
        tree=scores(diff,Path(__file__).resolve().parents[1]/'docs')
        row={'repo':r['repo'],'diff_sha256':__import__('hashlib').sha256(diff.encode()).hexdigest(),'pr':r['pr_number'],'head_sha':r['head_sha'],'base_sha':r['merge_base_sha'],'label':r['label'],'label_source':r['label_source'],'checks':r['checks'],'model':pred['model_mode'],'probability':p,'threshold':threshold,'ml_alert':p>=threshold,'diff_high':any(f['severity']=='high' for f in pred['errors']),'comparators':{name:{'raw':m['raw'],'score':m.get('monotonic',m)['calibrated'],'alert':m.get('monotonic',m)['alert']} for name,m in tree['models'].items()},'snapshot_complete':False}
        try:
            if not include_snapshots:raise ValueError('snapshot evaluation not requested')
            _,_,_,a,b=fetch_pair(r['repo'],r['head_sha'],r['merge_base_sha'],exact_verified=True)
            result=compare(a,b);security=compare_security(a,b)
            row.update(snapshot_complete=result['coverage']['complete_supported_scope'],coverage=result['coverage'],changed=result['changed_count'],impacted=result['impacted_count'],rules=dict(Counter(f['rule'] for f in result['introduced']+security['introduced'])),static_alert=any(f['severity']=='high' for f in result['introduced']+security['introduced']))
        except Exception as exc:row['snapshot_error']=type(exc).__name__
        row['elapsed_ms']=round(1000*(time.monotonic()-start),1);rows.append(row)
    def summarize(rs):
        y=[r['label'] for r in rs];complete=[r for r in rs if r['snapshot_complete']];cy=[r['label'] for r in complete]
        return {'all':metrics(y,[r['ml_alert'] for r in rs],[r['probability'] for r in rs]),'random_forest':metrics(y,[r['comparators']['random_forest']['alert'] for r in rs],[r['comparators']['random_forest']['score'] for r in rs]),'xgboost':metrics(y,[r['comparators']['xgboost']['alert'] for r in rs],[r['comparators']['xgboost']['score'] for r in rs]),'diff_static':metrics(y,[r['diff_high'] for r in rs]),'complete_snapshot':{'static':metrics(cy,[r['static_alert'] for r in complete]),'ml':metrics(cy,[r['ml_alert'] for r in complete],[r['probability'] for r in complete]),'combined':metrics(cy,[r['ml_alert'] or r['static_alert'] for r in complete])},'snapshot_failures_or_partial':len(rs)-len(complete)}
    report={'snapshot_evaluation_requested':include_snapshots,'protocol':'Frozen CPU production predictor and RF/XGB comparators; natural recent closed PR sample from repositories excluded from original and context training; exact-head CI outcomes, not necessarily code-caused failures. No refitting. Static high severity evaluated as alert, not proven root cause. Separate complete-snapshot subset. No raw source published.','skips':dict(errors),'overall':summarize(rows),'repositories':{repo:summarize([r for r in rows if r['repo']==repo]) for repo in sorted({r['repo'] for r in rows})},'records':rows}
    out=Path(out);out.mkdir(parents=True,exist_ok=True);(out/'actual-commit-evaluation.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    print(json.dumps({k:v for k,v in report.items() if k!='records'},indent=2));return report

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--records',required=True);p.add_argument('--out',required=True);p.add_argument('--diff-only-evaluation',action='store_true');a=p.parse_args();run(a.records,a.out,not a.diff_only_evaluation)
