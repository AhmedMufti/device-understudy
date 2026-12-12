#!/usr/bin/env bash
# Called by judge.sh after stock_ser.sh. Mutation-tests the learned serial
# driver: scores the held-out integration workflows against every distinct
# single-edge driver bug, generates a suite that kills them all, then serves
# surviving mutants on QNX and checks that the integration workflows pass
# against the buggy driver while the generated witness catches it, live.
set -euo pipefail
cd "$(dirname "$0")/.."
pty=${1:?supply the stock_pty output directory}
out=$pty/conform/mutate
echo "== Mutation testing: would your tests notice a driver bug? =="
set +e
python3 -m host.mutate "$pty/conform/ser/raw.table" --name devc-ser8250 --out "$out" | tee "$out.log"
set -e
remote() { bash scripts/guest_ssh.sh "$@"; }
dir=$(remote 'mktemp -d /tmp/understudy-mut.XXXXXXXX')
for exe in pty_client pty_table; do
    remote "cat > '$dir/$exe' && chmod 700 '$dir/$exe'" < "guest/build/$exe"
done
remote "cat > '$dir/score.sh'" < scripts/pty_score.sh
# Live check on the flush and reopen survivors (the bugs a FIFO-trained suite misses).
picks=$(python3 - "$out/report.json" <<'EOF'
import json, sys
r = json.load(open(sys.argv[1]))
idx = [i for i, s in enumerate(r["survivors"]) if s["kind"] in ("flush-refused", "no-effect", "loses-queue")
       and "read" not in s["text"].split(" in ")[0]][:3]
print(" ".join(map(str, idx)))
EOF
)
for i in $picks; do
    sub="$dir/m$i"
    remote "mkdir '$sub' && cd '$sub' && ln -s ../pty_client ../pty_table . && cp ../score.sh ."
    remote "cat > '$sub/raw.table'" < "$out/survivor-$i.table"
    python3 - "$out/report.json" "$i" > "$out/m$i.words" <<'EOF'
import json, sys
r = json.load(open(sys.argv[1])); s = r["survivors"][int(sys.argv[2])]
print("\n".join(r["suite"] + [s["witness"]]))
EOF
    timeout 120 bash scripts/guest_ssh.sh "cd '$sub' && sh score.sh" < "$out/m$i.words" > "$out/m$i.live.tsv" 2> "$out/m$i.log"
    python3 - "$out" "$i" "$pty/conform/ser/raw.table" <<'EOF'
import json, sys
from host.conform import load
from host.mutate import run
out, i, orig = sys.argv[1], int(sys.argv[2]), load(sys.argv[3])
r = json.load(open(f"{out}/report.json")); s = r["survivors"][i]
mutant = load(f"{out}/survivor-{i}.table")
live = dict(line.split("\t") for line in open(f"{out}/m{i}.live.tsv").read().splitlines())
for w in r["suite"]:
    want = " ".join(["0", *run(orig, w)])
    if live[w] != want:
        sys.exit(f"mutant {i}: suite word {w} did not pass live: {live[w]!r}")
w = s["witness"]
if live[w] != " ".join(["0", *run(mutant, w)]) or live[w] == " ".join(["0", *run(orig, w)]):
    sys.exit(f"mutant {i}: witness {w} live {live[w]!r} not as predicted")
print(f"Live      bug '{s['text']}': all {len(r['suite'])} workflows pass on QNX; "
      f"witness {w} catches it")
EOF
done
echo "Verdict   integration suite: $(python3 -c "import json;r=json.load(open('$out/report.json'));print(f\"{r['suite_kills']}/{r['mutants']}\")") bugs caught   generated suite: $(python3 -c "import json;r=json.load(open('$out/report.json'));print(f\"{r['generated_kills']}/{r['mutants']} with {len(r['generated'])} workflows\")")"
