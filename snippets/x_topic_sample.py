"""Sample recent posts on a topic via the official X API v2 and see how attention is distributed.

    python x_topic_sample.py '"AI agents" lang:en -is:retweet -is:reply' --pages 3 --save sample.json
    python x_topic_sample.py --load sample.json          # re-analyse without spending reads

Needs X_API_KEY, X_API_SECRET, X_ACCESS_TOKEN, X_ACCESS_TOKEN_SECRET (OAuth 1.0a user context)
and `pip install requests_oauthlib`. Every returned post counts as one read against your plan.
Only aggregate numbers are printed; no handles or texts.
"""
import argparse
import datetime as dt
import json
import os
import statistics as st

URL = "https://api.x.com/2/tweets/search/recent"


def pull(query: str, pages: int) -> list:
    from requests_oauthlib import OAuth1Session
    s = OAuth1Session(*(os.environ[k] for k in ("X_API_KEY", "X_API_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_TOKEN_SECRET")))
    out, token = [], None
    for _ in range(pages):
        p = {"query": query, "max_results": 100, "tweet.fields": "created_at,public_metrics,entities,author_id",
             "expansions": "author_id", "user.fields": "public_metrics"}
        if token:
            p["next_token"] = token
        r = s.get(URL, params=p)
        r.raise_for_status()
        j = r.json()
        fol = {u["id"]: u["public_metrics"]["followers_count"] for u in j.get("includes", {}).get("users", [])}
        for t in j.get("data", []):
            out.append({"created_at": t["created_at"], "m": t["public_metrics"], "followers": fol.get(t["author_id"], 0),
                        "link": bool(t.get("entities", {}).get("urls")), "hashtag": bool(t.get("entities", {}).get("hashtags"))})
        token = j.get("meta", {}).get("next_token")
        if not token:
            break
    return out


def row(label: str, s: list) -> str:
    if not s:
        return f"{label:<22}{0:>5}"
    likes = [t["m"]["like_count"] for t in s]
    imp = [t["m"].get("impression_count", 0) for t in s]
    return (f"{label:<22}{len(s):>5}{sum(1 for x in likes if x == 0) / len(s):>9.0%}"
            f"{st.median(likes):>8g}{st.median(imp):>9g}")


def report(d: list, now: dt.datetime) -> None:
    def age(t):
        return (now - dt.datetime.fromisoformat(t["created_at"].replace("Z", "+00:00"))).total_seconds() / 60

    likes = sorted((t["m"]["like_count"] for t in d), reverse=True)
    print(f"posts: {len(d)}   span: {min(age(t) for t in d):.0f}-{max(age(t) for t in d):.0f} min old   "
          f"total likes: {sum(likes)}   top 10 posts hold {sum(likes[:10]) / max(1, sum(likes)):.0%}")
    print(f"{'group':<22}{'n':>5}{'0 likes':>9}{'med lk':>8}{'med imp':>9}")
    print(row("all", d))
    for a, b in [(0, 100), (100, 1_000), (1_000, 10_000), (10_000, 10**12)]:
        print(row(f"followers {a:,}-{'' if b > 10**9 else f'{b:,}'}", [t for t in d if a <= t["followers"] < b]))
    for k in ("link", "hashtag"):
        print(row(f"with {k}", [t for t in d if t[k]]))
        print(row(f"without {k}", [t for t in d if not t[k]]))
    for a, b in [(0, 15), (15, 30), (30, 60), (60, 10**6)]:
        print(row(f"age {a}-{b if b < 10**6 else ''} min", [t for t in d if a <= age(t) < b]))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("query", nargs="?")
    ap.add_argument("--pages", type=int, default=1, help="100 posts (= 100 reads) per page")
    ap.add_argument("--save")
    ap.add_argument("--load")
    ap.add_argument("--now", help="reference time (ISO) for --load; default: newest post")
    a = ap.parse_args()
    d = json.load(open(a.load)) if a.load else pull(a.query, a.pages)
    if a.save:
        json.dump(d, open(a.save, "w"))
    if a.now:
        now = dt.datetime.fromisoformat(a.now)
    elif a.load:
        now = max(dt.datetime.fromisoformat(t["created_at"].replace("Z", "+00:00")) for t in d)
    else:
        now = dt.datetime.now(dt.timezone.utc)
    report(d, now)


if __name__ == "__main__":
    main()
