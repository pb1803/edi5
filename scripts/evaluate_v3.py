"""Replay trusted artifacts against held-out data, without fitting any parameters."""
import argparse
import json
from src.preflight.artifacts import load_models,paths_from_env
from src.preflight.evaluation import score_models,evaluate_scores
from scripts.train_v3 import load


def evaluate(data):
    cb,tf,xgb,params=load_models(*paths_from_env())
    models={k:m for k,m in [('codebert',cb),('tfidf',tf),('xgboost',xgb)] if m is not None}
    if not models: raise RuntimeError('No trusted model artifacts loaded; check paths.')
    x,y=load(data,'test'); scores,timing=score_models(models,x,measure=True)
    return {'split':'held-out test','counts':{'test':len(x)},'models':evaluate_scores(y,scores,params,timing)}

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--data',required=True); a=p.parse_args(); print(json.dumps(evaluate(a.data),indent=2,allow_nan=False))
