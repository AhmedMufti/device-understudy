#!/usr/bin/env bash
# Run after boot and two live table exports from run_exhibit.sh.
set -euo pipefail
cd "$(dirname "$0")/.."
run=${1:?usage: reliability.sh exhibit-directory fresh-output-directory}
out=${2:?missing output directory}
mkdir "$out"
dir=$(sed -n '2p' "$run/guest.txt")
[[ $dir =~ ^/tmp/understudy-[0-9a-f]+$ ]]
printf '| Revision | Manager | Edge order | Passed / attempted |\n|---|---|---|---:|\n' > "$out/summary.md"
for rev in A B; do
    pin=$(awk 'END{print $2}' "$run/$rev.table")
    [[ $pin =~ ^[0-9a-f]{64}$ ]]
    for manager in reference table; do
        case $manager in
            reference) server="./ref_device -r $rev" ;;
            table) server="./table_server -p $pin $rev.table" ;;
        esac
        for order in before after; do
            log="$out/$rev-$manager-$order.log"
            timeout 240 bash scripts/guest_ssh.sh "cd '$dir' && sh guest_phase.sh matrix-$order-$rev $server 2>&1" > "$log" 2>&1
            passed=$(grep -c '^pass ' "$log")
            attempted=$(grep -c '^trial ' "$log")
            [[ $passed == 50 && $attempted == 50 ]]
            printf '| %s | %s | %s | %s / %s |\n' "$rev" "$manager" "$order" "$passed" "$attempted" | tee -a "$out/summary.md"
        done
    done
done
