"""Advisory commit decision: distinguish ML alerts, findings and unknown coverage."""
import math

def review_decision(prediction, findings, complete, changed_count):
    high=sum(f.get('severity')=='high' for f in findings)
    medium=sum(f.get('severity')=='medium' for f in findings)
    p=prediction or {}
    score,threshold=p.get('failure_probability'),p.get('alert_threshold')
    calibrated=bool(p.get('probability_calibrated')) and p.get('model_mode') not in (None,'heuristic')
    valid=calibrated and isinstance(score,(int,float)) and isinstance(threshold,(int,float)) and math.isfinite(score) and math.isfinite(threshold) and 0<=score<=1 and 0<=threshold<=1
    alert=score>=threshold if valid else None
    reasons=[]
    if high:reasons.append(f'{high} newly introduced high-severity findings')
    if medium:reasons.append(f'{medium} newly introduced medium-severity findings')
    if not complete:reasons.append('Supported-file scan is incomplete')
    if alert:reasons.append('Calibrated ML score meets its validation-selected alert threshold')
    if not valid and changed_count:reasons.append('Calibrated ML estimate unavailable')
    if high:status='BLOCK_RECOMMENDED'
    elif not complete:status='INCOMPLETE'
    elif alert or medium or (changed_count and not valid):status='REVIEW'
    elif not changed_count:status='NO_SUPPORTED_CHANGES'
    else:status='NO_BLOCKING_EVIDENCE'
    return {'status':status,'ml_alert':alert,'high_findings':high,'medium_findings':medium,'reasons':reasons,'scope_complete':bool(complete),'disclaimer':'Advisory only: no blocking evidence does not guarantee CI success. Run project tests and CI.'}
