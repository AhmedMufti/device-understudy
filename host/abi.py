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


def validate_reply(symbol: str, reply: Reply) -> None:
    """Validate one normalized fixed-width ABI reply, independent of firmware."""
    if (not isinstance(reply, Reply) or type(reply.pollin) is not bool
            or type(reply.data) is not bytes or type(reply.result) not in (str, int)):
        raise ValueError("invalid reply fields")
    if symbol == "READ":
        valid = ((reply.result == 4 and reply.errno is None and reply.data in (b"BLUE", b"GOLD"))
                 or (reply.result == -1 and reply.errno == "EAGAIN" and not reply.data))
    else:
        valid = (symbol in ALPHABET and reply.errno is None and not reply.data
                 and (reply.result == 0 or (symbol == "ARM" and reply.result == "EBUSY")))
    if not valid:
        raise ValueError(f"invalid {symbol} reply {reply!r}")
