#!/bin/sh
# Guest cwd is an isolated deployment containing the frozen table and client.
set -eu
endpoint="$(pwd)/substitute"
manager=
cleanup() {
    if [ -n "$manager" ]; then kill "$manager"; wait "$manager" || :; fi
}
trap cleanup EXIT
trap 'exit 2' HUP INT TERM
ln -s "$endpoint" reader
while read -r word; do
    ./pty_table raw.table "$endpoint" </dev/null >&2 &
    manager=$!
    i=0
    until [ -c "$endpoint" ]; do
        kill -0 "$manager" && [ "$i" -lt 5 ] || exit 2
        sleep 1
        i=$((i+1))
    done
    echo "table pid=$manager reader=reader endpoint=$endpoint word=$word" >&2
    printf '%s\t' "$word"
    ./pty_client reader "$word" 3>"$endpoint"
    cleanup
    manager=
    [ ! -e "$endpoint" ]
done
