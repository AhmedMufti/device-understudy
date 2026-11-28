"""Immutable Mealy table, with state zero as the power-on state."""

from dataclasses import dataclass

from .abi import ALPHABET, Reply, Trace, Word


@dataclass(frozen=True)
class Cell:
    target: int
    reply: Reply


@dataclass(frozen=True)
class Machine:
    pollin: tuple[bool, ...]
    rows: tuple[tuple[Cell, ...], ...]

    def predict(self, word: Word) -> Trace:
        state = 0
        replies = []
        for symbol in word:
            cell = self.rows[state][ALPHABET.index(symbol)]
            replies.append(cell.reply)
            state = cell.target
        return Trace(self.pollin[0], tuple(replies))
