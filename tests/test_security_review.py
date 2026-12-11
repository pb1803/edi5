from src.preflight.repository import snapshot
from src.preflight.security_review import compare_security

def pair(a,b):
    return compare_security(snapshot(a.items()),snapshot(b.items()))

def test_security_review_multilanguage_and_resolved():
    a={'a.py':'import pickle\npickle.loads(blob)','w.sol':'contract W {}'}
    b={'a.py':'import yaml\nyaml.safe_load(blob)','w.sol':'contract W { function f() external { require(tx.origin == owner); target.delegatecall(data); } }','a.ts':'import {exec} from "node:child_process"; exec(command);'}
    r=pair(a,b)
    assert {f['rule'] for f in r['introduced']}=={'solidity-tx-origin','solidity-delegatecall','js-shell-execution'}
    assert {f['rule'] for f in r['resolved']}=={'python-unsafe-deserialization'}

def test_workflow_security_and_pinned_actions():
    workflow='permissions: write-all\njobs:\n  a:\n    steps:\n      - uses: actions/checkout@v4\n      - run: |\n          echo "${{ github.event.pull_request.title }}"\n      - uses: vendor/tool@'+'a'*40+'\n'
    r=pair({}, {'.github/workflows/ci.yml':workflow})
    assert {f['rule'] for f in r['introduced']}=={'workflow-write-all','workflow-unpinned-action','workflow-untrusted-expression'}

def test_comments_and_quoted_solidity_literals_do_not_trigger():
    r=pair({}, {'a.sol':'// tx.origin\n/* selfdestruct(x) */\nstring constant s = "delegatecall(";'})
    assert not r['introduced']

def test_moved_security_finding_is_preexisting():
    a={'a.py':'from pickle import loads as decode\ndecode(data)'}
    b={'a.py':'\n\nfrom pickle import loads as decode\ndecode(data)'}
    r=pair(a,b)
    assert not r['introduced'] and len(r['pre_existing'])==1
