"""Record real PTY output on the prepared Linux host. Run from the checkout root."""

import argparse
import errno
import fcntl
import json
import os
from pathlib import Path
import pty
import select
import shlex
import struct
import sys
import termios
import time


def record(path, argv, prompt, commands):
    started = time.monotonic()
    with path.open("x", encoding="utf-8") as cast:
        def write(data):
            print(json.dumps(data), file=cast, flush=True)

        write(dict(version=2, width=120, height=28, timestamp=int(time.time()),
                   title=path.stem, env={"TERM": "dumb"}))
        pid, fd = pty.fork()
        if pid == 0:
            fcntl.ioctl(1, termios.TIOCSWINSZ, struct.pack("HHHH", 28, 120, 0, 0))
            os.execvpe(argv[0], argv, dict(os.environ, TERM="dumb", PS1=prompt,
                                          PYTHONUNBUFFERED="1", NO_COLOR="1"))

        def read(timeout):
            if not select.select([fd], [], [], timeout)[0]:
                raise TimeoutError(f"Waiting for {prompt}")
            try:
                chunk = os.read(fd, 65536)
            except OSError as error:
                if error.errno == errno.EIO:
                    return ""
                raise
            value = chunk.decode("ascii")
            if value:
                write([round(time.monotonic() - started, 4), "o", value])
                sys.stdout.write(value)
                sys.stdout.flush()
            return value

        try:
            for command in commands + ["exit"]:
                tail = ""
                while not tail.endswith(prompt):
                    chunk = read(180)
                    if not chunk:
                        raise RuntimeError(f"Shell ended before {command!r}")
                    tail = (tail + chunk)[-4096:]
                time.sleep(0.75)
                for char in command:
                    os.write(fd, char.encode("ascii"))
                    time.sleep(0.038)
                    # Read the PTY echo as it occurs, preserving typing timing.
                    if select.select([fd], [], [], 0)[0]:
                        read(0)
                time.sleep(0.25)
                os.write(fd, b"\n")
            while read(10):
                pass
        finally:
            os.close(fd)
            _, status = os.waitpid(pid, 0)
        if status:
            raise RuntimeError(f"{argv[0]} exited with wait status {status}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("part", choices=["host", "guest", "archive", "gate"])
    parser.add_argument("out", type=Path)
    parser.add_argument("--manifest", type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    if args.part in ("host", "archive"):
        name, command = ("demo", "python3 -m host.understudy judge --guest") if args.part == "host" else (
            "archive", "head -6 evidence/reliability/README.md")
        record(args.out / f"{name}.cast", ["bash", "--noprofile", "--norc", "--noediting", "-i"],
               "wsl$ ", [command])
        return
    if args.part == "gate":
        # Live release decisions against the booted guest: A green, B/C/muted red, missing inconclusive.
        record(args.out / "gate.cast", ["bash", "--noprofile", "--norc", "--noediting", "-i"],
               "wsl$ ", ["bash scripts/check_fixtures.sh $(mktemp -d evidence/gate-XXXXXXXX) | python3 scripts/gate_view.py"])
        return
    if args.manifest is None:
        parser.error("guest requires --manifest from the recorded judge")
    manifest = json.loads(args.manifest.read_text())
    deployment = shlex.quote(manifest["deployment"])
    prompt = "qnx# "
    remote = f"cd {deployment} && ENV=/dev/null PS1={shlex.quote(prompt)} sh -i"
    # The judge has retired every manager. Reopen the same deployment over SSH.
    commands = ["uname -a", "pwd",
                "./table_server A.table &", "pidin -p $!", "./client", "kill $!; wait",
                "./ref_device -r B &", "pidin -p $!", "openssl sha256 client", "./client", "kill $!; wait",
                "ls /dev/understudy0",
                "./table_server B.table &", "pidin -p $!", "ls -l /dev/understudy0",
                "openssl sha256 client", "./client", "kill $!; wait",
                "sh guest_phase.sh wake ./table_server B.table",
                "sh guest_phase.sh mute ./ref_device -m"]
    record(args.out / "guest.cast", ["bash", "scripts/guest_ssh.sh", remote], prompt, commands)


if __name__ == "__main__":
    main()
