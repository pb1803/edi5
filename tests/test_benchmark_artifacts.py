from pathlib import Path
from src.preflight.benchmark_models import scores,load_benchmark


def test_portable_benchmark_models():
    root=Path(__file__).resolve().parents[1]/'docs';report,models=load_benchmark(str(root))
    assert set(models)=={'random_forest','xgboost'} and report['counts']['test']==581
    r=scores('diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -1 +1 @@\n-x=1\n+x=2\n',root)
    assert len(r['features'])==7 and set(r['models'])==set(models)
    assert all(0<=m['raw']<=1 and 0<=m['calibrated']<=1 for m in r['models'].values())
    assert r['models']['random_forest']['negative_calibration_slope']
