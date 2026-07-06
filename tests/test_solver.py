"""Tests for wordle_mcp.solver.

The centerpiece is `test_matches_equals_reference`: `matches()` must agree
exactly with a from-scratch implementation of Wordle's real feedback rule, for
every candidate in a sample. That pins down all the duplicate-letter edge cases
at once, which is where naive solvers go wrong.
"""

import random

from wordle_mcp.solver import (
    ABSENT,
    GREEN,
    YELLOW,
    filter_candidates,
    is_valid_word,
    load_words,
    matches,
    normalize_feedback,
    normalize_word,
    rank_candidates,
    starting_words,
)


# --------------------------------------------------------------------------- #
# Reference implementation of the true Wordle feedback rule (for testing only)
# --------------------------------------------------------------------------- #
def score_guess(answer: str, guess: str) -> str:
    fb = [ABSENT] * 5
    remaining = list(answer)
    for i in range(5):                       # greens first
        if guess[i] == answer[i]:
            fb[i] = GREEN
            remaining[remaining.index(guess[i])] = None
    for i in range(5):                       # then yellows against what's left
        if fb[i] == GREEN:
            continue
        if guess[i] in remaining:
            fb[i] = YELLOW
            remaining[remaining.index(guess[i])] = None
    return "".join(fb)


# --------------------------------------------------------------------------- #
# Explicit, human-readable cases
# --------------------------------------------------------------------------- #
def test_all_green_only_exact_word():
    assert matches("crane", "crane", "GGGGG")
    assert not matches("slate", "crane", "GGGGG")


def test_yellow_requires_letter_elsewhere():
    # guess CRANE, answer REACT: R is in the word but not position 0
    fb = score_guess("react", "crane")
    assert matches("react", "crane", fb)
    # a word without R must not survive an R-yellow
    assert not matches("moldy", "crane", fb)


def test_absent_letter_excluded():
    fb = score_guess("moldy", "crane")   # none of C,R,A,N,E in MOLDY
    assert fb == "BBBBB"
    assert matches("moldy", "crane", fb)
    assert not matches("crane", "crane", fb)


def test_duplicate_in_guess_single_in_answer():
    # Guess ALLOY (two L's), answer ANGLE (one L).
    fb = score_guess("angle", "alloy")
    # ANGLE must survive its own feedback...
    assert matches("angle", "alloy", fb)
    # ...and a word with TWO L's must be rejected, because one L came back gray.
    assert not matches("hello", "alloy", fb)


def test_duplicate_in_guess_double_in_answer():
    # Guess LLAMA vs answer LLAMA is trivial; use SASSY-style double.
    fb = score_guess("abbey", "kebab")   # answer has two B's
    assert matches("abbey", "kebab", fb)


def test_green_and_absent_same_letter():
    # Guess EERIE (three E's) against answer LEVER (two E's, one at pos matching).
    answer, guess = "lever", "eerie"
    fb = score_guess(answer, guess)
    assert matches(answer, guess, fb)


# --------------------------------------------------------------------------- #
# The property test: exact agreement with the reference over a big sample
# --------------------------------------------------------------------------- #
def test_matches_equals_reference():
    words = load_words()
    rng = random.Random(1234)
    answers = rng.sample(words, 40)
    guesses = rng.sample(words, 40)
    candidates = rng.sample(words, 500)

    for answer in answers:
        for guess in guesses:
            fb = score_guess(answer, guess)
            # the true answer always survives its own feedback
            assert matches(answer, guess, fb), (answer, guess, fb)
            # and matches() agrees with the reference for every candidate
            for cand in candidates:
                expected = score_guess(cand, guess) == fb
                assert matches(cand, guess, fb) == expected, (answer, guess, cand, fb)


def test_filter_narrows_and_keeps_answer():
    answer = "vivid"
    history = [("crane", score_guess(answer, "crane")),
               ("moldy", score_guess(answer, "moldy"))]
    result = filter_candidates(history)
    assert answer in result
    # every survivor is genuinely consistent
    for w in result:
        for g, fb in history:
            assert score_guess(w, g) == fb


# --------------------------------------------------------------------------- #
# Normalization, ranking, misc
# --------------------------------------------------------------------------- #
def test_feedback_aliases():
    assert normalize_feedback("gybbb") == "GYBBB"
    assert normalize_feedback("2100x") == "GYBBB"   # 2->G, 1->Y, 0->B, 0->B, x->B
    assert normalize_feedback("..GY_") == "BBGYB"   # . and _ are absent aliases
    assert normalize_feedback(" GGGGG ") == "GGGGG"  # surrounding whitespace ok


def test_bad_input_raises():
    for bad in ["abcd", "abcdef", "ab1de", ""]:
        try:
            normalize_word(bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"expected ValueError for {bad!r}")


def test_ranking_and_starters_nonempty():
    starters = starting_words(10)
    assert len(starters) == 10
    assert all(len(w) == 5 for w in starters)
    ranked = rank_candidates(["crane", "slate", "trace", "blimp"])
    assert set(ranked) == {"crane", "slate", "trace", "blimp"}


def test_is_valid_word():
    assert is_valid_word("crane")
    assert not is_valid_word("zzzzz")
