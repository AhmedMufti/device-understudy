#!/usr/bin/env bash
# Run as the Linux owner of the prepared image and activated QNX SDK.
set -eo pipefail
cd "$(dirname "$0")/.."
parent=${1:-evidence}
mkdir -p "$parent"
export UNDERSTUDY_RUN
UNDERSTUDY_RUN=$(mktemp -d "$parent/judge-XXXXXXXX")
out=$UNDERSTUDY_RUN
mark() { python3 -c 'import time; print(time.monotonic_ns())'; }
start=$(mark)
trap 'rc=$?; if ((rc)); then printf "FAIL  exit=%s  evidence %s\n" "$rc" "$out" >&2; fi' EXIT
echo "Evidence  $out"
source "${SDP:-$HOME/qnx800}/qnxsdp-env.sh" > "$out/sdk.log"
set -u
bash scripts/boot_guest.sh | tee "$out/boot.log"
booted=$(mark)
make -BC guest all > "$out/build.log" 2>&1 || { cat "$out/build.log" >&2; exit 1; }
qcc -V > "$out/qcc.log" 2>&1
built=$(mark)
echo "Built  ref_device  table_server  client  probe  (qcc, x86-64)"
bash scripts/run_exhibit.sh | tee "$out/exhibit.log"
python3 -m host.manifest "$out" "$start" "$booted" "$built"
if [[ -t 1 || -n ${FORCE_COLOR:-} ]] && [[ -z ${NO_COLOR:-} ]]; then
    printf '\033[32;1mVerdict  PASS\033[0m\n'
else
    echo 'Verdict  PASS'
fi
echo 'Replay   python3 -m host.understudy judge --guest'
