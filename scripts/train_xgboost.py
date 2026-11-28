import pandas as pd
from xgboost import XGBClassifier
from sklearn.metrics import (
    classification_report, roc_auc_score,
    average_precision_score, confusion_matrix,
)

FEATURE_COLS = [
    "num_files_changed", "lines_added", "lines_deleted",
    "total_lines_changed", "touches_test_file",
    "num_file_extensions", "diff_char_length",
]

train = pd.read_csv("data/processed/train_features.csv")
val = pd.read_csv("data/processed/val_features.csv")

X_train, y_train = train[FEATURE_COLS], train["label"]
X_val, y_val = val[FEATURE_COLS], val["label"]

# Tree models split on raw thresholds, not linear combinations —
# no scaling or log-transform needed here, unlike logistic regression.
pos_weight = (y_train == 0).sum() / (y_train == 1).sum()

model = XGBClassifier(
    n_estimators=200,
    max_depth=4,
    learning_rate=0.05,
    scale_pos_weight=pos_weight,
    eval_metric="logloss",
)
model.fit(X_train, y_train)

val_probs = model.predict_proba(X_val)[:, 1]
val_preds = model.predict(X_val)

print("=== XGBoost — Validation Results ===\n")
print(f"ROC-AUC:  {roc_auc_score(y_val, val_probs):.3f}")
print(f"PR-AUC:   {average_precision_score(y_val, val_probs):.3f}")
print()
print(classification_report(y_val, val_preds, target_names=["PASS", "FAIL"]))
print("Confusion matrix (rows=actual, cols=predicted):")
print(confusion_matrix(y_val, val_preds))

print("\nFeature importances:")
for col, imp in sorted(zip(FEATURE_COLS, model.feature_importances_), key=lambda x: -x[1]):
    print(f"  {col}: {imp:.3f}")