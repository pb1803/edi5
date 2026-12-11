from src.preflight.repository import snapshot,compare
from src.preflight.security_review import compare_security
from src.preflight.developer_review import explain_commit,diff_rows
from src.preflight.review_decision import review_decision

def test_assistant_uses_actual_static_evidence():
    a=snapshot([('a.py','def run():\n return 1'),('b.py','from a import run')])
    b=snapshot([('a.py','def execute():\n return 1'),('b.py','from a import run')])
    r=compare(a,b);r['security_review']=compare_security(a,b);r['review']=review_decision(None,r['introduced'],True,1)
    result=explain_commit('owner/repo',{'sha':'a'*40,'report':r},'fixes')
    assert result['evidence'][0]['file']=='b.py'
    assert result['evidence'][0]['url'].endswith('/b.py#L1')
    assert result['evidence'][0]['rule']=='removed-imported-symbol'

def test_actual_side_by_side_diff():
    r=diff_rows('x=1\ny=2','x=3\ny=2')
    assert r['rows'][0]['old']=='x=1' and r['rows'][0]['new']=='x=3'
    assert not diff_rows('x=1','x=1')['rows']
