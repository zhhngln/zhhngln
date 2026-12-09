#!/usr/bin/env python3
"""Regenerate the contribution lists in README.md.

Lists pull requests authored by LOGIN in public repositories not owned by LOGIN
(merged -> "Merged contributions", open -> "In review") and rewrites the
sections between the marker comments. Descriptions come from
.github/profile-descriptions.json when present, otherwise from the PR title.
Data source: `gh search prs` (REST search); falls back to the equivalent
GraphQL search if the REST search endpoint is rate-limited.
"""
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

LOGIN = os.environ.get("PROFILE_LOGIN", "zhhngln")
ROOT = Path(__file__).resolve().parents[2]
README = ROOT / "README.md"
OVERRIDES = ROOT / ".github" / "profile-descriptions.json"

SHORTCODE = re.compile(r"(?<!\w):[a-z0-9_+\-]+:(?!\w)")
EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D]")


def clean(text: str) -> str:
    text = SHORTCODE.sub("", text or "")
    text = EMOJI.sub("", text)
    return re.sub(r"\s+", " ", text).strip()


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def rest_search():
    """Return list of dicts {repo, url, title, merged, open, private, closedAt, createdAt}."""
    items = []
    for flag in ("--merged", "--state=open"):
        cmd = ["gh", "search", "prs", "--author", LOGIN, flag, "--limit", "100",
               "--json", "repository,number,title,url,closedAt,createdAt"]
        res = None
        for attempt in range(3):
            res = run(cmd)
            if res.returncode == 0:
                break
            if "rate limit" in res.stderr.lower():
                time.sleep(20 * (attempt + 1))
                continue
            break
        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip())
        for it in json.loads(res.stdout):
            items.append({
                "repo": it["repository"]["nameWithOwner"],
                "url": it["url"],
                "title": it["title"],
                "merged": flag == "--merged",
                "open": flag == "--state=open",
                "private": False,  # REST search via gh does not expose privacy; filtered below via repo API
                "closedAt": it.get("closedAt"),
                "createdAt": it.get("createdAt"),
            })
    return items


GRAPHQL = """
query($q: String!, $after: String) {
  search(query: $q, type: ISSUE, first: 100, after: $after) {
    pageInfo { hasNextPage endCursor }
    nodes { ... on PullRequest {
      url title state merged createdAt closedAt
      repository { nameWithOwner isPrivate }
    } }
  }
}
"""


def graphql_search():
    items, after = [], None
    while True:
        cmd = ["gh", "api", "graphql", "-f", f"query={GRAPHQL}", "-f", f"q=is:pr author:{LOGIN}"]
        if after:
            cmd += ["-f", f"after={after}"]
        res = run(cmd)
        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip())
        data = json.loads(res.stdout)["data"]["search"]
        for n in data["nodes"]:
            if not n:
                continue
            items.append({
                "repo": n["repository"]["nameWithOwner"],
                "url": n["url"],
                "title": n["title"],
                "merged": bool(n["merged"]),
                "open": n["state"] == "OPEN",
                "private": bool(n["repository"]["isPrivate"]),
                "closedAt": n.get("closedAt"),
                "createdAt": n.get("createdAt"),
            })
        if not data["pageInfo"]["hasNextPage"]:
            return items
        after = data["pageInfo"]["endCursor"]


def repo_is_private(repo, cache={}):
    if repo not in cache:
        res = run(["gh", "api", f"repos/{repo}", "--jq", ".private"])
        # Not visible (private to others / deleted) -> treat as excluded.
        cache[repo] = (res.returncode != 0) or res.stdout.strip() == "true"
    return cache[repo]


def external_public(items):
    out = []
    for it in items:
        owner = it["repo"].split("/", 1)[0]
        if owner.lower() == LOGIN.lower():
            continue
        if it["private"] or repo_is_private(it["repo"]):
            continue
        out.append(it)
    # de-duplicate by url
    seen, uniq = set(), []
    for it in out:
        if it["url"] not in seen:
            seen.add(it["url"])
            uniq.append(it)
    return uniq


def render(items, overrides, date_key):
    items = sorted(items, key=lambda it: it.get(date_key) or "", reverse=True)
    lines = []
    for it in items:
        number = it["url"].rstrip("/").rsplit("/", 1)[-1]
        desc = overrides.get(it["url"]) or clean(it["title"])
        lines.append(f"- [{it['repo']} #{number}]({it['url']}): {desc}")
    return "\n".join(lines) if lines else "_None._"


def replace_section(text, name, body):
    start, end = f"<!-- {name}:START -->", f"<!-- {name}:END -->"
    pattern = re.compile(re.escape(start) + r".*?" + re.escape(end), re.S)
    if not pattern.search(text):
        sys.exit(f"marker {name} not found in README.md")
    return pattern.sub(lambda _: f"{start}\n{body}\n{end}", text)


def main():
    overrides = json.loads(OVERRIDES.read_text()) if OVERRIDES.exists() else {}
    errors = []
    items = None
    source = None
    for name, fn in (("gh search prs", rest_search), ("graphql search", graphql_search)):
        try:
            items = fn()
            source = name
            break
        except Exception as e:  # noqa: BLE001 - try the next data source
            errors.append(f"{name}: {str(e)[:300]}")
            print(f"{name} failed: {str(e)[:300]}", file=sys.stderr)
    if items is None:
        # Never rewrite the README from a failed lookup.
        sys.exit("All searches failed; README left unchanged. " + " | ".join(errors))
    items = external_public(items)
    merged = [it for it in items if it["merged"]]
    opened = [it for it in items if it["open"]]
    text = README.read_text()
    new = replace_section(text, "MERGED", render(merged, overrides, "closedAt"))
    new = replace_section(new, "REVIEW", render(opened, overrides, "createdAt"))
    if new != text:
        README.write_text(new)
        print("README.md updated")
    else:
        print("README.md unchanged")
    print(f"source={source} merged={len(merged)} open={len(opened)}")


if __name__ == "__main__":
    main()
