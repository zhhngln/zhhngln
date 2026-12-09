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
from datetime import datetime, timedelta, timezone
from pathlib import Path

LOGIN = os.environ.get("PROFILE_LOGIN", "zhhngln")
ROOT = Path(__file__).resolve().parents[2]
README = ROOT / "README.md"
OVERRIDES = ROOT / ".github" / "profile-descriptions.json"
WATCHED = ROOT / ".github" / "watched-repos.json"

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


CONTRIB_REPOS = """
query($login: String!, $after: String) {
  user(login: $login) {
    repositoriesContributedTo(first: 100, after: $after, includeUserRepositories: false,
                              contributionTypes: [PULL_REQUEST, COMMIT, PULL_REQUEST_REVIEW]) {
      pageInfo { hasNextPage endCursor }
      nodes { nameWithOwner isPrivate }
    }
  }
}
"""

REPO_PRS = """
query($owner: String!, $name: String!, $after: String) {
  repository(owner: $owner, name: $name) {
    pullRequests(first: 100, after: $after, states: [OPEN, MERGED],
                 orderBy: {field: CREATED_AT, direction: DESC}) {
      pageInfo { hasNextPage endCursor }
      nodes { number url title state merged createdAt closedAt author { login } }
    }
  }
}
"""


def gql(query, **variables):
    cmd = ["gh", "api", "graphql", "-f", f"query={query}"]
    for k, v in variables.items():
        if v is not None:
            cmd += ["-f", f"{k}={v}"]
    for attempt in range(4):
        res = run(cmd)
        if res.returncode == 0:
            break
        time.sleep(5 * (attempt + 1))  # transient network errors (e.g. EOF)
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or res.stdout.strip())
    body = json.loads(res.stdout)
    if body.get("errors"):
        raise RuntimeError(json.dumps(body["errors"])[:300])
    return body["data"]


def contributed_repos_search(max_pages_per_repo=40, lookback_days=400):
    """Find PRs by LOGIN without the search API.

    1. List public repositories LOGIN contributed to (repositoriesContributedTo).
    2. In each, scan the most recent pull requests and keep those authored by LOGIN.
    """
    repos = json.loads(WATCHED.read_text()) if WATCHED.exists() else []
    after = None
    while True:
        try:
            conn = gql(CONTRIB_REPOS, login=LOGIN, after=after)["user"]["repositoriesContributedTo"]
        except Exception as e:  # noqa: BLE001
            print(f"repositoriesContributedTo unavailable: {str(e)[:200]}", file=sys.stderr)
            break
        repos += [n["nameWithOwner"] for n in conn["nodes"] if n and not n["isPrivate"]]
        if not conn["pageInfo"]["hasNextPage"]:
            break
        after = conn["pageInfo"]["endCursor"]
    repos = list(dict.fromkeys(repos))
    cutoff = (datetime.now(timezone.utc) - timedelta(days=lookback_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    items = []
    for repo in repos:
        if repo.split("/", 1)[0].lower() == LOGIN.lower():
            continue
        owner, name = repo.split("/", 1)
        after = None
        for _ in range(max_pages_per_repo):
            conn = gql(REPO_PRS, owner=owner, name=name, after=after)["repository"]["pullRequests"]
            for n in conn["nodes"]:
                if not n or not n.get("author") or n["author"]["login"].lower() != LOGIN.lower():
                    continue
                items.append({
                    "repo": repo,
                    "url": n["url"],
                    "title": n["title"],
                    "merged": bool(n["merged"]),
                    "open": n["state"] == "OPEN",
                    "private": False,
                    "closedAt": n.get("closedAt"),
                    "createdAt": n.get("createdAt"),
                })
            if not conn["pageInfo"]["hasNextPage"]:
                break
            # Ordered by CREATED_AT desc: stop once this page is older than the lookback.
            oldest = min((n["createdAt"] for n in conn["nodes"] if n), default=None)
            if oldest and oldest < cutoff:
                break
            after = conn["pageInfo"]["endCursor"]
    return items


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


def section_links(text, name):
    start, end = f"<!-- {name}:START -->", f"<!-- {name}:END -->"
    m = re.search(re.escape(start) + r"(.*?)" + re.escape(end), text, re.S)
    if not m:
        return set()
    return set(re.findall(r"\]\((https://github\.com/[^)\s]+/pull/\d+)\)", m.group(1)))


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
    sources = (
        ("gh search prs", rest_search),
        ("graphql search", graphql_search),
        ("contributed repositories", contributed_repos_search),
    )
    for name, fn in sources:
        try:
            found = fn()
        except Exception as e:  # noqa: BLE001 - try the next data source
            errors.append(f"{name}: {str(e)[:300]}")
            print(f"{name} failed: {str(e)[:300]}", file=sys.stderr)
            continue
        # An empty result is suspicious (e.g. the token cannot search this user);
        # try the next source instead of trusting it.
        if not external_public(found):
            errors.append(f"{name}: no external public PRs")
            print(f"{name} returned no external public PRs; trying next source", file=sys.stderr)
            continue
        items, source = found, name
        break
    if items is None:
        # Never rewrite the README from a failed lookup.
        sys.exit("All searches failed or returned nothing; README left unchanged. " + " | ".join(errors))
    items = external_public(items)
    merged = [it for it in items if it["merged"]]
    opened = [it for it in items if it["open"]]
    text = README.read_text()
    # Safety: a merged PR never becomes un-merged, so the merged list must not shrink.
    # If it would, the lookup is incomplete; leave the README untouched and fail loudly.
    existing_merged = section_links(text, "MERGED")
    new_merged = {it["url"] for it in merged}
    missing = existing_merged - new_merged
    if missing:
        sys.exit("Refusing to update: merged entries would disappear: " + ", ".join(sorted(missing)))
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
