import json
import numpy as np
import pytest
from scripts.recalibrate_trees import fit_monotonic, apply
from scripts.build_context_dataset import interleave_records
from src.preflight.github_snapshot import fetch_pair

def test_monotonic_calibration_preserves_order_when_labels_invert():
    raw=np.array([.1,.2,.8,.9])
    params=fit_monotonic(raw,[1,1,0,0])
    assert params['a']>=.001
    assert np.all(np.diff(apply(raw,params))>0)

def test_calibration_requires_both_classes():
    with pytest.raises(ValueError):
        fit_monotonic([.1,.2],[0,0])

def test_round_robin_ignores_label_order():
    rows=[{'repo':'a','label':0},{'repo':'a','label':1},{'repo':'b','label':0},{'repo':'b','label':1}]
    assert list(interleave_records(map(json.dumps,rows)))==[rows[i] for i in (0,2,1,3)]

def test_verified_snapshot_rejects_mutable_refs():
    with pytest.raises(ValueError):
        fetch_pair('pallets/click','main','a'*40,exact_verified=True)
