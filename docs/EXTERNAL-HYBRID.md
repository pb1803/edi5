# External frozen hybrid evaluation

The full private CodeBERT V3 bundle is stored in the original Google Drive run folder `models/v3/20261205T115913Z-03d04b40`. It contains codebert_v3.pt (~499 MB), tfidf.joblib, xgboost.joblib and calibration.json. Do not publish these private files, tokens or raw source diffs to GitHub. The production free Render container remains on the CPU model.

Use a network-enabled local environment or a Colab GPU session, with the exact bundle and GitHub Actions numeric artifacts downloaded and extracted into private directories:
- `new`: expansion-resumed-numeric-vectors from the resumed collection run (contains round1 and round2)
- `old`: domain-vectors-* artifacts from run 48723748820, each extracted to its own subfolder
- `prior`: expanded-context-round3 from run 47520296959
- `artifacts`: the original V3 bundle, not the portable CPU demo bundle

```bash
pip install -r requirements-model.txt
python -m scripts.evaluate_external_hybrid --new /path/to/new --old /path/to/old --prior /path/to/prior --artifacts /path/to/original-v3-run --out /path/to/external-evaluation
```

The script re-fetches only immutable holdout diffs and verifies their clean-diff hashes, then applies the original calibrated TF-IDF, CodeBERT, hybrid and XGBoost models. It requires the original run ID and bound calibration and will not fall back to the demo model. Metrics and per-commit scores are numeric; raw diffs are not stored in outputs. No training or threshold tuning is done on the external holdout. Results are not claimed until the script has actually run; missing/incomplete observations are explicitly recorded.
