import re
import shlex


def clean_diff(diff):
    # Retain workflow, dependency and configuration evidence; drop prose-only files.
    parts = re.split(r'(?m)(?=^diff --git )', diff)
    return ''.join(p for p in parts if not re.search(r'(?m)^diff --git .*\.(?:md|rst|lock)[" ]?$', p))


def chunks(ids, size=510, overlap=128):
    if size <= 0 or not 0 <= overlap < size:
        raise ValueError('invalid window or overlap')
    if not ids:
        return [[]]
    out = []
    for start in range(0, len(ids), size-overlap):
        out.append(ids[start:start+size])
        if start+size >= len(ids):
            break
    return out


def token_windows(tokenizer, text, max_length=512, overlap=128, max_chunks=16):
    if not isinstance(max_chunks,int) or max_chunks < 1:
        raise ValueError("max_chunks must be positive")
    size = max_length-tokenizer.num_special_tokens_to_add(pair=False)
    all_windows = chunks(tokenizer.encode(text, add_special_tokens=False), size, overlap)
    # Uniformly sample across very long PRs, including first/last windows.
    if len(all_windows) > max_chunks:
        idx = [round(i*(len(all_windows)-1)/(max_chunks-1)) for i in range(max_chunks)] if max_chunks > 1 else [0]
        return [all_windows[i] for i in idx], len(all_windows)
    return all_windows, len(all_windows)


def added_lines(diff):
    file, number, in_hunk = '<diff>', None, False
    for s in diff.splitlines():
        if s.startswith('diff --git '):
            in_hunk = False
            try:
                file = shlex.split(s)[-1].removeprefix('b/')
            except ValueError:
                file = '<diff>'
        elif not in_hunk and s.startswith('+++ '):
            file = s[4:].split('\t')[0].removeprefix('b/')
        elif s.startswith('@@'):
            m = re.search(r'\+(\d+)(?:,\d+)? ', s)
            number = int(m.group(1)) if m else None
            in_hunk = True
        elif s.startswith('+'):
            yield file, number, s[1:]
            if number is not None:
                number += 1
        elif s.startswith(' ') and number is not None:
            number += 1


def features(diff):
    paths = {p for p, _, _ in added_lines(diff)}
    a = sum(1 for _ in added_lines(diff))
    d = sum(s.startswith('-') and not s.startswith('---') for s in diff.splitlines())
    return [len(paths), a, d, a+d, int(any('test' in p.lower() for p in paths)), len({p.rsplit('.', 1)[-1] for p in paths}), len(diff)]
