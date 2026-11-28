import json
import csv

def parse_diff_features(diff_text):
    files_changed = set()
    lines_added = 0
    lines_deleted = 0

    for line in diff_text.splitlines():
        if line.startswith("diff --git"):
            parts = line.split(" ")
            if len(parts) >= 3:
                path = parts[2][2:]  # strip leading "a/"
                files_changed.add(path)
        elif line.startswith("+") and not line.startswith("+++"):
            lines_added += 1
        elif line.startswith("-") and not line.startswith("---"):
            lines_deleted += 1

    touches_test = any("test" in f.lower() for f in files_changed)
    extensions = {f.rsplit(".", 1)[-1] for f in files_changed if "." in f}

    return {
        "num_files_changed": len(files_changed),
        "lines_added": lines_added,
        "lines_deleted": lines_deleted,
        "total_lines_changed": lines_added + lines_deleted,
        "touches_test_file": int(touches_test),
        "num_file_extensions": len(extensions),
        "diff_char_length": len(diff_text),
    }


def process_split(in_path, out_path):
    fieldnames = [
        "repo", "pr_number", "label",
        "num_files_changed", "lines_added", "lines_deleted",
        "total_lines_changed", "touches_test_file",
        "num_file_extensions", "diff_char_length",
    ]

    with open(in_path, encoding="utf-8") as infile, \
         open(out_path, "w", newline="", encoding="utf-8") as outfile:

        writer = csv.DictWriter(outfile, fieldnames=fieldnames)
        writer.writeheader()

        count = 0
        for line in infile:
            rec = json.loads(line)
            features = parse_diff_features(rec["diff_text"])
            row = {
                "repo": rec["repo"],
                "pr_number": rec["pr_number"],
                "label": rec["label"],
                **features,
            }
            writer.writerow(row)
            count += 1

    print(f"{in_path} -> {out_path}: {count} rows")


if __name__ == "__main__":
    for split in ["train", "val", "test"]:
        process_split(
            f"data/processed/{split}.jsonl",
            f"data/processed/{split}_features.csv",
        )