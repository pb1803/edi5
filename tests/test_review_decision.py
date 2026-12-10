from src.preflight.review_decision import review_decision

def pred(p=.05,calibrated=True):
    return {'failure_probability':p,'alert_threshold':.12,'probability_calibrated':calibrated,'model_mode':'hybrid'}

def test_decision_distinguishes_static_and_ml():
    r=review_decision(pred(),[{'severity':'high'}],True,1)
    assert r['status']=='BLOCK_RECOMMENDED' and r['ml_alert'] is False
    assert review_decision(pred(.2),[],True,1)['status']=='REVIEW'
    assert review_decision(pred(),[],True,1)['status']=='NO_BLOCKING_EVIDENCE'
    assert review_decision(pred(),[],False,1)['status']=='INCOMPLETE'
    assert review_decision(pred(calibrated=False),[],True,1)['status']=='REVIEW'
    assert review_decision(None,[],True,0)['status']=='NO_SUPPORTED_CHANGES'
