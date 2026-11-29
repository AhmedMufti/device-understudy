#!/usr/bin/env bash
# Retain the original sh scripts/run_exhibit.sh entry point.
if [ -z "${BASH_VERSION:-}" ]; then exec bash "$0" "$@"; fi
set -euo pipefail
cd "$(dirname "$0")/.."
remote() { bash scripts/guest_ssh.sh "$@"; }
mkdir -p evidence
out=${UNDERSTUDY_RUN:-$(mktemp -d evidence/guest-XXXXXXXX)}
echo "evidence $out"
dir=$(sh scripts/deploy.sh)
[[ $dir =~ ^/tmp/understudy-[0-9a-f]+$ ]]
base="cd '$dir' && sh guest_phase.sh"
remote "uname -a" > "$out/guest.txt"
printf '%s\n' "$dir" >> "$out/guest.txt"

# Read back every deployed executable before either fixture is queried.
for exe in ref_device table_server client probe; do
    actual=$(remote "cat '$dir/$exe'" | sha256sum | cut -d' ' -f1)
    read -r local_hash _ < <(sha256sum "guest/build/$exe")
    [[ $actual == "$local_hash" ]]
    printf '%s  %s\n' "$actual" "$exe" >> "$out/deployed.sha256"
done
sha256sum host/*.py > "$out/host.sha256"
client_hash=$(awk '$2=="client"{print $1}' "$out/deployed.sha256")
check_client() {
    local actual
    actual=$(remote "cat '$dir/client'" | sha256sum | cut -d' ' -f1)
    [[ $actual == "$client_hash" ]]
    echo "$1 client SHA-256 $actual" >> "$out/guest.txt"
}
train() {
    local rev=$1
    echo "Learn $rev   querying the live reference"
    if ! python3 -u -m host.ssh_probe --compare "$out/$rev.table" bash scripts/guest_ssh.sh \
            "$base learn ./ref_device -r $rev" 2> "$out/$rev.manager" |
            tee "$out/$rev.training" | python3 -u -c 'import sys
for line in sys.stdin:
    if line.startswith(("Trace ", "Budget ", "Revision ", "States=")):
        print(line, end="")'; then
        cat "$out/$rev.manager" "$out/$rev.training" >&2
        return 1
    fi
    remote "cat > '$dir/$rev.table'" < "$out/$rev.table"
}
phase() {
    local label=$1
    shift
    check_client "$label"
    timeout 25 bash scripts/guest_ssh.sh "$base $*" > "$out/$label.stdout" 2> "$out/$label.manager" || {
        cat "$out/$label.manager" "$out/$label.stdout" >&2
        return 1
    }
}
pin() { awk 'END {print $2}' "$out/$1.table"; }
acquire() {
    local label=$1 expected=$2
    shift 2
    phase "$label" acquire "$@"
    printf '%-14s %s\n' "$label" "$(cat "$out/$label.stdout")"
    [[ $(cat "$out/$label.stdout") == "sample=$expected exit=0" ]]
}
acquire reference-A BLUE ./ref_device -r A
train A
acquire old-table BLUE ./table_server -p "$(pin A)" A.table
acquire new-reference GOLD ./ref_device -r B
printf 'REGRESSION     old table returned BLUE where revision B returned GOLD\n'
train B
cat "$out/B.manager"
acquire replacement GOLD ./table_server -p "$(pin B)" B.table
phase reset-good reset-check ./table_server -p "$(pin B)" B.table
phase reset-fault reset-check ./ref_device -r B -s
[[ $(cat "$out/reset-good.stdout") == $'0 - - 0\n0 - - 1\n0 - - 0\n-1 EAGAIN - 0' ]]
[[ $(cat "$out/reset-fault.stdout") == $'0 - - 0\n0 - - 1\n0 - - 1\n4 - 424c5545 0' ]]
phase stale-client stale-client ./ref_device -r B -s
[[ $(cat "$out/stale-client.stdout") == "acquisition failed exit=1" ]]
echo "RESET fault    acknowledged reset; stale BLUE still readable"
echo "Client check   $(cat "$out/stale-client.stdout") (injected fault detected)"
for label in ref-wake table-wake ref-mute; do
    case $label in
        ref-wake) phase "$label" wake ./ref_device ;;
        table-wake) phase "$label" wake ./table_server -p "$(pin B)" B.table ;;
        ref-mute) phase "$label" mute ./ref_device -m ;;
    esac
    printf '%-14s %s\n' "$label" "$(cat "$out/$label.stdout")"
done
echo "Qualification  Does the first edge make a sample readable?"
phase one-edge qualify-check ./table_server -p "$(pin B)" B.table
phase two-edge qualify-check ./ref_device -r C
[[ $(cat "$out/one-edge.stdout") == $'0 - - 0\n0 - - 1\n4 - 424c5545 0\n0 - - 0\n-1 EAGAIN - 0' ]]
[[ $(cat "$out/two-edge.stdout") == $'0 - - 0\n0 - - 0\n-1 EAGAIN - 0\n0 - - 1\n4 - 474f4c44 0' ]]
train C
phase qualified-table qualify-check ./table_server -p "$(pin C)" C.table
cmp "$out/two-edge.stdout" "$out/qualified-table.stdout"
echo "After one edge  B table=BLUE  C reference=EAGAIN  C table=EAGAIN"
echo "After two edges on C  reference=GOLD  table=GOLD"
echo "PASS  evidence $out"
