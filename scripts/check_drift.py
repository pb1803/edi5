import pandas as pd

for split in ["train", "val"]:
    df = pd.read_csv(f"data/processed/{split}_features.csv")
    print(f"\n{split} repo share + fail rate:")
    summary = df.groupby("repo")["label"].agg(["count", "mean"])
    summary["share_pct"] = (100 * summary["count"] / len(df)).round(1)
    print(summary.sort_values("count", ascending=False))