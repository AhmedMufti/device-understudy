"""Assemble the successful guest run's manifest from its captured evidence."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

from . import export


def hashes(path):
    return {name: digest for digest, name in
            (line.split() for line in path.read_text().splitlines())}


def write_manifest(out, start, booted, built):
    identity, deployment, *checks = (out / "guest.txt").read_text().splitlines()
    deployed = hashes(out / "deployed.sha256")
    client = deployed["client"]
    for check in checks:
        if check.split()[-1] != client:
            raise ValueError(f"deployed client changed: {check}")
    phases = {}
    for path in sorted(out.glob("*.manager")):
        log = path.read_text()
        attached = re.search(r"^attached (.+) pid=(\d+) path=/dev/understudy0$", log, re.M)
        if not attached or f"retired pid={attached[2]} path absent" not in log:
            raise ValueError(f"missing manager lifecycle in {path}")
        phases[path.stem] = dict(command=attached[1], pid=int(attached[2]), retired=True)
        armed = re.search(r"^notify armed pid=(\d+)$", log, re.M)
        if armed:
            phases[path.stem]["waiter_pid"] = int(armed[1])
    tables = {}
    for rev in ("A", "B", "C"):
        path = out / f"{rev}.table"
        pin = path.read_text().splitlines()[-1].split()[1]
        export.load(path, pin)
        match = re.search(r"queries/rewinds=(\d+)  symbol operations=(\d+)  elapsed=([\d.]+)s",
                          (out / f"{rev}.training").read_text())
        tables[rev] = dict(payload_sha256=pin, file_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                           queries=int(match[1]), operations=int(match[2]), seconds=float(match[3]))
    git = shutil.which("git") or shutil.which("git.exe")
    commit = subprocess.check_output([git, "rev-parse", "HEAD"], text=True).strip() if git else None
    timings = {k: round(ns / 1e9, 3) for k, ns in
               [("boot_or_reuse", booted-start), ("build", built-booted), ("total", time.monotonic_ns()-start)]}
    manifest = dict(commit=commit, host_sources_sha256=hashes(out / "host.sha256"),
                    qnx=identity, deployment=deployment, deployed_sha256=deployed,
                    client_checked_at=[s.split()[0] for s in checks], managers=phases,
                    tables=tables, seconds=timings)
    path = out / "manifest.json"
    path.write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"Client   SHA-256 {client}")
    print(f"Swap     retired B PID {phases['B']['pid']} -> table PID {phases['replacement']['pid']}")
    print(f"Elapsed  {timings['total']:.1f}s   Manifest  {path}")


if __name__ == "__main__":
    write_manifest(Path(sys.argv[1]), *map(int, sys.argv[2:]))
