#!/usr/bin/env python3
"""Write data/github-stats.json: star and fork counts for every GitHub repo the site shows.

The repos are found in the site's own data, so adding a project there is enough:
  - data/research.json   activeProjects[].link and openSource[].repo
  - data/consulting.json workshops[] and cases[]: repo, else link
A link counts when it is https://github.com/<OWNER>/<repo> or https://<owner>.github.io/<repo>/.

Run by .github/workflows/github-stats.yml once a day. Locally:
    GITHUB_TOKEN=... python3 tools/github_stats.py      # the token is optional for public repos
The file is rewritten only when a count or detail changes, so quiet days make no commit.
"""
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

OWNER = "SanketSalviNITK"
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "github-stats.json"
# the same two patterns js/paths.js uses to find a card's repo
REPO_RE = [
    re.compile(r"^https?://github\.com/" + OWNER + r"/([A-Za-z0-9_.-]+?)(?:\.git)?(?:[/?#].*)?$", re.I),
    re.compile(r"^https?://" + OWNER + r"\.github\.io/([A-Za-z0-9_.-]+)(?:[/?#].*)?$", re.I),
]


def repo_of(value):
    if not value:
        return None
    if "/" not in value:  # a bare repo name
        return value
    for rx in REPO_RE:
        m = rx.match(value)
        if m:
            return m.group(1)
    return None


def site_repos():
    research = json.loads((ROOT / "data" / "research.json").read_text(encoding="utf-8"))
    consulting = json.loads((ROOT / "data" / "consulting.json").read_text(encoding="utf-8"))
    pick = lambda x: x["repo"] if "repo" in x else x.get("link")   # repo: "" means no repo
    values = [pick(p) for p in research.get("activeProjects", [])]
    values += [p.get("repo") for p in research.get("openSource", [])]
    for w in consulting.get("workshops", []) + consulting.get("cases", []):
        values.append(pick(w))
    names = {}
    for v in values:
        r = repo_of(v)
        if r:
            names.setdefault(r.lower(), r)
    return sorted(names.values(), key=str.lower)


def fetch(repo, token):
    req = urllib.request.Request(f"https://api.github.com/repos/{OWNER}/{repo}",
                                 headers={"Accept": "application/vnd.github+json", "User-Agent": "portfolio-github-stats"})
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def main():
    token = os.environ.get("GITHUB_TOKEN", "")
    repos, failed = {}, []
    for name in site_repos():
        try:
            j = fetch(name, token)
        except urllib.error.HTTPError as e:
            # 404: private, renamed or deleted. The page then shows no count for it.
            print(f"skip {name}: HTTP {e.code}", file=sys.stderr)
            failed.append(name)
            continue
        if j.get("private"):
            print(f"skip {name}: private", file=sys.stderr)
            continue
        repos[j["name"]] = {
            "stars": j.get("stargazers_count", 0),
            "forks": j.get("forks_count", 0),
            "language": j.get("language") or "",
            "description": j.get("description") or "",
            "pushed": (j.get("pushed_at") or "")[:10],
        }
    if not repos:
        sys.exit("no repo could be read; leaving the old file in place")
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    if old.get("repos") == repos:
        print(f"unchanged: {len(repos)} repos")
        return
    out = {"owner": OWNER, "updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "repos": repos}
    OUT.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}: {len(repos)} repos, {sum(r['stars'] for r in repos.values())} stars"
          + (f"; skipped {', '.join(failed)}" if failed else ""))


if __name__ == "__main__":
    main()
