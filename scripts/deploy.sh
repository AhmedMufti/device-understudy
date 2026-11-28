#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
remote() { bash scripts/guest_ssh.sh "$@"; }

make -C guest all >&2
# A fresh directory keeps every deployed client and server immutable across runs.
dir=/tmp/understudy-$(python3 -c 'import secrets; print(secrets.token_hex(8))')
remote "umask 077 && mkdir '$dir'"
for exe in ref_device table_server client probe; do
    remote "cat > '$dir/$exe' && chmod 700 '$dir/$exe'" < "guest/build/$exe"
done
remote "cat > '$dir/guest_phase.sh'" < scripts/guest_phase.sh
printf '%s\n' "$dir"
