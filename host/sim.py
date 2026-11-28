"""Single-slot, single-reader reference instrument for the offline rehearsal."""

import time

from .abi import Reply, Trace, Word


class Bench:
    def __init__(self, revision: str = "A"):
        if revision not in ("A", "B"):
            raise ValueError(f"unknown fixture revision {revision!r}")
        self.revision = revision
        self.rewind()

    def rewind(self) -> bool:
        """Power cycle independently of the application's RESET operation."""
        self.armed = False
        self.pending: bytes | None = None
        return self.pollin

    @property
    def pollin(self) -> bool:
        return self.pending is not None

    def read(self, size: int = 4) -> Reply:
        if size == 0:
            return Reply(0, None, b"", self.pollin)
        if size != 4:
            return Reply(-1, "EINVAL", b"", self.pollin)
        if self.pending is None:
            return Reply(-1, "EAGAIN", b"", False)
        data = self.pending
        self.pending = None
        self.armed = False
        return Reply(4, None, data, False)

    def step(self, symbol: str) -> Reply:
        result = 0
        if symbol == "READ":
            return self.read()
        if symbol == "RESET":
            self.armed = False
            self.pending = None
        elif symbol == "ARM":
            if self.armed:
                result = "EBUSY"
            else:
                self.armed = True
        elif symbol in ("EDGE_BLUE", "EDGE_GOLD"):
            if self.armed and (self.pending is None or self.revision == "B"):
                self.pending = symbol[5:].encode("ascii")
        else:
            raise ValueError(f"unknown input {symbol!r}")
        return Reply(result, None, b"", self.pollin)

    def query(self, word: Word, *, deadline: float = float("inf")) -> Trace:
        if time.monotonic() >= deadline:
            raise TimeoutError("query deadline expired")
        initial = self.rewind()
        replies = tuple(self.step(symbol) for symbol in word)
        if time.monotonic() >= deadline:
            raise TimeoutError("query deadline expired")
        return Trace(initial, replies)
