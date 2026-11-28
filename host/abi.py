"""Observable bench ABI shared by probes, learners and table interpreters."""

from dataclasses import dataclass
from typing import Protocol


ALPHABET = ("ARM", "RESET", "EDGE_BLUE", "EDGE_GOLD", "READ")
Word = tuple[str, ...]


@dataclass(frozen=True)
class Reply:
    """Symbolic devctl return code, or read count/-1 and separate read errno."""

    result: int | str
    errno: str | None
    data: bytes
    pollin: bool

    def describe(self, symbol: str) -> str:
        call = "read" if symbol == "READ" else "devctl"
        error = f" errno={self.errno}" if self.errno else ""
        payload = f" bytes={self.data!r}" if self.data else ""
        return f"{call}={self.result}{error}{payload} POLLIN={int(self.pollin)}"


@dataclass(frozen=True)
class Trace:
    initial_pollin: bool
    replies: tuple[Reply, ...]


class Probe(Protocol):
    def query(self, word: Word, *, deadline: float) -> Trace:
        """Rewind out-of-band, run the word, and honor the monotonic deadline."""
        ...
