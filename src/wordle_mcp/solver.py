"""Pure Wordle-solving logic — no MCP dependency, fully unit-testable.

The only genuinely tricky part of Wordle is duplicate letters, so the matching
rule is stated explicitly:

For each distinct letter in a guess, the GREEN + YELLOW tiles set a *minimum*
number of that letter in the answer. A GRAY/ABSENT tile for that same letter
does NOT mean "letter not in the answer" — it means "no *more* copies than the
ones already marked", turning the minimum into an *exact* count.

Analogy: requesting two ocean-view rooms at a hotel with only one. The desk
confirms one and declines the other. The decline doesn't mean zero ocean-view
rooms exist — just none beyond the one you got.
"""

from __future__ import annotations

import json
from collections import Counter
from functools import lru_cache
from importlib.resources import files

# Canonical feedback symbols
GREEN = "G"   # correct letter, correct position
YELLOW = "Y"  # letter in the word, wrong position
ABSENT = "B"  # letter not in the word (subject to the duplicate rule above)

# Forgiving input aliases -> canonical symbol
_ALIASES = {
    "G": GREEN, "2": GREEN, "C": GREEN, "🟩": GREEN,
    "Y": YELLOW, "1": YELLOW, "P": YELLOW, "🟨": YELLOW,
    "B": ABSENT, "0": ABSENT, "X": ABSENT, "_": ABSENT,
    ".": ABSENT, "-": ABSENT, "⬛": ABSENT, "⬜": ABSENT,
}

WORD_LEN = 5


# --------------------------------------------------------------------------- #
# Data loading
# --------------------------------------------------------------------------- #
@lru_cache(maxsize=1)
def load_words() -> tuple[str, ...]:
    """Return the bundled, normalized word list as an immutable tuple."""
    text = files("wordle_mcp").joinpath("data/words.txt").read_text(encoding="utf-8")
    return tuple(line.strip() for line in text.splitlines() if line.strip())


@lru_cache(maxsize=1)
def load_metadata() -> dict:
    """Return provenance metadata for the bundled word list."""
    text = files("wordle_mcp").joinpath("data/words.meta.json").read_text(encoding="utf-8")
    return json.loads(text)


# --------------------------------------------------------------------------- #
# Input normalization / validation
# --------------------------------------------------------------------------- #
def normalize_word(word: str) -> str:
    w = word.strip().lower()
    if len(w) != WORD_LEN or not w.isalpha() or not w.isascii():
        raise ValueError(
            f"Guessed word must be exactly {WORD_LEN} ASCII letters; got {word!r}."
        )
    return w


def normalize_feedback(feedback: str) -> str:
    """Map a feedback pattern to a canonical 5-char G/Y/B string."""
    raw = feedback.strip().upper()
    out = []
    for ch in raw:
        if ch in _ALIASES:
            out.append(_ALIASES[ch])
        elif ch in (GREEN, YELLOW, ABSENT):
            out.append(ch)
        else:
            raise ValueError(
                f"Unrecognized feedback character {ch!r} in {feedback!r}. "
                "Use G (green/correct spot), Y (yellow/wrong spot), B (gray/absent)."
            )
    if len(out) != WORD_LEN:
        raise ValueError(
            f"Feedback must describe exactly {WORD_LEN} tiles; got {len(out)} in {feedback!r}."
        )
    return "".join(out)


# --------------------------------------------------------------------------- #
# Core matching
# --------------------------------------------------------------------------- #
def matches(word: str, guess: str, feedback: str) -> bool:
    """True if `word` is consistent with the feedback received for `guess`.

    `word`, `guess` are lowercase 5-letter strings; `feedback` is canonical G/Y/B.
    """
    need: Counter[str] = Counter()   # min occurrences implied by G/Y tiles
    capped: set[str] = set()         # letters that also got a B -> exact count

    for i in range(WORD_LEN):
        c = guess[i]
        f = feedback[i]
        if f == GREEN:
            if word[i] != c:
                return False
            need[c] += 1
        elif f == YELLOW:
            # letter is in the word but not here
            if word[i] == c or c not in word:
                return False
            need[c] += 1
        else:  # ABSENT
            # a correct-position copy would have shown GREEN, so this spot can't be c
            if word[i] == c:
                return False
            capped.add(c)

    wc = Counter(word)
    for c, n in need.items():
        if wc[c] < n:           # not enough of this letter
            return False
    for c in capped:
        if wc[c] > need[c]:     # a gray tile caps the count at the green/yellow total
            return False
    return True


def filter_candidates(guesses: list[tuple[str, str]], words=None) -> list[str]:
    """Return every word consistent with all (guess, feedback) pairs."""
    pool = words if words is not None else load_words()
    for guess, feedback in guesses:
        pool = [w for w in pool if matches(w, guess, feedback)]
    return list(pool)


# --------------------------------------------------------------------------- #
# Ranking / suggestions
# --------------------------------------------------------------------------- #
def _positional_frequencies(words) -> list[Counter]:
    freq = [Counter() for _ in range(WORD_LEN)]
    for w in words:
        for i, ch in enumerate(w):
            freq[i][ch] += 1
    return freq


def rank_candidates(candidates: list[str]) -> list[str]:
    """Rank remaining candidates by positional letter frequency within the pool.

    Heuristic, not a probability: it surfaces words built from letters that are
    common *among the words still in play*, which tend to be strong next guesses.
    """
    freq = _positional_frequencies(candidates)

    def score(w: str) -> int:
        # count each distinct letter's best positional contribution once, so a
        # word of 5 distinct common letters outranks one with repeats
        seen: set[str] = set()
        total = 0
        for i, ch in enumerate(w):
            if ch not in seen:
                total += freq[i][ch]
                seen.add(ch)
        return total

    return sorted(candidates, key=lambda w: (-score(w), w))


@lru_cache(maxsize=1)
def _starter_ranking() -> tuple[str, ...]:
    words = load_words()
    overall = Counter(ch for w in words for ch in w)

    def score(w: str) -> int:
        # unique letters only -> rewards covering many common, distinct letters
        return sum(overall[ch] for ch in set(w))

    return tuple(sorted(words, key=lambda w: (-score(w), w)))


def starting_words(limit: int = 15) -> list[str]:
    """Best opening guesses by unique-letter overall frequency (a heuristic)."""
    return list(_starter_ranking()[:max(0, limit)])


def is_valid_word(word: str) -> bool:
    return normalize_word(word) in set(load_words())
