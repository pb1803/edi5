"""Evaluate the exact frozen local CodeBERT/TF-IDF model on the predeclared expansion holdout.
No training, threshold tuning, source execution, or raw diff publication.
"""
import argparse,hashlib,json,time
from collections import Counter
from pathlib import Path
import numpy as np
from sklearn.metrics import brier_score_loss
from scripts.mine_ci_expansion import GitHub
from scripts.train_expansion_v2 import assemble
from scripts.evaluate_actual_commits import metrics
from src.preflight.artifacts import load_models,sha256_file
from src.preflight.calibration import calibrate
from src.preflight.codebert import DEFAULT_MODEL
from src.preflight.diffs import clean_diff
from src.preflight.predictor import raw_scores
from src.preflight.github_snapshot import validate_repo,SHA

MODES=('tfidf','codebert','hybrid','xgboost')
EXPECTED_RUN='20261205T115913Z-03d04b40'

def verified_diff(api,row):
    repo=validate_repo(row['repo']);head=row['head_sha'];base=row['merge_base_sha']
    if not SHA.fullmatch(head) or not SHA.fullmatch(base):raise ValueError('Exact commit pair required')
    diff=api.get(f'/repos/{repo}/compare/{base}...{head}',accept='application/vnd.github.diff',limit=300_000)
    if not diff.startswith('diff --git ') or 'GIT binary patch' in diff:raise ValueError('Unsupported diff')
    text=clean_diff(diff)
    if not text.strip() or hashlib.sha256(text.encode()).hexdigest()!=row['diff_sha256']:raise ValueError('Diff hash mismatch')
    return text

def run(new,old,prior,artifacts,out):
    _,_,holdout,skips=assemble(new,old,prior)
    if not holdout:raise ValueError('No predeclared external holdout records')
    root=Path(artifacts);checkpoint=root/'codebert_v3.pt';calfile=root/'calibration.json'
    cb,tf,xgb,params=load_models(str(root),str(checkpoint),str(calfile),DEFAULT_MODEL)
    if cb is None or tf is None or xgb is None or cb.run_id!=EXPECTED_RUN or cb.legacy or any(k not in params for k in MODES):
        raise RuntimeError('Exact V3 model bundle or bound calibration unavailable; no fallback evaluation')
    meta=json.loads(calfile.read_text()).get('_meta',{})
    if meta.get('run_id')!=EXPECTED_RUN or not meta.get('sha256'):raise RuntimeError('Verified model provenance required')
    model_paths={'codebert':checkpoint,'tfidf':root/'tfidf.joblib','xgboost':root/'xgboost.joblib','calibration':calfile}
    hashes={k:sha256_file(p) for k,p in model_paths.items()}
    api=GitHub();records=[];errors=Counter()
    for i,row in enumerate(holdout,1):
        try:
            text=verified_diff(api,row)
            start=time.perf_counter();raw,coverage=raw_scores(text,cb,tf,xgb);elapsed=1000*(time.perf_counter()-start)
            if set(MODES)-set(raw) or coverage is None:raise ValueError('Model output missing')
            scored={k:float(calibrate(raw[k],params[k])) for k in MODES}
            records.append({'repo':row['repo'],'head_sha':row['head_sha'],'domain':row['domain'],'label':row['label'],'diff_sha256':row['diff_sha256'],'scores':scored,'coverage':coverage,'inference_ms':elapsed})
        except RuntimeError:
            errors['rate_limit_or_runtime']+=1;break
        except Exception as exc:
            errors[type(exc).__name__]+=1
        if i%10==0:print('Attempted',i,'of',len(holdout),'common scored rows',len(records),flush=True)
    def summarize(rows):
        y=[r['label'] for r in rows];out={}
        for k in MODES:
            p=[r['scores'][k] for r in rows];cut=params[k]['threshold']
            out[k]=metrics(y,[v>=cut for v in p],p)
            if y:out[k].update(brier=float(brier_score_loss(y,p)),threshold=cut)
        return out
    enough=len(records)>=100 and min(sum(r['label']==0 for r in records),sum(r['label']==1 for r in records))>=15
    report={'status':'completed' if len(records)==len(holdout) and enough else 'partial or insufficient external evidence','model_run':EXPECTED_RUN,'model_sha256':hashes,'expected_holdout_rows':len(holdout),'scored_rows':len(records),'skipped':dict(errors),'deduplication':skips,'device':cb.device,
        'protocol':'Frozen checkpoint and calibration; common exact-hash external holdout, no refitting. Latency measures combined local model scoring; source retrieval excluded. CI failures are not causal labels.',
        'models':summarize(records),'domains':{d:summarize([r for r in records if r['domain']==d]) for d in ('ai','web','web3')},
        'repositories':{repo:summarize([r for r in records if r['repo']==repo]) for repo in sorted({r['repo'] for r in records})},
        'mean_inference_ms':float(np.mean([r['inference_ms'] for r in records])) if records else None,
        'window_limited_rows':sum(r['coverage']['used']<r['coverage']['total'] for r in records)}
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    (out/'metrics.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    (out/'predictions.jsonl').write_text(''.join(json.dumps(r,allow_nan=False)+'\n' for r in records))
    print(json.dumps(report,indent=2,allow_nan=False));return report

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('new','old','prior','artifacts','out'):p.add_argument('--'+name,required=True)
    a=p.parse_args();run(a.new,a.old,a.prior,a.artifacts,a.out)
