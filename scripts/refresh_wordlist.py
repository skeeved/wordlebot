#!/usr/bin/env python3
"""Refresh the bundled Wordle word list from its public source.

Downloads the accepted-guess list from tabatkins/wordle-list, normalizes it
(lowercase, dedupe, sort, validate 5 ASCII letters), and rewrites both
`words.txt` and `words.meta.json` with a fresh checksum and timestamp.

Usage:
    python scripts/refresh_wordlist.py
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

SOURCE_NAME = "tabatkins/wordle-list"
SOURCE_URL = "https://raw.githubusercontent.com/tabatkins/wordle-list/main/words"

DATA_DIR = Path(__file__).resolve().parent.parent / "src" / "wordle_mcp" / "data"
WORDS_PATH = DATA_DIR / "words.txt"
META_PATH = DATA_DIR / "words.meta.json"


def normalize(raw: str) -> list[str]:
    words = set()
    for line in raw.splitlines():
        w = line.strip().lower()
        if not w:
            continue
        if len(w) != 5 or not w.isalpha() or not w.isascii():
            raise ValueError(f"Rejected malformed entry from source: {line!r}")
        words.add(w)
    return sorted(words)


def main() -> int:
    print(f"Downloading {SOURCE_URL} ...")
    with urllib.request.urlopen(SOURCE_URL, timeout=30) as resp:  # noqa: S310 (trusted URL)
        raw = resp.read().decode("utf-8")

    words = normalize(raw)
    body = "\n".join(words) + "\n"

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    WORDS_PATH.write_text(body, encoding="utf-8")

    sha = hashlib.sha256(body.encode("utf-8")).hexdigest()
    meta = {
        "source_name": SOURCE_NAME,
        "source_url": SOURCE_URL,
        "description": (
            "All words accepted as valid guesses by Wordle, extracted from the "
            "game's source code by the upstream maintainer."
        ),
        "retrieved_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "word_count": len(words),
        "sha256": sha,
        "normalization": (
            "lowercased, de-duplicated, sorted; every entry validated as exactly "
            "5 ASCII letters"
        ),
        "note": (
            "This is the set of ACCEPTED GUESSES. Since the NYT acquisition, the "
            "live daily-answer subset drifts and is not guaranteed to match any "
            "static list. This solver filters accepted words against clues; it "
            "does not predict the specific daily answer."
        ),
    }
    META_PATH.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")

    print(f"Wrote {len(words)} words to {WORDS_PATH}")
    print(f"sha256 = {sha}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
