#!/usr/bin/env bash
# Run from the configured Linux/WSL image owner's account.
set -eo pipefail
cd "$(dirname "$0")/.."
out=${1:?supply a fresh evidence directory}
mkdir -p "$out"
source "${SDP:-$HOME/qnx800}/qnxsdp-env.sh" > "$out/sdk.log"
set -u
bash scripts/boot_guest.sh | tee "$out/boot.log"
dir=$(bash scripts/deploy.sh)
remote() { bash scripts/guest_ssh.sh "$@"; }
remote "uname -a; cd '$dir' && pwd" | tee "$out/guest.log"
for exe in probe ref_device; do
    remote "cat '$dir/$exe'" | sha256sum | sed "s/  -$/  $exe/" >> "$out/deployed.sha256"
done
pinA=b929f2305aaf3f769511ddcb5581228c12b6bef5e5537b135f04fb6390258125
pinB=4d544f095312210216f73e5e3e5b8e52ad4e7bae5b69e5a9cfe5ef0ef602f18a
decision() {
    local log=$1 expected=$2 rc=0
    shift 2
    printf '%q ' "$@" > "$log"
    printf '\n' >> "$log"
    "$@" >> "$log" 2>&1 || rc=$?
    echo "exit=$rc" >> "$log"
    cat "$log"
    [[ $rc == "$expected" ]]
}
for fixture in A B muted C; do
    opts="-r $fixture"
    [[ $fixture != muted ]] || opts='-r A -m'
    coproc HOLDER { remote "cd '$dir' && sh guest_phase.sh hold ./ref_device $opts" 2>"$out/$fixture.manager"; }
    holder=$HOLDER_PID
    read -r greeting <&"${HOLDER[0]}"
    [[ $greeting =~ ^READY\ [0-9]+$ ]]
    cli=(python3 -m host.understudy)
    target=(--probe "$dir/probe" --candidate /dev/understudy0)
    baseline=(--approved evidence/phase4/A.table --pin "$pinA")
    witness=(--witness "$out/$fixture.witness.json")
    expected=1
    [[ $fixture != A ]] || expected=0
    decision "$out/$fixture.log" "$expected" "${cli[@]}" check "${baseline[@]}" "${target[@]}" "${witness[@]}"
    if [[ $expected == 1 ]]; then
        decision "$out/$fixture.replay.log" 1 "${cli[@]}" replay "${baseline[@]}" "${target[@]}" "${witness[@]}"
    fi
    if [[ $fixture == B ]]; then
        decision "$out/B-vs-B.log" 0 "${cli[@]}" check --approved evidence/phase4/B.table --pin "$pinB" "${target[@]}"
    fi
    echo done >&"${HOLDER[1]}"
    wait "$holder"
done
decision "$out/missing.log" 2 "${cli[@]}" check "${baseline[@]}" "${target[@]}"
