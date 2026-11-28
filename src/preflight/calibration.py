"""Shared probability transforms and validation-only calibration selection."""
import math


def sigmoid(x):
    x=float(x)
    if not math.isfinite(x): raise ValueError('nonfinite logit')
    return 1 / (1 + math.exp(-max(-60, min(60, x))))


def logit(p):
    p=float(p)
    if not math.isfinite(p) or not 0 <= p <= 1: raise ValueError('invalid probability')
    p = max(1e-6, min(1-1e-6, p))
    return math.log(p/(1-p))


def calibrate(p, params):
    z=logit(p)
    method=params.get('method','platt') # backward compatible
    if method=='identity': return float(p)
    if method=='temperature':
        temp=float(params['temperature'])
        if not math.isfinite(temp) or temp<=0: raise ValueError('invalid temperature')
        return sigmoid(z/temp)
    if method=='platt':
        a,b=float(params['a']),float(params['b'])
        if not math.isfinite(a) or not math.isfinite(b): raise ValueError('invalid coefficients')
        return sigmoid(a*z+b)
    raise ValueError('unknown calibration method')


def fit_platt(scores, labels):
    from sklearn.linear_model import LogisticRegression
    model = LogisticRegression().fit([[logit(p)] for p in scores], labels)
    return {'method':'platt','a':float(model.coef_[0,0]),'b':float(model.intercept_[0])}


def fit_temperature(scores, labels):
    from scipy.optimize import minimize_scalar
    import numpy as np
    z=np.array([logit(p) for p in scores]); y=np.asarray(labels)
    def objective(log_t):
        v=z/np.exp(log_t)
        return float(np.mean(np.logaddexp(0,v)-y*v))
    fit=minimize_scalar(objective,bounds=(-4,4),method='bounded')
    if not fit.success: raise ValueError('temperature fit failed')
    return {'method':'temperature','temperature':float(np.exp(fit.x))}


def select_calibration(scores, labels, seed=42):
    """Choose method by stratified OOF Brier, choose F1 cutoff on OOF only,
    then refit selected method on entire calibration block. No test access.
    """
    import numpy as np
    from sklearn.model_selection import StratifiedKFold
    from sklearn.metrics import brier_score_loss, f1_score
    x=np.asarray(scores,dtype=float); y=np.asarray(labels,dtype=int)
    if len(x)!=len(y) or set(y)!={0,1}: raise ValueError('need both classes')
    folds=min(3,int(np.bincount(y).min()))
    if folds<2: raise ValueError('need at least two examples per class for calibration CV')
    methods={'identity':lambda x,y:{'method':'identity'},'temperature':fit_temperature,'platt':fit_platt}
    split=list(StratifiedKFold(n_splits=folds,shuffle=True,random_state=seed).split(x,y))
    predictions={}; comparison={}
    for name,fit in methods.items():
        oof=np.zeros(len(y))
        for a,b in split:
            params=fit(x[a],y[a]); oof[b]=[calibrate(p,params) for p in x[b]]
        predictions[name]=oof
        comparison[name]={'oof_brier':float(brier_score_loss(y,oof))}
    method=min(methods,key=lambda m:comparison[m]['oof_brier'])
    oof=predictions[method]
    threshold=float(max(np.unique(oof),key=lambda t:(f1_score(y,oof>=t,zero_division=0),t)))
    params=methods[method](x,y)
    params['threshold']=threshold
    return params,{'selected':method,'folds':folds,'candidates':comparison,'oof_f1':float(f1_score(y,oof>=threshold,zero_division=0))}
