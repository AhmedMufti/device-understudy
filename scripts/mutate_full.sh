#!/usr/bin/env bash
# Evidence run (not part of the judge): serve every mutant that survives the
# integration workflows on QNX and run the generated suite against each one.
# Every mutant must be caught live, exactly as the learned model predicts.
set -euo pipefail
cd "$(dirname "$0")/.."
out=${1:?supply the mutate output directory written by stock_mutate.sh}
orig=${2:?supply the learned driver table}
remote() { bash scripts/guest_ssh.sh "$@"; }
dir=$(remote 'mktemp -d /tmp/understudy-mutfull.XXXXXXXX')
for exe in pty_client pty_table; do
    remote "cat > '$dir/$exe' && chmod 700 '$dir/$exe'" < "guest/build/$exe"
done
remote "cat > '$dir/score.sh'" < scripts/pty_score.sh
python3 -c "import json;print('\n'.join(json.load(open('$out/report.json'))['generated']))" > "$out/generated.words"
n=$(python3 -c "import json;print(len(json.load(open('$out/report.json'))['survivors']))")
for ((i = 0; i < n; i++)); do
    sub="$dir/f$i"
    remote "mkdir '$sub' && cd '$sub' && ln -s ../pty_client ../pty_table . && cp ../score.sh ."
    remote "cat > '$sub/raw.table'" < "$out/survivor-$i.table"
    timeout 300 bash scripts/guest_ssh.sh "cd '$sub' && sh score.sh" < "$out/generated.words" > "$out/full-$i.live.tsv" 2> "$out/full-$i.log" || true
done
python3 - "$out" "$orig" "$n" <<'EOF'
import json, sys
from host.conform import load
from host.mutate import run
out, orig, n = sys.argv[1], load(sys.argv[2]), int(sys.argv[3])
r = json.load(open(f"{out}/report.json"))
caught = 0
for i in range(n):
    s = r["survivors"][i]
    mutant = load(f"{out}/survivor-{i}.table")
    lines = open(f"{out}/full-{i}.live.tsv").read().splitlines()
    live = dict(l.split("\t", 1) for l in lines if "\t" in l)
    hit = None
    for w in r["generated"]:
        want = " ".join(["0", *run(orig, w)])
        if w not in live:  # the client refused or crashed: an observable failure
            hit = (w, "client failed"); break
        if live[w].strip() != want:
            hit = (w, live[w].strip()); break
    caught += hit is not None
    print(f"{'caught ' if hit else 'MISSED '} {s['text']}" + (f"   by {hit[0]}" if hit else ""))
print(f"Live      generated suite caught {caught}/{n} integration-suite survivors on QNX")
sys.exit(0 if caught == n else 1)
EOF
