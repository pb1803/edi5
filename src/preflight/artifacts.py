"""Resolve operator paths and validate paired artifacts. Never modify artifacts."""
import hashlib
import json
import logging
import os
from pathlib import Path
from functools import lru_cache
from .calibration import calibrate
from .codebert import DEFAULT_MODEL

log=logging.getLogger(__name__)


def paths_from_env():
    explicit=os.getenv('PREFLIGHT_CKPT_PATH')
    root=Path(os.getenv('PREFLIGHT_ARTIFACT_DIR') or (Path(explicit).parent if explicit else 'models/v3'))
    return (str(root),explicit or str(root/'codebert_v3.pt'),os.getenv('PREFLIGHT_CALIBRATION_PATH') or str(root/'calibration.json'),os.getenv('PREFLIGHT_MODEL_NAME',DEFAULT_MODEL))


def sha256_file(path):
    h=hashlib.sha256()
    with open(path,'rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''): h.update(block)
    return h.hexdigest()


def valid_params(raw, mode):
    params=raw.get(mode)
    if not isinstance(params,dict): return None
    try:
        calibrate(.5,params)
        threshold=float(params.get('threshold',.3))
        if not 0<=threshold<=1: raise ValueError('invalid cutoff')
        return {**params,'threshold':threshold}
    except (KeyError,TypeError,ValueError,OverflowError):
        return None


@lru_cache(maxsize=4)
def load_models(root, checkpoint, calibration, name):
    root=Path(root); cb=tf=xgb=None; params={}; meta={}
    try:
        data=json.loads(Path(calibration).read_text(encoding='utf-8'))
        if isinstance(data,dict): params=data; meta=data.get('_meta',{})
        if not isinstance(meta,dict): params={}; meta={}
    except (OSError,ValueError): pass
    model_paths={'codebert':Path(checkpoint),'tfidf':root/'tfidf.joblib','xgboost':root/'xgboost.joblib'}
    if not model_paths['tfidf'].is_file() and (root/'tfidf_portable.npz').is_file(): model_paths['tfidf']=root/'tfidf_portable.npz'
    if not model_paths['xgboost'].is_file() and (root/'xgboost.json').is_file(): model_paths['xgboost']=root/'xgboost.json'
    if model_paths['codebert'].is_file():
        try:
            from .codebert import CodeBERT
            cb=CodeBERT(checkpoint,name)
        except Exception as exc: log.warning('CodeBERT unavailable: %s',type(exc).__name__)
    import joblib
    for mode in ('tfidf','xgboost'):
        if model_paths[mode].is_file():
            try:
                if model_paths[mode].suffix=='.npz':
                    from .portable_tfidf import PortableTfidf
                    obj=PortableTfidf(model_paths[mode])
                elif model_paths[mode].suffix=='.json':
                    from xgboost import XGBClassifier
                    obj=XGBClassifier(); obj.load_model(model_paths[mode])
                else: obj=joblib.load(model_paths[mode]) # trusted artifacts only
                if mode=='tfidf': tf=obj
                else: xgb=obj
            except Exception as exc: log.warning('%s unavailable: %s',mode,type(exc).__name__)
    # Old flat calibration files remain usable for the original artifacts. New files
    # include exact SHA-256 bindings; missing or mismatched inputs disable calibration.
    bindings=meta.get('sha256')
    def matches(mode):
        if not meta: return True
        if not isinstance(bindings,dict) or not isinstance(bindings.get(mode),str): return False
        try: return sha256_file(model_paths[mode])==bindings[mode]
        except OSError: return False
    good={k:matches(k) for k,m in [('codebert',cb),('tfidf',tf),('xgboost',xgb)] if m is not None}
    if cb is not None and (cb.legacy or (meta and cb.run_id!=meta.get('run_id'))): good['codebert']=False
    result={}
    for mode,ok in good.items():
        if ok and (p:=valid_params(params,mode)) is not None: result[mode]=p
    if good.get('codebert') and good.get('tfidf') and (not meta or meta.get('hybrid')=='mean_codebert_tfidf'):
        if (p:=valid_params(params,'hybrid')) is not None: result['hybrid']=p
    return cb,tf,xgb,result
