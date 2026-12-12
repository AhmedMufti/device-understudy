"""Shorten check_fixtures.sh output for the film. Full logs stay in the evidence directory."""
import re
import sys

LABEL = {"A": "firmware A", "B": "firmware B", "muted": "firmware A, notify trigger muted",
         "C": "firmware C (needs two edges)"}
for line in sys.stdin:
    line = line.rstrip("\n")
    m = re.match(r"python3 -m host\.understudy (check|replay) --approved \S*/(\w+\.table)", line)
    if m:
        w = re.search(r"/(\w+)\.witness\.json", line)
        if w:
            what = LABEL[w.group(1)]
        elif m.group(2) == "B.table":
            what = "firmware B, approved B"
        else:
            what = "device unplugged"
        print(f"\n$ understudy {m.group(1)} --approved {m.group(2)} --candidate /dev/understudy0   # {what}", flush=True)
        continue
    m = re.match(r"Approved \S*/(\w+\.table) SHA256=(\w{12})\w+", line)
    if m:
        print(f"Approved {m.group(1)}  pinned sha256 {m.group(2)}...", flush=True)
        continue
    if line.startswith(("Candidate /dev", "Witness ", "witness=")):
        continue
    print(line, flush=True)
