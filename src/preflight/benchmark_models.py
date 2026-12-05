"""Read the numeric, non-pickle benchmark artifacts; these are research comparators."""
import base64,gzip,hashlib,json,math
from pathlib import Path
from functools import lru_cache
import numpy as np
from .diffs import clean_diff,features

class Forest:
    def __init__(self,trees):self.trees=trees
    def predict_proba(self,x):
        scores=[]
        for row in np.asarray(x,dtype=np.float32):
            p=0.
            for tree in self.trees:
                i=0
                while tree[i][0]>=0:
                    f,threshold,left,right=tree[i][:4];i=left if row[f]<=threshold else right
                p+=tree[i][4]
            p/=len(self.trees);scores.append([1-p,p])
        return np.asarray(scores)

@lru_cache(maxsize=1)
def load_benchmark(root):
    root=Path(root);report=json.loads((root/'tree-benchmark.json').read_text());models={}
    for name in ('random_forest','xgboost'):
        raw=base64.b64decode((root/'tree-artifacts'/f'{name}.b64').read_text().replace('\n',''),validate=True)
        if hashlib.sha256(raw).hexdigest()!=report['models'][name]['portable_sha256']:raise ValueError('benchmark artifact hash mismatch')
        data=gzip.decompress(raw)
        if name=='random_forest':models[name]=Forest(json.loads(data))
        else:
            from xgboost import XGBClassifier
            model=XGBClassifier(n_jobs=2);model.load_model(bytearray(data));models[name]=model
    return report,models


def scores(diff,root):
    from .calibration import calibrate
    report,models=load_benchmark(str(root));row=features(clean_diff(diff));out={}
    try: followup=json.loads((Path(root)/'research/monotonic-calibration.json').read_text())['models']
    except (OSError,ValueError,KeyError): followup={}
    for name,model in models.items():
        p=float(model.predict_proba([row])[0,1]);cal=report['models'][name]['calibration'];adjusted=calibrate(p,cal)
        out[name]={'raw':p,'calibrated':adjusted,'threshold':cal['threshold'],'alert':adjusted>=cal['threshold'],'negative_calibration_slope':cal['a']<0}
        if name in followup:
            m=followup[name]['calibration'];q=calibrate(p,m)
            out[name]['monotonic']={'calibrated':q,'threshold':m['threshold'],'alert':q>=m['threshold'],'slope':m['a']}
    return {'features':dict(zip(report['features'],row)),'models':out,'scope':'Legacy diff-only benchmark comparators; not the production model. Weak held-out discrimination; not a safety guarantee.'}
