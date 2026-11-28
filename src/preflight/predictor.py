import logging
import math
from .artifacts import load_models, paths_from_env
from .calibration import calibrate
from .diffs import clean_diff, features
from .static import analyze, static_score
from .assistant import explain

log=logging.getLogger(__name__)


def raw_scores(text, cb=None, tf=None, xgb=None):
    """Shared ML score functions; input is already cleaned."""
    scores={}; coverage=None
    if not text.strip(): return scores,coverage
    for mode,model in [('codebert',cb),('tfidf',tf),('xgboost',xgb)]:
        if model is None: continue
        try:
            if mode=='codebert':
                p,used,total=model.score(text)
                coverage={'used':used,'total':total,'legacy':model.legacy}
            else: p=float(model.predict_proba([text] if mode=='tfidf' else [features(text)])[0,1])
            if not math.isfinite(p) or not 0<=p<=1: raise ValueError('invalid model output')
            scores[mode]=p
        except Exception as exc: log.warning('%s prediction failed: %s',mode,type(exc).__name__)
    if 'codebert' in scores and 'tfidf' in scores: scores['hybrid']=(scores['codebert']+scores['tfidf'])/2
    return scores,coverage


def predict(diff, files=()):
    cb,tf,xgb,params=load_models(*paths_from_env())
    text=clean_diff(diff); findings=analyze(diff,files); s=static_score(findings)
    scores,coverage=raw_scores(text,cb,tf,xgb)
    mode=next((k for k in ('hybrid','codebert','tfidf','xgboost') if k in scores),'heuristic')
    raw=scores.get(mode,min(.45,.05+len(diff)/100000)); calibrated=False; method=None; threshold=.3
    if mode in params:
        p=params[mode]
        try:
            raw=calibrate(raw,p); method=p.get('method','platt'); calibrated=method!='identity'; threshold=p['threshold']
        except (ValueError,KeyError,TypeError): log.warning('Invalid calibration parameters; using raw score')
    risk_score=max(raw,s)
    risk='High' if risk_score>=.65 else 'Medium' if risk_score>=min(.3,threshold) else 'Low'
    return {'failure_probability':round(raw if mode!='heuristic' else risk_score,5),'probability_calibrated':calibrated,'calibration_method':method,'risk_level':risk,'risk_score':round(risk_score,5),'alert_threshold':threshold,'model_mode':mode,'coverage':coverage,'breakdown':{'codebert':scores.get('codebert'),'tfidf_baseline':scores.get('tfidf'),'xgboost':scores.get('xgboost'),'static_analysis':s},'errors':[{k:v for k,v in f.items() if k!='fix'} for f in findings],'root_cause':explain(findings,risk),'suggested_fixes':[{'file':f['file'],'line':f['line'],'rule':f['rule'],'message':f['fix']} for f in findings]}
