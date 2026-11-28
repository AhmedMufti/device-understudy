#!/usr/bin/env bash
# Capture the actual judge stream as an asciinema v2 file and plain text.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p evidence
out=$(mktemp -d evidence/demo-XXXXXXXX)
echo "Recording to $out"
python3 - "$out" <<'PY'
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

out = Path(sys.argv[1])
started = time.monotonic()
with (out / "demo.cast").open("w") as cast, (out / "terminal.txt").open("w") as plain:
    header = dict(version=2, width=100, height=22, timestamp=int(time.time()),
                  title="Device Understudy | QNX 8.0", env={"TERM":"xterm-256color"})
    print(json.dumps(header), file=cast)

    def emit(line):
        line = line.rstrip("\r\n")
        print(line, flush=True)
        print(re.sub(r"\x1b\[[0-9;]*m", "", line), file=plain, flush=True)
        event = [round(time.monotonic() - started, 3), "o", line + "\r\n"]
        print(json.dumps(event), file=cast, flush=True)

    emit("Device Understudy | Previously captured QNX client output")
    for label in ("old-table", "new-reference"):
        sample = (Path("evidence/judge") / (label + ".stdout")).read_text().strip()
        emit(f"{label:14s} {sample}")
    emit("Both reads succeeded. The old replacement delivered the wrong four bytes.")
    time.sleep(4)
    emit("")
    emit("$ bash scripts/judge.sh")
    env = dict(os.environ, FORCE_COLOR="1")
    with subprocess.Popen(["bash", "scripts/judge.sh"], stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, env=env) as judge:
        for line in judge.stdout:
            emit(line)
            if line.startswith(("REGRESSION", "replacement ", "RESET fault", "ref-mute ")):
                time.sleep(2)
        status = judge.wait()
    if status == 0:
        emit("Reproduce this run using docs/BUILD.md. Explore the device in docs/CODELAB.md.")
    time.sleep(3)
    emit("")
sys.exit(status)
PY
echo "Terminal capture  $out/demo.cast"
