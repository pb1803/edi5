"""Export trusted locally trained benchmark artifacts to portable numeric data."""
import argparse,base64,gzip,hashlib,json,textwrap
from pathlib import Path
import joblib,numpy as np
from src.preflight.benchmark_models import Forest
from scripts.benchmark_trees import load


def run(run_dir,data,docs):
    run_dir=Path(run_dir);docs=Path(docs);out=docs/'tree-artifacts';out.mkdir(parents=True,exist_ok=True)
    report=json.loads((run_dir/'tree-benchmark.json').read_text());x,_,_,_=load(data,'test')
    rf=joblib.load(run_dir/'random_forest.joblib');trees=[]
    for est in rf.estimators_:
        t=est.tree_;nodes=[]
        for i in range(t.node_count):
            v=t.value[i,0];nodes.append([int(t.feature[i]),float(t.threshold[i]),int(t.children_left[i]),int(t.children_right[i]),float(v[1]/sum(v))])
        trees.append(nodes)
    delta=float(np.max(abs(rf.predict_proba(x)-Forest(trees).predict_proba(x))));assert delta<1e-10
    xgb=joblib.load(run_dir/'xgboost.joblib');data_x=bytes(xgb.get_booster().save_raw(raw_format='ubj'))
    from xgboost import XGBClassifier
    copy=XGBClassifier(n_jobs=2);copy.load_model(bytearray(data_x));delta_x=float(np.max(abs(xgb.predict_proba(x)-copy.predict_proba(x))));assert delta_x<1e-7
    for name,raw,d in [('random_forest',json.dumps(trees,separators=(',',':')).encode(),delta),('xgboost',data_x,delta_x)]:
        compressed=gzip.compress(raw,mtime=0);(out/(name+'.b64')).write_text('\n'.join(textwrap.wrap(base64.b64encode(compressed).decode(),4096))+'\n');report['models'][name]['portable_sha256']=hashlib.sha256(compressed).hexdigest();report['models'][name]['portable_parity_max_delta']=d;report['models'][name]['portable_bytes']=len(compressed)
    (docs/'tree-benchmark.json').write_text(json.dumps(report,indent=2,allow_nan=False));return report

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',required=True);p.add_argument('--data',required=True);p.add_argument('--docs',default='docs');a=p.parse_args();r=run(a.run,a.data,a.docs);print({k:(v['portable_bytes'],v['portable_parity_max_delta']) for k,v in r['models'].items()})
