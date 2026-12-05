from scripts.mine_ci_expansion import label_checks

def test_ci_label_exact_head_and_latest():
    sha='a'*40;other='b'*40
    def c(i,name,conclusion,head=sha,status='completed'):
        return {'id':i,'name':name,'conclusion':conclusion,'head_sha':head,'status':status,'app':{'slug':'github-actions'}}
    assert label_checks([c(1,'unit tests','failure'),c(2,'unit tests','success'),c(3,'lint','failure',other),c(4,'PR label check','failure')],sha)[0]==0
    assert label_checks([c(1,'build','failure')],sha)[0]==1
    assert label_checks([c(1,'build','cancelled')],sha)[0] is None
    assert label_checks([c(1,'unit tests',None,status='in_progress')],sha)[0] is None
