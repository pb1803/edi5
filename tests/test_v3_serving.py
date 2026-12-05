import hashlib,json
import pytest
from scripts.serve_v3 import verify_artifacts

def test_verify_artifacts_refuses_mismatched_checkpoint(tmp_path):
    names={'tfidf':'tfidf.joblib','xgboost':'xgboost.joblib','codebert':'codebert_v3.pt'}
    for name in names.values():(tmp_path/name).write_bytes(name.encode())
    sha={mode:hashlib.sha256((tmp_path/file).read_bytes()).hexdigest() for mode,file in names.items()}
    (tmp_path/'run_status.json').write_text(json.dumps({'status':'complete','run_id':'test'}))
    (tmp_path/'calibration.json').write_text(json.dumps({'_meta':{'run_id':'test','hybrid':'mean_codebert_tfidf','sha256':sha}}))
    assert verify_artifacts(tmp_path)[1]=='test'
    (tmp_path/'codebert_v3.pt').write_bytes(b'changed')
    with pytest.raises(ValueError,match='hash mismatch'):verify_artifacts(tmp_path)
