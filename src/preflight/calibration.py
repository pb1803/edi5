import math


def sigmoid(x):
    return 1 / (1 + math.exp(-max(-60, min(60, float(x)))))


def logit(p):
    p = max(1e-6, min(1-1e-6, float(p)))
    return math.log(p/(1-p))


def calibrate(p, params):
    return sigmoid(params['a'] * logit(p) + params['b'])


def fit_platt(scores, labels):
    from sklearn.linear_model import LogisticRegression
    model = LogisticRegression().fit([[logit(p)] for p in scores], labels)
    return {'a': float(model.coef_[0,0]), 'b': float(model.intercept_[0])}
