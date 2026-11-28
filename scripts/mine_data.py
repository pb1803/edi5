import os
import json
import time
from datetime import datetime, timezone, timedelta

import requests
from dotenv import load_dotenv

load_dotenv()
TOKEN = os.getenv("GITHUB_TOKEN")

SESSION = requests.Session()
SESSION.headers.update({
    "Authorization": f"token {TOKEN}",
    "Accept": "application/vnd.github+json",
})

MONTHS_BACK = 12
CUTOFF = datetime.now(timezone.utc) - timedelta(days=30 * MONTHS_BACK)
MAX_RETRIES = 5

DENYLIST_KEYWORDS = [
    "development versions",
    "minimum versions",
    "cleanup artifacts",
    "publish",
    "zizmor",
    "main",
    "check-labels",

]


def is_real_check(check_name):
    name_lower = check_name.lower()
    return not any(kw in name_lower for kw in DENYLIST_KEYWORDS)


def github_get(url, params=None, headers=None):
    for attempt in range(MAX_RETRIES):
        try:
            resp = SESSION.get(url, headers=headers, params=params, timeout=30)
        except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as e:
            wait = 2 ** attempt
            print(f"Network error ({e.__class__.__name__}). Retrying in {wait}s... (attempt {attempt + 1}/{MAX_RETRIES})")
            time.sleep(wait)
            continue

        if resp.status_code == 403 and "rate limit" in resp.text.lower():
            reset = int(resp.headers.get("X-RateLimit-Reset", time.time() + 60))
            wait = max(reset - time.time(), 1)
            print(f"Rate limited. Sleeping {wait:.0f}s...")
            time.sleep(wait)
            continue

        return resp

    raise RuntimeError(f"Failed after {MAX_RETRIES} retries: {url}")


def get_prs(owner, repo):
    page = 1
    while True:
        url = f"https://api.github.com/repos/{owner}/{repo}/pulls"
        params = {"state": "closed", "sort": "created", "direction": "desc", "per_page": 100, "page": page}
        resp = github_get(url, params=params)
        resp.raise_for_status()
        prs = resp.json()
        if not prs:
            break

        for pr in prs:
            created = datetime.fromisoformat(pr["created_at"].replace("Z", "+00:00"))
            if created < CUTOFF:
                return
            yield pr

        page += 1


def get_check_runs(owner, repo, sha):
    url = f"https://api.github.com/repos/{owner}/{repo}/commits/{sha}/check-runs"
    resp = github_get(url, params={"per_page": 100})
    if resp.status_code != 200:
        return []
    return resp.json().get("check_runs", [])


def determine_label(check_runs):
    real_checks = [c for c in check_runs if is_real_check(c["name"])]
    conclusions = [c["conclusion"] for c in real_checks]
    if "failure" in conclusions or "timed_out" in conclusions:
        return 1
    if "success" in conclusions:
        return 0
    return None


def get_pr_diff(owner, repo, pr_number):
    url = f"https://api.github.com/repos/{owner}/{repo}/pulls/{pr_number}"
    headers = {**SESSION.headers, "Accept": "application/vnd.github.v3.diff"}
    resp = github_get(url, headers=headers)
    if resp.status_code != 200:
        return None
    return resp.text


def load_seen(out_path):
    seen = set()
    if os.path.exists(out_path):
        with open(out_path, "r", encoding="utf-8") as f:
            for line in f:
                try:
                    rec = json.loads(line)
                    seen.add((rec["repo"], rec["pr_number"]))
                except json.JSONDecodeError:
                    continue
    return seen


def mine_repo(owner, repo, out_path):
    seen = load_seen(out_path)
    count = 0
    with open(out_path, "a", encoding="utf-8") as f:
        for pr in get_prs(owner, repo):
            if (f"{owner}/{repo}", pr["number"]) in seen:
                continue

            sha = pr["head"]["sha"]
            check_runs = get_check_runs(owner, repo, sha)
            label = determine_label(check_runs)
            if label is None:
                continue

            diff = get_pr_diff(owner, repo, pr["number"])
            if diff is None:
                continue

            record = {
                "repo": f"{owner}/{repo}",
                "pr_number": pr["number"],
                "label": label,
                "created_at": pr["created_at"],
                "head_sha": sha,
                "checks": [{"name": c["name"], "conclusion": c["conclusion"]} for c in check_runs],
                "diff_text": diff,
            }
            f.write(json.dumps(record) + "\n")
            f.flush()
            count += 1
            if count % 50 == 0:
                print(f"{owner}/{repo}: {count} new records so far...")

    print(f"Done with {owner}/{repo}: {count} new records this run")


if __name__ == "__main__":
    repos = [
        ("psf", "requests"),
        ("pallets", "flask"),
        ("pallets", "click"),
        ("tiangolo", "fastapi"),
        ("encode", "httpx"),
        ("psf", "black"),
        ("pytest-dev", "pytest"),
        ("celery", "celery"),
        ("scrapy", "scrapy"),
        ("sqlalchemy", "sqlalchemy"),
        ("python-poetry", "poetry"),
        ("encode", "django-rest-framework"),
    ]

    for owner, repo in repos:
        mine_repo(owner, repo, "data/raw/preflight_dataset.jsonl")