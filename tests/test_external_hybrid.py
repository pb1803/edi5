import hashlib
import pytest
from scripts.evaluate_external_hybrid import verified_diff
class FakeAPI:
    def get(self,path,**kwargs):
        assert path.endswith('a'*40+'...'+'b'*40)
        return 'diff --git a/a.py b/a.py\n@@ -1 +1 @@\n-x=1\n+x=2\n'
def test_external_diff_requires_exact_matching_hash():
    text=FakeAPI().get('/'+'a'*40+'...'+'b'*40)
    row={'repo':'owner/repo','head_sha':'b'*40,'merge_base_sha':'a'*40,'diff_sha256':hashlib.sha256(text.encode()).hexdigest()}
    assert verified_diff(FakeAPI(),row)==text
    with pytest.raises(ValueError,match='hash mismatch'):
        verified_diff(FakeAPI(),{**row,'diff_sha256':'0'*64})
