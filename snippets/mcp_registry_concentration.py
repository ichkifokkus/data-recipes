"""Who publishes the official MCP Registry? Concentration by namespace and by source repository.

    python mcp_registry_concentration.py              # fetch all latest entries (~800 pages, a few minutes)
    python mcp_registry_concentration.py --cache registry.json   # reuse a previous download

Reads https://registry.modelcontextprotocol.io/v0.1/servers (public, no key), keeps the latest
version of each server, and prints: top-N share by namespace, by GitHub repo, per publish month,
plus how many entries have no repository / remote / package. Standard library only.
"""
import argparse
import collections
import json
import os
import re
import statistics
import urllib.parse
import urllib.request

API = "https://registry.modelcontextprotocol.io/v0.1/servers"
UA = {"User-Agent": "mcp-registry-concentration/1.0 (+https://github.com/ichkifokkus/data-recipes)"}


def fetch_all() -> list:
    out, cursor = [], None
    while True:
        q = {"limit": 100, **({"cursor": cursor} if cursor else {})}
        with urllib.request.urlopen(urllib.request.Request(f"{API}?{urllib.parse.urlencode(q)}", headers=UA), timeout=60) as r:
            page = json.load(r)
        for s in page.get("servers", []):
            sv, meta = s["server"], s.get("_meta", {}).get("io.modelcontextprotocol.registry/official", {})
            if not meta.get("isLatest", True):
                continue
            out.append({"name": sv["name"], "repo": (sv.get("repository") or {}).get("url"),
                        "remote": bool(sv.get("remotes")), "pkg": bool(sv.get("packages")),
                        "publishedAt": meta.get("publishedAt") or "", "status": meta.get("status")})
        cursor = (page.get("metadata") or {}).get("nextCursor")
        if not cursor:
            return out


def share(counter: collections.Counter, total: int, ks=(1, 3, 10, 100)) -> str:
    vals = [v for _, v in counter.most_common()]
    return "  ".join(f"top{k}: {sum(vals[:k]):,} ({sum(vals[:k]) / total:.1%})" for k in ks)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", help="JSON file to read from / write to")
    a = ap.parse_args()
    if a.cache and os.path.exists(a.cache):
        rows = json.load(open(a.cache))
    else:
        rows = fetch_all()
        if a.cache:
            json.dump(rows, open(a.cache, "w"))

    total = len(rows)
    ns = collections.Counter(r["name"].split("/")[0] for r in rows)
    repo = collections.Counter()
    for r in rows:
        m = re.match(r"https?://github\.com/([^/]+/[^/#?]+)", r["repo"] or "")
        if m:
            repo[m.group(1).lower().removesuffix(".git")] += 1

    print(f"latest entries: {total:,}   namespaces: {len(ns):,}   GitHub repos: {len(repo):,}")
    print("by namespace :", share(ns, total))
    print("by repo      :", share(repo, total))
    single = sum(1 for v in ns.values() if v == 1)
    print(f"namespaces with exactly 1 entry: {single:,} ({single / len(ns):.1%}), median entries per namespace: {statistics.median(ns.values())}")
    print(f"no repository URL: {sum(1 for r in rows if not r['repo']):,}   remote: {sum(r['remote'] for r in rows):,}   "
          f"package: {sum(r['pkg'] for r in rows):,}   neither: {sum(1 for r in rows if not r['remote'] and not r['pkg']):,}   "
          f"deprecated: {sum(1 for r in rows if r['status'] == 'deprecated'):,}")
    months = collections.Counter(r["publishedAt"][:7] for r in rows if r["publishedAt"])
    for m in sorted(months)[-6:]:
        sub = collections.Counter(r["name"].split("/")[0] for r in rows if r["publishedAt"].startswith(m))
        print(f"{m}: {months[m]:>6,} entries, top5 namespaces = {sum(v for _, v in sub.most_common(5)) / months[m]:.1%}")


if __name__ == "__main__":
    main()
