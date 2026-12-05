import io,zipfile,stat
from src.preflight.repository import snapshot,compare,from_zip,diff_for
from src.preflight.github_snapshot import validate_repo
import pytest


def pair(a,b):return compare(snapshot(a.items()),snapshot(b.items()))


def test_transitive_and_removed_symbol():
    a={'src/pkg/__init__.py':'','src/pkg/db.py':'def connect():\n    return 1\n','src/pkg/service.py':'from .db import connect\n','tests/test_service.py':'from pkg.service import connect\n'}
    b={**a,'src/pkg/db.py':'def open_db():\n    return 1\n'}
    r=pair(a,b)
    assert r['changed_files']==['src/pkg/db.py']
    assert r['impacted_count']==2
    assert r['impact_paths'][-1]['via']==['src/pkg/db.py','src/pkg/service.py','tests/test_service.py']
    assert r['introduced'][0]['rule']=='removed-imported-symbol' and r['static_risk']=='High'


def test_preexisting_and_resolved():
    a={'a.py':'def f()\n    return 1','b.py':'token = "DEMO_TEST_ONLY_VALUE"'}
    b={'a.py':'def f():\n    return 1','b.py':'\n\ntoken = "DEMO_TEST_ONLY_VALUE"','c.py':'<<<<<<< HEAD\n'}
    r=pair(a,b);assert any(x['rule']=='python-syntax' for x in r['resolved']);assert any(x['rule']=='possible-secret' for x in r['pre_existing']);assert all('DEMO_TEST_ONLY' not in str(x) for x in r['pre_existing']);assert r['counts']['introduced']>=1


def test_ts_deleted_dependency_and_workflow_cycle():
    a={'src/index.ts':'import { value } from "./dep";','src/dep.ts':'export const value=1;','.github/workflows/ci.yml':'jobs:\n  a:\n    runs-on: ubuntu-latest\n'}
    b={k:v for k,v in a.items() if k!='src/dep.ts'};b['.github/workflows/ci.yml']='jobs:\n  a:\n    needs: b\n  b:\n    needs: a\n'
    r=pair(a,b);assert r['impacted_count']==1
    assert {'workflow-cycle','removed-local-module'}<={x['rule'] for x in r['introduced']}


def test_manifest_and_partial_coverage():
    a=snapshot([('a.py','def f()\n    return 1'),('package.json','{}')]);b=snapshot([('package.json','{')],inventory={'a.py':'unknown','package.json':'changed'},skipped={'file_size':1},eligible_count=2)
    r=compare(a,b);assert not r['coverage']['complete_supported_scope'];assert r['counts']['resolved']==0;assert diff_for(a,b) is None
    assert r['introduced'][0]['stage']=='install'


def test_zip_limits_and_symlinks():
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w') as z:
        z.writestr('repo/a.py','x=1'); info=zipfile.ZipInfo('repo/link.py');info.create_system=3;info.external_attr=(stat.S_IFLNK|0o777)<<16;z.writestr(info,'/etc/passwd');z.writestr('repo/node_modules/dependency.js','not scanned')
    s=from_zip(buf.getvalue());assert list(s.files)==['a.py'];assert s.skipped=={'non_regular':1}
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w') as z:z.writestr('repo/../outside.py','x=1')
    with pytest.raises(ValueError):from_zip(buf.getvalue())


@pytest.mark.parametrize('p',['https://evil.test/x/y','https://github.com/u/r?x=1','../repo','u/..','file:///tmp/x'])
def test_remote_host_validation(p):
    with pytest.raises(ValueError):validate_repo(p)


def test_diff_and_no_execution():
    a=snapshot([('a.py','x=1\n')]);b=snapshot([('a.py','raise RuntimeError("must never execute")\n')]);r=compare(a,b);assert r['changed_count']==1;assert '+raise RuntimeError' in diff_for(a,b)


def test_duplicate_and_binary():
    with pytest.raises(ValueError):snapshot([('a.py','x'),('a.py','y')]);
    s=snapshot([('a.py','x\x00')]);assert not s.complete


def test_removed_declared_dependency_impact():
    a={'requirements.txt':'requests==2.32.5\n','app.py':'import requests\n','package.json':'{"dependencies":{"ethers":"^6"}}','src/app.ts':'import {Wallet} from "ethers";'}
    b={**a,'requirements.txt':'','package.json':'{}'}
    r=pair(a,b);assert r['impacted_count']==2
    assert sum(f['rule']=='removed-declared-dependency' for f in r['introduced'])==2
    assert r['stage_counts']['install']==2


def test_context_feature_contract():
    from src.preflight.context_features import vector,NAMES
    r=pair({'a.py':'def f():\n    return 1','b.py':'from a import f'},{'a.py':'def g():\n    return 1','b.py':'from a import f'})
    v=vector('+def g():',r);assert len(v)==len(NAMES)==20 and v[NAMES.index('introduced_build')]==1 and v[NAMES.index('transitive_impacted_files')]==1
    r['coverage']['complete_supported_scope']=False
    with pytest.raises(ValueError):vector('+x',r)
