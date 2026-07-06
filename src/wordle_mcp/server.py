"""Wordle-solver MCP server (stdio transport, MCP Python SDK v1.x / FastMCP).

Exposes tools an MCP host (e.g. Claude Desktop) can call to solve Wordle:
  - suggest_words:  filter the accepted-word list against your guess history
  - starting_words: strong opening guesses
  - validate_word:  is a word accepted by Wordle?
and a resource:
  - wordle://wordlist/metadata: provenance of the bundled list
"""

from __future__ import annotations

import json

from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel, Field

from wordle_mcp import solver

mcp = FastMCP("wordle-solver")


class Guess(BaseModel):
    """One played row of Wordle."""

    word: str = Field(description="The 5-letter word you guessed, e.g. 'crane'.")
    feedback: str = Field(
        description=(
            "The 5 tile colors Wordle returned, left to right. Use "
            "G = green (correct letter, correct spot), "
            "Y = yellow (letter in the word, wrong spot), "
            "B = gray/black (letter not in the word). Example: 'BYGBB'. "
            "Digits 2/1/0 and '.'/'x'/'_' are also accepted as G/Y/B."
        )
    )


def _parse_history(guesses: list[Guess]) -> list[tuple[str, str]]:
    history: list[tuple[str, str]] = []
    for g in guesses:
        history.append((solver.normalize_word(g.word), solver.normalize_feedback(g.feedback)))
    return history


@mcp.tool()
def suggest_words(guesses: list[Guess], max_results: int = 25) -> dict:
    """Return five-letter words consistent with all your guesses so far.

    Pass every guess you've made this game together with the tile colors Wordle
    showed. Results are ranked by a positional letter-frequency heuristic (strong
    next guesses first). With no guesses, you get recommended opening words.

    Correctly handles duplicate letters: a gray tile for a letter you also got
    green/yellow means "no more copies", not "letter absent".
    """
    history = _parse_history(guesses)
    if not history:
        starters = solver.starting_words(max_results)
        return {
            "total_matches": len(solver.load_words()),
            "returned": len(starters),
            "words": starters,
            "note": "No guesses provided — these are recommended opening words.",
        }

    candidates = solver.filter_candidates(history)
    ranked = solver.rank_candidates(candidates)
    limited = ranked[: max(0, max_results)]
    return {
        "total_matches": len(candidates),
        "returned": len(limited),
        "words": limited,
        "note": (
            "Ranked by positional letter frequency among remaining candidates "
            "(a heuristic for a strong next guess, not a probability of being "
            "today's answer)."
            if candidates
            else "No accepted word matches these clues — double-check the tile colors."
        ),
    }


@mcp.tool()
def starting_words(max_results: int = 15) -> dict:
    """Suggest strong opening guesses (words rich in common, distinct letters)."""
    words = solver.starting_words(max_results)
    return {
        "returned": len(words),
        "words": words,
        "note": "Ranked by unique-letter overall frequency across the accepted list (a heuristic).",
    }


@mcp.tool()
def validate_word(word: str) -> dict:
    """Check whether a 5-letter word is accepted as a Wordle guess."""
    try:
        normalized = solver.normalize_word(word)
    except ValueError as exc:
        return {"word": word, "valid": False, "reason": str(exc)}
    return {"word": normalized, "valid": solver.is_valid_word(normalized)}


@mcp.resource("wordle://wordlist/metadata")
def wordlist_metadata() -> str:
    """Provenance of the bundled word list: source, count, checksum, retrieval date."""
    return json.dumps(solver.load_metadata(), indent=2)


def main() -> None:
    """Console-script entry point. Runs the server over stdio."""
    mcp.run()


if __name__ == "__main__":
    main()
