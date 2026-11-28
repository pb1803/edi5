import json
import logging
import os
from functools import lru_cache
from pathlib import Path
from .calibration import calibrate
from .diffs import clean_diff
from .static import analyze, static_score
from .assistant import explain

log = logging.getLogger(__name__)

@lru_cache(maxsize=4)
def load_models(ckpt, name, artifacts):
    cb = tf = None
    if ckpt and Path(ckpt).is_file():
        try:
            from .codebert import CodeBERT
            cb = CodeBERT(ckpt,name)
        except Exception as exc: log.warning('CodeBERT unavailable: %s', type(exc).__name__)
    root = Path(artifacts)
    if (root/'tfidf.joblib').is_file():
        try:
            import joblib
            # Trusted operator-provided artifacts only; joblib uses pickle.
            tf = joblib.load(root/'tfidf.joblib')
        except Exception as exc: log.warning('TF-IDF unavailable: %s',type(exc).__name__)
    try: params = json.loads((root/'calibration.json').read_text())
    except (OSError, ValueError): params = {}
    return cb, tf, params


def predict(diff, files=()):
    root = os.getenv('PREFLIGHT_ARTIFACT_DIR','models/v3')
    ckpt = os.getenv('PREFLIGHT_CKPT_PATH', str(Path(root)/'codebert_v3.pt'))
    cb, tf, params = load_models(ckpt, os.getenv('PREFLIGHT_MODEL_NAME','microsoft/codebert-base'), root)
    text = clean_diff(diff)
    findings = analyze(diff,files)
    s = static_score(findings)
    c = t = None
    coverage = None
    if text.strip() and cb:
        try:
            c, used,total = cb.score(text)
            coverage = {'used':used,'total':total,'legacy':cb.legacy}
        except Exception as exc: log.warning('CodeBERT prediction failed: %s', type(exc).__name__)
    if text.strip() and tf:
        try: t = float(tf.predict_proba([text])[0,1])
        except Exception as exc: log.warning('TF-IDF prediction failed: %s', type(exc).__name__)
    mode = 'heuristic'; calibrated = False
    if c is not None and t is not None:
        raw = (c+t)/2; mode = 'hybrid'
    elif c is not None: raw = c; mode = 'codebert'
    elif t is not None: raw = t; mode = 'tfidf'
    else: raw = min(.45,.05+len(diff)/100000)
    # V3 calibration only matches the v3 checkpoint; don't apply it to legacy V1/V2.
    if mode in params and (c is None or not cb.legacy):
        try: raw = calibrate(raw,params[mode]); calibrated = True
        except (ValueError,KeyError,TypeError): log.warning('Invalid calibration parameters; using raw score')
    # Keep static severity separate from the statistical probability.
    risk_score = max(raw,s)
    threshold = params.get(mode,{}).get('threshold',.3) if calibrated else .3
    risk = 'High' if risk_score >= .65 else 'Medium' if risk_score >= min(.3,threshold) else 'Low'
    return {'failure_probability':round(raw if mode!='heuristic' else risk_score,5), 'probability_calibrated':calibrated, 'risk_level':risk,'risk_score':round(risk_score,5),'alert_threshold':threshold,'model_mode':mode,'coverage':coverage,'breakdown':{'codebert':c,'tfidf_baseline':t,'static_analysis':s},'errors':[{k:v for k,v in f.items() if k!='fix'} for f in findings],'root_cause':explain(findings,risk),'suggested_fixes':[{'file':f['file'],'line':f['line'],'rule':f['rule'],'message':f['fix']} for f in findings]}
