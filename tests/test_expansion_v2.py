import numpy as np
from scripts.train_expansion_v2 import operating_points,CONFIG

def test_fpr_budget_uses_development_scores_only():
    y=np.array([0,0,0,0,0,1,1,1])
    p=np.array([.1,.2,.3,.4,.8,.5,.6,.9])
    r=operating_points(y,p,.2)['fpr_budget']
    assert r['false_positive_rate']<=.2 and r['recall']==1
    assert r['threshold']==.5

def test_no_alert_is_valid_when_no_feasible_positive():
    r=operating_points([0,1],[.9,.1],0)['fpr_budget']
    assert r['recall']==0 and r['false_positive_rate']==0

def test_predeclared_sources_disjoint():
    rows=CONFIG['sources']
    assert len({r['repo'].lower() for r in rows})==len(rows)
    assert {r['domain'] for r in rows if r['split']=='holdout'}=={'ai','web','web3'}
