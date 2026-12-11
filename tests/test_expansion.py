from scripts.mine_ci_expansion import label_checks

def test_ci_label_exact_head_and_latest():
    sha='a'*40;other='b'*40
    def c(i,name,conclusion,head=sha,status='completed'):
        return {'id':i,'name':name,'conclusion':conclusion,'head_sha':head,'status':status,'app':{'slug':'github-actions'}}
    assert label_checks([c(1,'unit tests','failure'),c(2,'unit tests','success'),c(3,'lint','failure',other),c(4,'PR label check','failure')],sha)[0]==0
    assert label_checks([c(1,'build','failure')],sha)[0]==1
    assert label_checks([c(1,'build','cancelled')],sha)[0] is None
    assert label_checks([c(1,'unit tests',None,status='in_progress')],sha)[0] is None


def test_workflow_labels_require_exact_head_and_ci_event():
    from scripts.mine_ci_expansion import label_workflow_runs
    sha='a'*40
    def r(i,head=sha,event='pull_request',conclusion='success'):
        return {'id':i,'name':'CI tests','head_sha':head,'event':event,'status':'completed','conclusion':conclusion}
    assert label_workflow_runs([r(1),r(2,head='b'*40,conclusion='failure'),r(3,event='schedule',conclusion='failure')],sha)[0]==0
    assert label_workflow_runs([r(1,conclusion='failure')],sha)[0]==1
    assert label_workflow_runs([r(1,conclusion='cancelled')],sha)[0] is None


def test_preflight_predictions_are_not_ground_truth():
    sha='a'*40
    def check(i,name,outcome):
        return {'id':i,'name':name,'conclusion':outcome,'head_sha':sha,'status':'completed','app':{'slug':'github-actions'}}
    assert label_checks([check(1,'Preflight CI Risk Analysis','failure'),check(2,'unit tests','success')],sha)[0]==0
    assert label_checks([check(1,'Preflight CI Risk Analysis','failure')],sha)[0] is None
