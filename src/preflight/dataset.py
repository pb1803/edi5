"""Read immutable model-ready JSONL splits; never change source files."""
import json
from pathlib import Path
from .diffs import clean_diff


def load_split(root, split):
    if split not in ('train','val','test'):
        raise ValueError('Unknown split')
    path=Path(root)/f'{split}_model.jsonl'
    if not path.exists(): path=Path(str(path)+'.bin')
    with path.open(encoding='utf-8') as stream:
        rows=[json.loads(s) for s in stream if s.strip()]
    for row in rows:
        if row.get('label') not in (0,1) or not isinstance(row.get('diff_text'),str):
            raise ValueError(f'Invalid record in {split}')
    return [clean_diff(r['diff_text']) for r in rows],[r['label'] for r in rows]
