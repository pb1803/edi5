import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import roc_auc_score

FEATURE_COLS = [
    "num_files_changed", "lines_added", "lines_deleted",
    "total_lines_changed", "touches_test_file",
    "num_file_extensions", "diff_char_length",
]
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

# Check 1: does any single raw feature, alone, rank FAIL above PASS
# better than chance? This tests each feature in isolation, with
# no model, no scaling, no interactions to hide behind.
print("Per-feature univariate ROC-AUC (raw feature value as the score):\n")
print(f"{'feature':25s} {'train_auc':>10} {'val_auc':>10}")
for col in FEATURE_COLS:
    t_auc = roc_auc_score(train["label"], train[col])
    v_auc = roc_auc_score(val["label"], val[col])
    print(f"{col:25s} {t_auc:10.3f} {v_auc:10.3f}")

# Check 2: evaluate the full model on the SAME data it was trained on.
# If it can't even rank its own training data above chance, the
# features have no linearly-usable signal, period. If it CAN rank
# training data well but fails on val, that's overfitting or a
# train/val distribution mismatch, not a signal problem.
X_train = prep(train)
y_train = train["label"]
scaler = StandardScaler()
X_train_scaled = scaler.fit_transform(X_train)

model = LogisticRegression(class_weight="balanced", max_iter=1000)
model.fit(X_train_scaled, y_train)
train_probs = model.predict_proba(X_train_scaled)[:, 1]
print(f"\nFull model ROC-AUC on its OWN training data: {roc_auc_score(y_train, train_probs):.3f}")