#!/usr/bin/env bash
# Called by judge.sh after stock_conform.sh. Learns QNX's real serial driver
# (devc-ser8250 on the guest's second UART, fed from the host end of that UART),
# diffs it against the learned devc-pty and FIFO machines, and serves the
# learned serial table natively against held-out workflows.
set -euo pipefail
cd "$(dirname "$0")/.."
pty=${1:?supply the stock_pty output directory}
conform=$pty/conform
out=$conform/ser
mkdir "$out"
remote() { bash scripts/guest_ssh.sh "$@"; }
dir=$(remote 'mktemp -d /tmp/understudy-ser.XXXXXXXX')
remote 'pidin -p devc-ser8250 ar; ls -l /dev/ser2' | tee "$out/identity.log"
for exe in ser_pair pty_client pty_table; do
    remote "cat > '$dir/$exe' && chmod 700 '$dir/$exe'" < "guest/build/$exe"
done
timeout 300 python3 -m host.pty "$out" python3 -m host.ser_relay \
    bash scripts/guest_ssh.sh "cd '$dir' && ./ser_pair"
echo "Learned devc-ser8250 /dev/ser2: $(head -1 "$out/raw.table")"

set +e
python3 -m host.conform "$pty/raw.table" "$out/raw.table" --names devc-pty,serial | tee "$out/pty-vs-ser.log"
same=${PIPESTATUS[0]}
python3 -m host.conform "$out/raw.table" "$conform/fifo/raw.table" --names serial,fifo \
    --witness "$out/fifo-witness.json" | tee "$out/ser-vs-fifo.log"
fifo=${PIPESTATUS[0]}
set -e
[[ $same == 0 && $fifo == 1 ]]

# The learned serial table, served natively, against the driver's held-out traces.
remote "cat > '$dir/raw.table'" < "$out/raw.table"
remote "cat > '$dir/score.sh'" < scripts/pty_score.sh
cut -f1 "$out/stock-heldout.tsv" |
    timeout 60 bash scripts/guest_ssh.sh "cd '$dir' && sh score.sh" > "$out/table-heldout.tsv" 2> "$out/table.log"
cmp "$out/stock-heldout.tsv" "$out/table-heldout.tsv"
echo "Learned serial double: exact held-out traces $(wc -l < "$out/table-heldout.tsv")/8 against devc-ser8250"
echo "Serial driver  devc-pty stand-in: MATCH   FIFO stand-in: DIFFER"
