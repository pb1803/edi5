import json
from scripts.train_domain_candidate import collect,run

def test_insufficient_data_never_trains(tmp_path):
    (tmp_path/'prior').mkdir();(tmp_path/'new').mkdir()
    r=run(tmp_path/'new',tmp_path/'prior',tmp_path/'out')
    assert r['status']=='insufficient evidence' and not r['models']
    assert (tmp_path/'out'/'metrics.json').exists()

def test_predeclared_holdout_validation(tmp_path):
    import pytest
    (tmp_path/'new').mkdir();(tmp_path/'prior').mkdir()
    row={'repo':'agno-agi/agno','head_sha':'a'*40,'label':0,'domain':'ai','split':'development','features':[0]*7,'diff_sha256':'d'}
    (tmp_path/'new'/'vectors.jsonl').write_text(json.dumps(row)+'\n')
    with pytest.raises(ValueError,match='split mismatch'):collect(tmp_path/'new',tmp_path/'prior')


def test_metrics_accept_numpy_arrays_and_serialize():
    import numpy as np
    from scripts.evaluate_actual_commits import metrics
    y=np.array([0,0,1,1],dtype=np.int64)
    p=np.array([False,True,True,False])
    scores=np.array([.1,.7,.9,.3])
    result=metrics(y,p,scores)
    assert result['confusion_matrix']==[[1,1],[1,1]]
    assert result['failures']==2 and result['recall']==.5
    assert result==metrics(y.tolist(),p.tolist(),scores.tolist())
    assert json.loads(json.dumps(result,allow_nan=False))==result
    assert metrics(np.array([],dtype=int),np.array([],dtype=bool))=={'n':0}
