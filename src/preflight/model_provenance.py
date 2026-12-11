"""Artifact provenance for the primary serving prediction."""
from pathlib import Path
from functools import lru_cache
from .artifacts import paths_from_env,sha256_file

@lru_cache(maxsize=8)
def provenance(root,checkpoint,calibration,mode):
    root=Path(root);files={}
    for kind in (('codebert','tfidf') if mode=='hybrid' else (mode,)):
        if kind=='codebert':path=Path(checkpoint)
        elif kind=='tfidf':path=next((root/n for n in ('tfidf.joblib','tfidf_portable.npz') if (root/n).is_file()),None)
        elif kind=='xgboost':path=next((root/n for n in ('xgboost.joblib','xgboost.json') if (root/n).is_file()),None)
        else:path=None
        if path is not None:
            try:files[kind]=sha256_file(path)
            except OSError:pass
    try:files['calibration']=sha256_file(calibration)
    except OSError:pass
    return {'mode':mode,'sha256':files,'scope':'Configured immutable serving artifacts; restart after changing model files.'}

def current_provenance(mode):
    root,checkpoint,calibration,_=paths_from_env()
    return provenance(root,checkpoint,calibration,mode)
