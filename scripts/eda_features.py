import pandas as pd

train = pd.read_csv("data/processed/train_features.csv")

feature_cols = [
    "num_files_changed", "lines_added", "lines_deleted",
    "total_lines_changed", "touches_test_file",
    "num_file_extensions", "diff_char_length",
]

print(f"Training set: {len(train)} rows\n")

print("Feature MEANS by label (0 = PASS, 1 = FAIL):")
print(train.groupby("label")[feature_cols].mean().round(2))

print("\nFeature MEDIANS by label:")
print(train.groupby("label")[feature_cols].median())

print("\ntouches_test_file rate by label:")
print(train.groupby("label")["touches_test_file"].mean().round(3))