"""Profile numbers for the README art.

With GITHUB_TOKEN + GITHUB_REPOSITORY_OWNER set (as in the workflow) this asks GitHub and
caches the answer in assets/stats.json; otherwise it reads that cache.
"""
import json, os, urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

CACHE = Path(__file__).resolve().parent.parent / "assets" / "stats.json"


def query(q, **variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql", json.dumps({"query": q, "variables": variables}).encode(),
        {"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    if data.get("errors"):
        raise SystemExit(f"GitHub API: {data['errors']}")
    return data["data"]["user"]


def fetch(login):
    u = query("""query($u:String!){user(login:$u){createdAt pullRequests{totalCount} issues{totalCount}
      repositoriesContributedTo(contributionTypes:[COMMIT,ISSUE,PULL_REQUEST,REPOSITORY]){totalCount}
      repositories(first:100,ownerAffiliations:OWNER,privacy:PUBLIC,orderBy:{field:STARGAZERS,direction:DESC}){totalCount
        nodes{stargazerCount isFork languages(first:10,orderBy:{field:SIZE,direction:DESC}){edges{size node{name}}}}}
      contributionsCollection{totalCommitContributions
        contributionCalendar{weeks{contributionDays{date contributionCount}}}}}}""", u=login)
    first, now = int(u["createdAt"][:4]), datetime.now(timezone.utc).year
    years = query("query($u:String!){user(login:$u){" + " ".join(
        f'y{y}:contributionsCollection(from:"{y}-01-01T00:00:00Z",to:"{y}-12-31T23:59:59Z")'
        "{contributionCalendar{totalContributions}}" for y in range(first, now + 1)) + "}}", u=login)
    repos, langs, months = u["repositories"]["nodes"], Counter(), Counter()
    for r in repos:
        if not r["isFork"]:
            for e in r["languages"]["edges"]:
                langs[e["node"]["name"]] += e["size"]
    weeks = u["contributionsCollection"]["contributionCalendar"]["weeks"]
    for w in weeks:
        for d in w["contributionDays"]:
            months[d["date"][:7]] += d["contributionCount"]
    total = sum(langs.values()) or 1
    return {
        "stars": sum(r["stargazerCount"] for r in repos), "commits": u["contributionsCollection"]["totalCommitContributions"],
        "prs": u["pullRequests"]["totalCount"], "issues": u["issues"]["totalCount"],
        "contributed": u["repositoriesContributedTo"]["totalCount"], "repos": u["repositories"]["totalCount"],
        "contributions": sum(y["contributionCalendar"]["totalContributions"] for y in years.values()),
        "languages": [[n, round(100 * s / total, 2)] for n, s in langs.most_common(5)],
        "months": sorted(map(list, months.items())),
        "weeks": [[d["contributionCount"] for d in w["contributionDays"]] for w in weeks][-52:],
    }


def load():
    login = os.getenv("GITHUB_REPOSITORY_OWNER")
    if os.getenv("GITHUB_TOKEN") and login:
        CACHE.write_text(json.dumps(fetch(login), indent=1) + "\n")
    return json.loads(CACHE.read_text())
