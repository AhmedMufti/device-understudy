#!/usr/bin/env bash
# Called by judge.sh after stock_pty.sh. Learns the hand-written FIFO stand-in
# from the stock QNX pipe manager, diffs it against the learned devc-pty table,
# then confirms the shortest witnesses live on both stock services.
set -euo pipefail
cd "$(dirname "$0")/.."
pty=${1:?supply the stock_pty output directory}
out=$pty/conform
mkdir "$out"
remote() { bash scripts/guest_ssh.sh "$@"; }
dir=$(remote 'mktemp -d /tmp/understudy-fifo.XXXXXXXX')
remote 'pidin -p pipe ar; pidin -p devc-pty ar' | tee "$out/identity.log"
for exe in fifo_pair pty_pair pty_client pty_table; do
    remote "cat > '$dir/$exe' && chmod 700 '$dir/$exe'" < "guest/build/$exe"
done
mkdir "$out/fifo"
timeout 120 python3 -m host.pty "$out/fifo" bash scripts/guest_ssh.sh "cd '$dir' && ./fifo_pair"
echo "Learned FIFO stand-in: $(head -1 "$out/fifo/raw.table")"

# A stock service against its own approved pin: the release gate on QNX code.
set +e
python3 -m host.conform evidence/real_target/raw.table "$pty/raw.table" \
    --names approved-pty,today-pty | tee "$out/pty-vs-approved.log"
pinned=${PIPESTATUS[0]}
python3 -m host.conform "$pty/raw.table" "$out/fifo/raw.table" --names devc-pty,fifo \
    --witness "$out/witness.json" | tee "$out/pty-vs-fifo.log"
verdict=${PIPESTATUS[0]}
set -e
[[ $pinned == 0 && $verdict == 1 ]]

# Replay both witnesses twice on each live stock service; predictions must hold.
words=$(python3 -c 'import json,sys; w=json.load(open(sys.argv[1])); print(w["shortest"], w["shortest_bytes"])' "$out/witness.json")
for svc in pty fifo; do
    printf '%s\n' $words $words | remote "cd '$dir' && ./${svc}_pair" > "$out/live-$svc.txt"
done
python3 - "$out" "$pty/raw.table" <<'EOF'
import json, sys
from host.conform import load, replay
out, pty_table = sys.argv[1], sys.argv[2]
w = json.load(open(f"{out}/witness.json"))
words = [w["shortest"], w["shortest_bytes"]] * 2
for svc, table in (("pty", load(pty_table)), ("fifo", load(f"{out}/fifo/raw.table"))):
    live = open(f"{out}/live-{svc}.txt").read().split("\n")[:4]
    for word, line in zip(words, live):
        predicted = " ".join(["0", *replay(table, word)])
        if line != predicted:
            sys.exit(f"{svc} {word}: live {line!r} != learned {predicted!r}")
print(f"Witnesses replayed twice on stock devc-pty and stock pipe: learned predictions held")
EOF
# The learned FIFO table, served natively, must also reproduce the FIFO itself.
remote "cat > '$dir/raw.table'" < "$out/fifo/raw.table"
remote "cat > '$dir/score.sh'" < scripts/pty_score.sh
cut -f1 "$out/fifo/stock-heldout.tsv" |
    timeout 60 bash scripts/guest_ssh.sh "cd '$dir' && sh score.sh" > "$out/fifo/table-heldout.tsv" 2> "$out/fifo/table.log"
cmp "$out/fifo/stock-heldout.tsv" "$out/fifo/table-heldout.tsv"
echo "Learned FIFO double: exact held-out traces $(wc -l < "$out/fifo/table-heldout.tsv")/8 against the stock pipe"
echo "Conformance  approved devc-pty: MATCH   FIFO stand-in: DIFFER (witness $out/witness.json)"
