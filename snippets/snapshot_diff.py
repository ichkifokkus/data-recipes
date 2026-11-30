"""Diff two snapshots of a JSON list (plain or .json.gz): added, removed and changed records.

    python snapshot_diff.py old.json.gz new.json.gz --key guid
    python snapshot_diff.py old.json.gz new.json.gz --key name --num tvl --top 10

Works with a bare list or with {"data": [...]} (the archive format: source, fetchedAt, data).
--key   field that identifies a record across days (id, guid, url, name ...)
--num   numeric field to rank changes by (absolute and relative change)
--ignore fields to leave out of the "changed" check (timestamps, counters that always move)
Exit code: 0 = no differences, 1 = differences found (handy in cron/CI).
"""
import argparse
import gzip
import json
import sys


def load(path: str) -> list:
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8") as f:
        doc = json.load(f)
    return doc["data"] if isinstance(doc, dict) and "data" in doc else doc


def index(rows: list, key: str) -> dict:
    out, dupes = {}, 0
    for r in rows:
        k = r.get(key)
        if k is None:
            continue
        dupes += k in out
        out[k] = r
    if dupes:
        print(f"warning: {dupes} duplicate values of '{key}' (last one wins)", file=sys.stderr)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("old")
    ap.add_argument("new")
    ap.add_argument("--key", required=True)
    ap.add_argument("--num")
    ap.add_argument("--ignore", nargs="*", default=[])
    ap.add_argument("--top", type=int, default=5)
    ap.add_argument("--min-base", type=float, default=0.0, help="ignore relative changes below this old value")
    a = ap.parse_args()

    old, new = index(load(a.old), a.key), index(load(a.new), a.key)
    added = sorted(new.keys() - old.keys(), key=str)
    removed = sorted(old.keys() - new.keys(), key=str)
    skip = set(a.ignore) | ({a.num} if a.num else set())
    changed = [k for k in old.keys() & new.keys()
               if {f: v for f, v in old[k].items() if f not in skip} != {f: v for f, v in new[k].items() if f not in skip}]

    print(f"old: {len(old)}  new: {len(new)}  added: {len(added)}  removed: {len(removed)}  changed (other fields): {len(changed)}")
    for label, keys in (("added", added), ("removed", removed)):
        if keys:
            print(f"\n{label} (first {a.top}):")
            for k in keys[:a.top]:
                print("  ", k)

    if a.num:
        moves = []
        for k in old.keys() & new.keys():
            o, n = old[k].get(a.num), new[k].get(a.num)
            if isinstance(o, (int, float)) and isinstance(n, (int, float)):
                moves.append((k, o, n, n - o, (n - o) / o if o and o >= a.min_base else None))
        print(f"\n{a.num}: total old {sum(m[1] for m in moves):,.0f}  new {sum(m[2] for m in moves):,.0f}")
        print(f"biggest absolute changes in {a.num}:")
        for k, o, n, d, _ in sorted(moves, key=lambda m: -abs(m[3]))[:a.top]:
            print(f"   {str(k)[:28]:28} {o:>18,.0f} -> {n:>18,.0f}  ({d:+,.0f})")
        rel = [m for m in moves if m[4] is not None]
        if rel:
            print(f"biggest relative changes (old value >= {a.min_base:,.0f}):")
            for k, o, n, _, r in sorted(rel, key=lambda m: -abs(m[4]))[:a.top]:
                print(f"   {str(k)[:28]:28} {o:>18,.0f} -> {n:>18,.0f}  ({r:+.1%})")

    return 1 if (added or removed or changed) else 0


if __name__ == "__main__":
    sys.exit(main())
