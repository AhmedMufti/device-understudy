"""Version 1 canonical ASCII table format. The SHA-256 covers all preceding bytes."""

import hashlib
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile

from .abi import ALPHABET, Reply, validate_reply
from .machine import Cell, Machine


MAX_BYTES = 8192
MAGIC = "DUTABLE 1"
SYMBOLS = "ALPHABET " + " ".join(ALPHABET)


def validate(machine: Machine) -> None:
    count = len(machine.rows)
    if not 1 <= count <= 8 or len(machine.pollin) != count:
        raise ValueError("invalid state count")
    if any(type(bit) is not bool for bit in machine.pollin):
        raise ValueError("invalid state readiness")
    for row in machine.rows:
        if len(row) != len(ALPHABET):
            raise ValueError("incomplete transition row")
        for symbol, cell in zip(ALPHABET, row):
            if type(cell.target) is not int or not 0 <= cell.target < count:
                raise ValueError("invalid destination")
            validate_reply(symbol, cell.reply)
            if cell.reply.pollin != machine.pollin[cell.target]:
                raise ValueError("incoming readiness disagrees with destination")


def dumps(machine: Machine) -> bytes:
    validate(machine)
    bits = "".join(str(int(bit)) for bit in machine.pollin)
    lines = [MAGIC, SYMBOLS, f"STATES {len(bits)} INITIAL 0 POLLIN {bits}"]
    for state, row in enumerate(machine.rows):
        for symbol, cell in zip(ALPHABET, row):
            r = cell.reply
            lines.append(f"{state} {symbol} {cell.target} {r.result} {r.errno or '-'} "
                         f"{r.data.hex() or '-'} {int(r.pollin)}")
    payload = ("\n".join(lines) + "\n").encode("ascii")
    return payload + f"SHA256 {hashlib.sha256(payload).hexdigest()}\n".encode("ascii")


def loads(blob: bytes, expected_hash: str | None = None) -> Machine:
    """Check framing, integrity, bounds and the entire ABI before exposing a model."""
    if len(blob) > MAX_BYTES or not blob.endswith(b"\n"):
        raise ValueError("oversized or truncated table")
    payload, separator, trailer = blob.rpartition(b"SHA256 ")
    digest = hashlib.sha256(payload).hexdigest()
    if not separator or trailer != (digest + "\n").encode("ascii"):
        raise ValueError("invalid table hash")
    if expected_hash is not None and expected_hash != digest:
        raise ValueError("table differs from pinned hash")
    lines = payload.decode("ascii").split("\n")
    if len(lines) < 4 or lines[:2] != [MAGIC, SYMBOLS] or lines[-1] != "":
        raise ValueError("invalid table header or framing")
    header = re.fullmatch(r"STATES ([1-8]) INITIAL 0 POLLIN ([01]+)", lines[2])
    if not header:
        raise ValueError("invalid state header")
    count = int(header[1])
    bits = tuple(bit == "1" for bit in header[2])
    if len(bits) != count or len(lines) != 4 + count * len(ALPHABET):
        raise ValueError("state or cell count mismatch")
    rows = []
    for state in range(count):
        row = []
        for index, symbol in enumerate(ALPHABET):
            fields = lines[3 + state * len(ALPHABET) + index].split(" ")
            if len(fields) != 7 or fields[:2] != [str(state), symbol]:
                raise ValueError("missing, duplicate or unordered cell")
            target, result, error, data, ready = fields[2:]
            if not re.fullmatch("[0-7]", target) or ready not in ("0", "1"):
                raise ValueError("invalid destination or readiness bit")
            if result not in ("0", "4", "-1", "EBUSY"):
                raise ValueError("unknown result")
            if data != "-" and not re.fullmatch("[0-9a-f]{8}", data):
                raise ValueError("invalid payload")
            reply = Reply(result if result == "EBUSY" else int(result),
                          None if error == "-" else error,
                          b"" if data == "-" else bytes.fromhex(data), ready == "1")
            row.append(Cell(int(target), reply))
        rows.append(tuple(row))
    machine = Machine(bits, tuple(rows))
    validate(machine)
    return machine


def load(path: Path, expected_hash: str | None = None) -> Machine:
    with Path(path).open("rb") as handle:
        return loads(handle.read(MAX_BYTES + 1), expected_hash)


def save(machine: Machine, path: Path) -> str:
    """Stage, reload with the pinned digest, then atomically replace the file."""
    path = Path(path)
    blob = dumps(machine)
    digest = blob.splitlines()[-1].decode("ascii").split()[1]
    staged = NamedTemporaryFile(dir=path.parent, delete=False)
    temp = Path(staged.name)
    try:
        with staged:
            staged.write(blob)
        load(temp, digest)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)
    return digest
