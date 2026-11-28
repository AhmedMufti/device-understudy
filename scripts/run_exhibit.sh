#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
host=${SSH_HOST:-root@127.0.0.1}
port=${SSH_PORT:-2222}
remote() { ssh -T -o BatchMode=yes -o ConnectTimeout=10 -p "$port" -- "$host" "$@"; }

mkdir -p evidence
out=$(mktemp -d evidence/guest-XXXXXXXX)
echo "evidence $out"
dir=$(sh scripts/deploy.sh)
# deploy.sh emits exactly one generated absolute path.
case $dir in /tmp/understudy-*) ;; *) exit 1 ;; esac
case $dir in *[!a-zA-Z0-9/-]*) exit 1 ;; esac
base="cd '$dir' && sh guest_phase.sh"
remote "uname -a" > "$out/guest.txt"
printf '%s\n' "$dir" >> "$out/guest.txt"

digest() { python3 -c 'import hashlib, sys; print(hashlib.sha256(sys.stdin.buffer.read()).hexdigest())'; }
client_hash=$(digest < guest/build/client)
check_client() {
    remote "cat '$dir/client'" > "$out/client.copy"
    actual=$(digest < "$out/client.copy")
    rm "$out/client.copy"
    [ "$actual" = "$client_hash" ]
    echo "$label client SHA-256 $actual" >> "$out/guest.txt"
}
train() {
    rev=$1
    python3 -m host.ssh_probe "$out/$rev.table" ssh -T -o BatchMode=yes -o ConnectTimeout=10 \
        -p "$port" -- "$host" "$base learn ./ref_device -r $rev" \
        > "$out/$rev.training" 2> "$out/$rev.manager" || {
            cat "$out/$rev.manager" "$out/$rev.training" >&2
            return 1
        }
    cat "$out/$rev.manager" "$out/$rev.training"
    remote "cat > '$dir/$rev.table'" < "$out/$rev.table"
}
phase() {
    label=$1
    shift
    check_client
    # A host-side watchdog also covers a stalled open, devctl or read.
    timeout 25 ssh -T -o BatchMode=yes -o ConnectTimeout=10 -p "$port" -- "$host" \
        "$base $*" > "$out/$label.stdout" 2> "$out/$label.manager" || {
            cat "$out/$label.manager" "$out/$label.stdout" >&2
            return 1
        }
    cat "$out/$label.manager" "$out/$label.stdout"
}
pin() { awk 'END {print $2}' "$out/$1.table"; }
acquire() {
    label=$1
    expected=$2
    shift 2
    phase "$label" acquire "$@"
    [ "$(cat "$out/$label.stdout")" = "sample=$expected exit=0" ]
}

acquire reference-A BLUE ./ref_device -r A
train A
acquire old-table BLUE ./table_server -p "$(pin A)" A.table
acquire new-reference GOLD ./ref_device -r B
train B
acquire replacement GOLD ./table_server -p "$(pin B)" B.table
phase ref-wake wake ./ref_device
phase table-wake wake ./table_server -p "$(pin B)" B.table
phase ref-mute mute ./ref_device -m
echo "PASS  evidence $out"
