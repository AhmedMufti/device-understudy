#!/usr/bin/env bash
# Run in the Linux/WSL host that owns the mkqnximage directory.
set -euo pipefail
case ${1-} in ''|--stop) ;; *) echo "usage: $0 [--stop]" >&2; exit 2 ;; esac
cd -- "${UNDERSTUDY_VM:-$HOME/qimg/device-understudy}"
vm=$(pwd -P)
exec 9>.understudy-vm.lock
flock -w 10 9

# QEMU daemonizes into /. Match the PID file and its open image before signaling.
pid=
if [[ -f qemu.pid ]]; then
    read -r pid < qemu.pid
    [[ $pid =~ ^[1-9][0-9]*$ ]] || { echo "Invalid $vm/qemu.pid" >&2; exit 1; }
    if [[ ! -d /proc/$pid ]]; then
        rm -- qemu.pid
        pid=
    else
        owns_image=false
        if [[ $(basename "$(readlink "/proc/$pid/exe")") == qemu-system-x86_64 ]]; then
            for fd in /proc/"$pid"/fd/*; do
                if [[ $fd -ef output/disk-qemu.vmdk ]]; then owns_image=true; break; fi
            done
        fi
        if [[ $owns_image != true ]]; then
            echo "PID $pid does not own the QEMU image in $vm" >&2
            exit 1
        fi
    fi
fi

if [[ ${1-} == --stop ]]; then
    if [[ -z $pid ]]; then echo "Guest already stopped"; exit 0; fi
    kill -TERM "$pid"
    for ((i=0; i<100; i++)); do
        if [[ ! -e qemu.pid && ! -e /proc/$pid/exe ]]; then
            echo "Stopped guest PID $pid"
            exit 0
        fi
        sleep 0.1
    done
    echo "Timed out waiting for QEMU PID $pid to exit" >&2
    exit 1
fi

key=${UNDERSTUDY_KEY:-$HOME/.ssh/understudy_gate1}
for file in output/ifs.bin output/disk-qemu.vmdk local/misc_files/ssh_host_ed25519_key.pub "$key"; do
    [[ -s $file ]] || { echo "Missing $file" >&2; exit 1; }
done
awk '{print "[127.0.0.1]:2222", $1, $2}' local/misc_files/ssh_host_ed25519_key.pub > known_hosts
if [[ -z $pid ]]; then
    qemu-system-x86_64 -name device-understudy -machine pc -accel tcg \
        -cpu max,avx=off,avx2=off,vaes=off,fma=off,f16c=off -smp 2 -m 1024 \
        -kernel output/ifs.bin -drive file=output/disk-qemu.vmdk,format=vmdk,if=ide,snapshot=on \
        -netdev user,id=n0,hostfwd=tcp:127.0.0.1:2222-:22 -device virtio-net-pci,netdev=n0 \
        -object rng-random,filename=/dev/urandom,id=rng0 -device virtio-rng-pci,rng=rng0 \
        -display none -monitor none \
        -chardev socket,id=uart,path=serial.sock,server=on,wait=off,logfile=serial.log \
        -serial chardev:uart         -chardev socket,id=uart2,path=ser2.sock,server=on,wait=off -serial chardev:uart2 -daemonize -pidfile qemu.pid 9>&-
    read -r pid < qemu.pid
fi
ssh_opts=(-o BatchMode=yes -o ConnectTimeout=2 -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes
          -o "UserKnownHostsFile=$vm/known_hosts" -i "$key" -p 2222)
deadline=$((SECONDS + 60))
while ((SECONDS < deadline)) && kill -0 "$pid" 2>/dev/null; do
    if timeout 5 ssh -nT "${ssh_opts[@]}" root@127.0.0.1 'uname -a' 2>ssh-startup.log; then
        echo "Guest ready, PID $pid, serial log $vm/serial.log"
        exit 0
    fi
    sleep 1
done
echo "Guest SSH failed. Check $vm/serial.log and $vm/ssh-startup.log" >&2
exit 1
