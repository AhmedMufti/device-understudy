#!/usr/bin/env bash
# Called by judge.sh after boot and SDK activation.
set -euo pipefail
cd "$(dirname "$0")/.."
out=${1:?supply a new output directory}
mkdir "$out"
remote() { bash scripts/guest_ssh.sh "$@"; }
make -C guest pty > "$out/build.log" 2>&1
echo "== devc-pty: QNX's pseudo-terminal manager =="
dir=$(remote 'mktemp -d /tmp/understudy-pty.XXXXXXXX')
remote 'uname -a; pidin -p devc-pty ar' | tee "$out/identity.log"
hash_remote() { remote "cat '$dir/$1'" | sha256sum | cut -d' ' -f1; }
for exe in pty_pair pty_client pty_table; do
    remote "cat > '$dir/$exe' && chmod 700 '$dir/$exe'" < "guest/build/$exe"
    hash=$(hash_remote "$exe")
    [[ $hash == "$(sha256sum "guest/build/$exe" | cut -d' ' -f1)" ]]
    echo "$hash  $exe" >> "$out/deployed.sha256"
done
remote "cat > '$dir/score.sh'" < scripts/pty_score.sh
timeout 120 python3 -m host.pty "$out" bash scripts/guest_ssh.sh "cd '$dir' && ./pty_pair"
echo "Served    learned table by a QNX resource manager; stock pairs closed"
sha256sum "$out/raw.table" > "$out/model.sha256"
remote "cat > '$dir/raw.table'" < "$out/raw.table"
[[ $(hash_remote raw.table) == "$(cut -d' ' -f1 "$out/model.sha256")" ]]
cut -f1 "$out/stock-heldout.tsv" |
    timeout 60 bash scripts/guest_ssh.sh "cd '$dir' && sh score.sh" > "$out/table-heldout.tsv" 2> "$out/table.log"
cmp "$out/stock-heldout.tsv" "$out/table-heldout.tsv"
client=$(hash_remote pty_client)
[[ $client == "$(awk '$2=="pty_client"{print $1}' "$out/deployed.sha256")" ]]
echo "Client    same binary on stock and double, sha256 ${client:0:16}..."
echo "Held-out  devc-pty double: $(wc -l < "$out/table-heldout.tsv")/8 workflows exact"
