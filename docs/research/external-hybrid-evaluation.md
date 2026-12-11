# Frozen V3 independent expansion evaluation — 2026-12-11

Original checkpoint run: `20261205T115913Z-03d04b40`. All three model SHA-256 bindings verified. Colab Tesla T4, PyTorch 2.14.1+cu130 (different from project pin), Transformers 4.57.3, sklearn 1.8.0, XGBoost 3.1.3, NumPy 2.3.5. Dataset hash verified against expansion experiment; all 246 independent exact-hash diffs scored, no skipped observations, 37 failures, five repositories. No retraining or threshold adjustment. Combined model inference mean 165.656 ms excluding source retrieval; 84 rows window-limited. Source: private Drive [evaluation folder](https://drive.google.com/drive/folders/1M7YNyuhTf73wdMvWGHViBlf8V5QXoPnQ), numeric metrics and predictions retained there.

| Model | TN | FP | FN | TP | Accuracy | Precision | Recall | F1 | ROC-AUC | AP | Brier | Threshold |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| TF-IDF | 200 | 9 | 34 | 3 | .825203 | .250000 | .081081 | .122449 | .613475 | .225041 | .131847 | .110028 |
| CodeBERT | 174 | 35 | 30 | 7 | .735772 | .166667 | .189189 | .177215 | .542998 | .164273 | .131766 | .091904 |
| XGBoost | 178 | 31 | 30 | 7 | .752033 | .184211 | .189189 | .186667 | .557158 | .192172 | .131912 | .106350 |
| Hybrid | 200 | 9 | 36 | 1 | .817073 | .100000 | .027027 | .042553 | .614768 | .225669 | .131610 | .122638 |

Always-pass accuracy 209/246 = .849593. Frozen hybrid has weak recall at its original threshold. No candidate promoted and no production weights changed. These are CI outcome predictions, not causal diagnoses; static evidence remains separate. Domains: AI 59 (3 failures), web 119 (20), Web3 68 (14). Results from the original V3 bundle are not results from the CPU Render bundle or the expanded structural candidates.
