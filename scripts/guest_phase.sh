#!/bin/sh
# Executed on QNX, with the deployed directory as cwd. Reserve stdout for the probe/client.
set -eu
action=$1
shift
path=/dev/understudy0
lock=/tmp/understudy0.exhibit.lock
manager=
waiter=
mkdir "$lock" || { echo "another exhibit owns $lock" >&2; exit 1; }
cleanup() {
    status=$?
    trap - 0 HUP INT TERM
    if [ -n "$waiter" ]; then
        kill "$waiter" 2>/dev/null || :
        wait "$waiter" 2>/dev/null || :
    fi
    if [ -n "$manager" ]; then
        kill "$manager" 2>/dev/null || :
        wait "$manager" 2>/dev/null || :
        if [ -e "$path" ]; then
            echo "$path still present after retiring manager $manager" >&2
            status=1
        else
            echo "retired pid=$manager path absent" >&2
        fi
    fi
    rmdir "$lock" || status=1
    exit "$status"
}
trap cleanup 0
trap 'exit 1' HUP INT TERM
if [ -e "$path" ]; then
    echo "$path already attached" >&2
    exit 1
fi

log=manager-$$.log
"$@" </dev/null >"$log" 2>&1 &
manager=$!
tries=0
until [ -e "$path" ]; do
    if ! kill -0 "$manager" 2>/dev/null || [ "$tries" -ge 8 ]; then
        cat "$log" >&2
        echo "manager failed to attach" >&2
        exit 1
    fi
    tries=$((tries + 1))
    sleep 1
done
echo "attached $* pid=$manager path=$path" >&2

case $action in
    learn) ./probe ;;
    acquire) ./client ;;
    wake|mute)
        arm=$(printf 'ARM\n' | ./probe)
        [ "$arm" = '0 - - 0' ]
        ./probe --wait >"wait-$$.log" &
        waiter=$!
        tries=0
        until grep -qx "notify armed pid=$waiter" "$log"; do
            if ! kill -0 "$waiter" 2>/dev/null || [ "$tries" -ge 3 ]; then
                echo "waiter did not arm" >&2
                exit 1
            fi
            tries=$((tries + 1))
            sleep 1
        done
        kill -0 "$waiter"
        grep -x "notify armed pid=$waiter" "$log" >&2
        pidin -p "$waiter" >&2
        snapshot=$(printf 'EDGE_BLUE\n' | ./probe)
        echo "EDGE_BLUE reply=$snapshot" >&2
        [ "$snapshot" = '0 - - 1' ]
        wait "$waiter"
        waiter=
        result=$(cat "wait-$$.log")
        echo "$action waiter=$result post-edge-POLLIN=1"
        case "$action/$result" in wake/POLLIN|mute/TIMEOUT) ;; *) exit 1 ;; esac
        ;;
    *) exit 2 ;;
esac
