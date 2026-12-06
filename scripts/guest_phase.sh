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
echo "$ pidin -p $manager" >&2
pidin -p "$manager" >&2

# Require the registered waiter's own thread to be sleeping before the sender runs.
wake_trial() {
    arm=$(printf 'ARM\n' | ./probe)
    [ "$arm" = '0 - - 0' ]
    ./probe --wait >"wait-$$.log" &
    waiter=$!
    until grep -qx "notify armed pid=$waiter" "$log"; do
        kill -0 "$waiter" || { echo "missing registration pid=$waiter" >&2; return 1; }
    done
    grep -x "notify armed pid=$waiter" "$log" >&2
    while :; do
        threads=$(pidin -p "$waiter")
        if printf '%s\n' "$threads" | grep -Eq "^[[:space:]]*$waiter[[:space:]].*SIGWAITINFO"; then
            printf '%s\n' "$threads" >&2
            break
        fi
        kill -0 "$waiter" || { echo "waiter exited before blocked observation" >&2; return 1; }
    done
    snapshot=$(printf 'EDGE_BLUE\n' | ./probe)
    echo "EDGE_BLUE reply=$snapshot" >&2
    [ "$snapshot" = '0 - - 1' ]
    wait "$waiter"
    waiter=
    result=$(cat "wait-$$.log")
    echo "$mode waiter=$result post-edge-POLLIN=1"
    case "$mode/$result" in wake/POLLIN|mute/TIMEOUT) ;; *) return 1 ;; esac
    drained=$(printf 'READ\nREAD\n' | ./probe)
    echo "$drained" >&2
    [ "$drained" = '4 - 424c5545 0
-1 EAGAIN - 0' ]
}

case $action in
    hold) echo "READY $manager"; read -r release || : ;;
    learn) ./probe ;;
    acquire) ./client ;;
    reset-check)
        printf 'ARM\nEDGE_BLUE\nRESET\nREAD\n' | ./probe ;;
    qualify-check)
        printf 'ARM\nEDGE_BLUE\nREAD\nEDGE_GOLD\nREAD\n' | ./probe ;;
    stale-client)
        rc=0
        ./client || rc=$?
        [ "$rc" -eq 1 ] ;;
    wake|mute) mode=$action; wake_trial ;;
    matrix-before-*|matrix-after-*)
        case ${action##*-} in A) sample=BLUE ;; B) sample=GOLD ;; *) exit 2 ;; esac
        i=1
        while [ "$i" -le 50 ]; do
            echo "trial $i $action manager=$manager"
            case $action in
                matrix-before-*)
                    reply=$(./client)
                    echo "$reply"
                    [ "$reply" = "sample=$sample exit=0" ] ;;
                matrix-after-*) mode=wake; wake_trial ;;
            esac
            echo "pass $i"
            i=$((i+1))
        done ;;
    *) exit 2 ;;
esac
