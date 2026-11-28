import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import (
    classification_report, roc_auc_score,
    average_precision_score, confusion_matrix,
)

FEATURE_COLS = [
    "num_files_changed", "lines_added", "lines_deleted",
    "total_lines_changed", "touches_test_file",
    "num_file_extensions", "diff_char_length",
]

# Heavy-tailed size/count features — log-transform compresses
# outlier PRs so they don't dominate a linear model's fit.
SKEWED_COLS = [
    "num_files_changed", "lines_added", "lines_deleted",
    "total_lines_changed", "num_file_extensions", "diff_char_length",
]

def prep(df):
    df = df.copy()
    for col in SKEWED_COLS:
        df[col] = np.log1p(df[col])
    return df[FEATURE_COLS]

train = pd.read_csv("data/processed/train_features.csv")
val = pd.read_csv("data/processed/val_features.csv")

X_train_raw = prep(train)
X_val_raw = prep(val)
y_train, y_val = train["label"], val["label"]

scaler = StandardScaler()
X_train = scaler.fit_transform(X_train_raw)   # fit on train...
X_val = scaler.transform(X_val_raw)             # ...only transform val

model = LogisticRegression(class_weight="balanced", max_iter=1000)
model.fit(X_train, y_train)

val_probs = model.predict_proba(X_val)[:, 1]
val_preds = model.predict(X_val)

print("=== Logistic Regression (scaled + log-transformed) ===\n")
print(f"ROC-AUC:  {roc_auc_score(y_val, val_probs):.3f}")
print(f"PR-AUC:   {average_precision_score(y_val, val_probs):.3f}")
print()
print(classification_report(y_val, val_preds, target_names=["PASS", "FAIL"]))
print("Confusion matrix (rows=actual, cols=predicted):")
print(confusion_matrix(y_val, val_preds))