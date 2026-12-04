"""Post a long text to X: try one long post, fall back to a numbered thread if the account can't post > 280 chars.

    python x_long_or_thread.py article.md            # dry run: shows the split, posts nothing
    python x_long_or_thread.py article.md --post     # really post (official X API v2, OAuth 1.0a)

Needs X_API_KEY, X_API_SECRET, X_ACCESS_TOKEN, X_ACCESS_TOKEN_SECRET and `pip install requests_oauthlib`.
Length is counted the way X counts it (roughly): every URL = 23 chars, most emoji = 2.
Splits on paragraphs, then lines, then sentences, then words; lines starting with "▸" or "#" open a new post.
URLs are never cut (they contain no spaces).
"""
import argparse
import os
import re
import sys
import time

LIMIT = 280
URL = re.compile(r"https?://\S+")


def x_len(text: str) -> int:
    """Approximate X's weighted length: URLs count 23, chars above U+1100 (CJK, emoji) count 2."""
    n, pos = 0, 0
    for m in URL.finditer(text):
        n += _weigh(text[pos:m.start()]) + 23
        pos = m.end()
    return n + _weigh(text[pos:])


def _weigh(s: str) -> int:
    return sum(2 if ord(c) >= 0x1100 else 1 for c in s)


LEVELS = [("\n\n", "\n\n"), ("\n", "\n"), (r"(?<=[.!?])\s+", " "), (" ", " ")]


def _units(text: str, limit: int, level: int = 0) -> list:
    """Return (piece, joiner) pairs that each fit `limit`. Paragraphs > lines > sentences > words."""
    if x_len(text) <= limit or level == len(LEVELS):
        if x_len(text) > limit:
            raise ValueError("a single word is longer than the limit")
        return [(text, "")]
    sep, joiner = LEVELS[level]
    parts = [p for p in re.split(sep, text) if p.strip()]
    out = []
    for i, part in enumerate(parts):
        sub = _units(part, limit, level + 1)
        if i:                                            # first sub-piece is joined with this level's separator
            sub[0] = (sub[0][0], joiner)
        out.extend(sub)
    return out


def split_thread(text: str, limit: int = LIMIT, number: bool = True) -> list:
    reserve = 6 if number else 0                         # room for " 10/12"
    out, cur = [], ""
    for piece, joiner in _units(text.strip(), limit - reserve):
        heading = piece.startswith(("▸", "#"))           # headings always start a new post
        cand = f"{cur}{joiner}{piece}" if cur else piece
        if cur and (heading or x_len(cand) > limit - reserve):
            out.append(cur)
            cur = piece
        else:
            cur = cand
    if cur:
        out.append(cur)
    if number and len(out) > 1:
        out = [f"{p} {i}/{len(out)}" for i, p in enumerate(out, 1)]
    return out


def post(text: str, sleep: float = 2.0) -> list:
    from requests_oauthlib import OAuth1Session
    s = OAuth1Session(*(os.environ[k] for k in ("X_API_KEY", "X_API_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_TOKEN_SECRET")))
    r = s.post("https://api.x.com/2/tweets", json={"text": text})
    if r.status_code == 201:
        return [r.json()["data"]["id"]]
    if not (r.status_code == 403 and "longer than 280" in r.text):
        raise RuntimeError(f"X said {r.status_code}: {r.text[:200]}")   # don't mask auth/rate errors as "too long"
    ids, prev = [], None
    for part in split_thread(text):
        body = {"text": part, **({"reply": {"in_reply_to_tweet_id": prev}} if prev else {})}
        r = s.post("https://api.x.com/2/tweets", json=body)
        if r.status_code != 201:
            raise RuntimeError(f"thread stopped after {len(ids)} posts: {r.status_code} {r.text[:200]}")
        prev = r.json()["data"]["id"]
        ids.append(prev)
        time.sleep(sleep)
    return ids


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--post", action="store_true")
    a = ap.parse_args()
    text = open(a.file, encoding="utf-8").read().strip()
    print(f"length {x_len(text)} (limit {LIMIT})")
    if not a.post:
        for p in split_thread(text):
            print(f"--- [{x_len(p)}]\n{p}")
        return 0
    ids = post(text)
    print("posted:", f"https://x.com/i/status/{ids[0]}", f"({len(ids)} post{'s' if len(ids) > 1 else ''})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
