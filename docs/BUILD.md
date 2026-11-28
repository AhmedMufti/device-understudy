# Build and run Device Understudy

Gate 1 ran on QNX 8.0.0 x86-64. The saved run includes the toolchain versions, both SSH identities, live tables and native waiter results. [Gate 1 evidence](../evidence/guest/)

| Component | Configuration |
| --- | --- |
| Target OS | QNX OS 8.0, x86-64 |
| Target machine | QEMU `pc`, two virtual CPUs, 1 GiB RAM, headless serial console, software acceleration (TCG) |
| Build SDK | QNX SDP 8.0 for Linux hosts, activated non-commercial entitlement. `TODO(evidence)` Record the exact installed SDP build and package updates from QNX Software Center. |
| C toolchain | QNX `qcc -Vgcc_ntox86_64`, GNU C11 via the guest Makefile. Gate 1 selected GCC 12.2.0. |
| Host | Ubuntu 24.04 x86-64 with Bash, GNU Make, OpenSSH client, Python 3.10+, Git and QEMU. Ubuntu under WSL2 uses the same commands. Verified with Ubuntu 24.04.5 under WSL2 and QEMU 8.2.2. |

## 1. Verify the host checkout

From the repository root on Linux:

```bash
python3 -m unittest discover -s tests -v
python3 -m host.understudy judge
```

On Windows PowerShell use `python` in place of `python3`. The rehearsal requires only Python's standard library. Success ends in `Verdict  PASS` and prints the report path under `evidence/`. Its A/B reports and tables come from the host simulator.

## 2. Install the toolchain and build the guest binaries

Get a [non-commercial SDP 8.0 license](https://www.qnx.com/getqnx), install the Linux-host QNX Software Center, activate the entitlement, and install the QNX SDP 8.0 baseline with its x86-64 toolchain and runtime. The [codelab](CODELAB.md#1-install-qnx-sdp-80) walks through the license and installation screens. Use the host's Ubuntu package manager for the remaining tools:

```bash
sudo apt update
sudo apt install -y build-essential git python3 openssh-client qemu-system-x86 qemu-utils file
```

In Bash at the repository root, set `SDP` to your actual install directory if it differs, and run:

```bash
export SDP="$HOME/qnx800"
source "$SDP/qnxsdp-env.sh"
mkdir -p evidence
set -o pipefail
{ git rev-parse HEAD; qcc --version; qemu-system-x86_64 --version; } | tee evidence/toolchain.txt
make -C guest clean
make -C guest 'QCC=qcc -Vgcc_ntox86_64 -v' 2>&1 | tee evidence/guest-build.txt
file guest/build/{ref_device,table_server,client,probe}
```

The compile and link commands use `gcc_ntox86_64`, `make` exits zero, and the executable targets under `guest/build/` are x86-64 ELF binaries. Keep the verbose link output alongside `file` so the captured toolchain identifies QNX.

If `qcc` or `mkqnximage` is missing, re-source the SDP script in this terminal and check the installed packages. A missing `gcc_ntox86_64` configuration points to the x86-64 toolchain package or a mismatched SDK environment. If a guest program or rule is absent from the checkout, check the release revision and stop that target step until its sources are present.

`table_server` links OpenSSL 3 `libcrypto` for the model checksum. If `<openssl/evp.h>` or `-lcrypto` is missing, review the OpenSSL development package in the SDP. [QNX cryptography libraries](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.security.system/topic/manual/crypto_integrators.html)

## 3. Generate and boot the x86-64 QNX image

For the existing Gate 1 image, go directly to the boot command below. To create an image on another Linux host, run this once in an initialized SDK shell at the repository root. Use a private directory outside the checkout.

```bash
export UNDERSTUDY_VM="$HOME/qimg/device-understudy"
export UNDERSTUDY_KEY="$HOME/.ssh/understudy_gate1"
install -d -m 700 "$HOME/.ssh" "$UNDERSTUDY_VM"
test -f "$UNDERSTUDY_KEY" || ssh-keygen -t ed25519 -N '' -f "$UNDERSTUDY_KEY"
(
  cd "$UNDERSTUDY_VM" || exit 1
  mkdir -p local/snippets
  printf '[uid=1000 gid=1000 perms=0600] home/qnxuser/.ssh/authorized_keys=%s.pub\n' \
    "$UNDERSTUDY_KEY" > local/snippets/data_files.understudy
  mkqnximage --type=qemu --arch=x86_64 --users=root:qnxuser --ssh-ident="$UNDERSTUDY_KEY.pub" \
    --graphics=no --cpu=2 --ram=1G --build
)
```

From the repository root, start the guest. The defaults match the two paths above. To use different paths, export absolute values for `UNDERSTUDY_VM` and `UNDERSTUDY_KEY`.

```bash
bash scripts/boot_guest.sh
```

The script waits for a key-authenticated root login on `127.0.0.1:2222` and checks the SSH host key against the image builder's public key. The serial transcript is in `$HOME/qimg/device-understudy/serial.log` by default. The TCG CPU settings come from the successful Gate 1 run. The VMDK uses snapshot mode, so stopping the guest discards its session writes. After saving the run evidence on the host, run `bash scripts/stop_guest.sh`. [Boot and stop transcript](../evidence/guest/boot-stop.txt)

## 4. Verify SSH and a target executable

For the default Gate 1 paths, add this host entry to your Linux `~/.ssh/config`. Adjust the two file paths if you used overrides. The exhibit and manual SSH commands use the same alias.

```sshconfig
Host device-understudy
    HostName 127.0.0.1
    Port 2222
    User root
    IdentityFile ~/.ssh/understudy_gate1
    IdentitiesOnly yes
    UserKnownHostsFile ~/qimg/device-understudy/known_hosts
    StrictHostKeyChecking yes
```

From the repository root in the initialized SDK shell, run the smoke check.

```bash
mkdir -p evidence
set -o pipefail
QNX=(ssh -T -o BatchMode=yes device-understudy)
"${QNX[@]}" 'uname -a'
printf '%s\n' '#include <stdio.h>' 'int main(void) { puts("hello from QNX"); return 0; }' > evidence/hello.c
qcc -Vgcc_ntox86_64 -Wall -o evidence/hello evidence/hello.c
"${QNX[@]}" 'umask 077; mkdir -p /tmp/understudy && cat > /tmp/understudy/hello && chmod 700 /tmp/understudy/hello' < evidence/hello
"${QNX[@]}" 'uname -a && /tmp/understudy/hello' | tee evidence/guest-smoke.txt
```

The SSH transcript identifies QNX 8.0 on x86-64, prints `hello from QNX` and exits zero. Save the serial startup and smoke transcript from the same VM.

For `Connection refused`, check that QEMU is still running, the forward is bound, and the guest is listening on port 22. For a reset after connect, inspect `sshd`, its log and its helper programs from the serial console. For `Permission denied (publickey)`, confirm that the generated image used the matching `.pub` file and that the SSH client offers its private key. The `cat` transfer above needs only SSH and avoids an SFTP dependency. [QNX OpenSSH image troubleshooting](https://www.qnx.com/developers/docs/relnotes8.0/com.qnx.doc.release_notes/topic/8.0.2_prod_release_notes/8.0.2_networking.html)

## 5. Deploy the project

Keep the `QNX` Bash array from step 4. From the repository root:

```bash
(
  set -e
  for program in ref_device table_server client probe; do
    "${QNX[@]}" "umask 077; cat > /tmp/understudy/$program && chmod 700 /tmp/understudy/$program" \
      < "guest/build/$program"
  done
  "${QNX[@]}" 'cd /tmp/understudy && test -x ref_device && test -x table_server && test -x client && test -x probe'
)
```

The check exits zero. For a permissions or full-filesystem error, inspect the guest's `/tmp` and its mount policy. Use the [codelab](CODELAB.md#6-extend-the-manager-into-an-acquisition-device) to start and query a reference, export a live table, and replace the manager by hand.

Check the shared library resolution with `"${QNX[@]}" 'ldd /tmp/understudy/table_server'` on images that provide `ldd`. If `libcrypto.so.3` is missing, locate the matching x86-64 library with `find "$QNX_TARGET/x86_64" -name libcrypto.so.3`. With the VM stopped, add `libcrypto.so.3=<absolute SDK library path>` to `$HOME/qimg/device-understudy/local/snippets/ifs_files.understudy`, rerun the build in step 3, boot, and repeat the deploy and loader checks. The Gate 1 guest resolved `/proc/boot/libcrypto.so.3`. [QNX shared libraries](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.building/topic/config/shared_libraries.html)

## 6. Run the target exhibit

Close any foreground codelab manager first. From the repository root, use the host alias from step 4 in the initialized SDK shell.

```bash
SSH_HOST=device-understudy SSH_PORT=2222 sh scripts/run_exhibit.sh
```

The script deploys a fresh copy to the guest and prints a fresh `evidence/guest-*` directory on the host. `SSH_HOST` is the OpenSSH destination and `SSH_PORT` is the host TCP port. The guest supervisor acquires the lab device lock and retires the manager it starts at the end of each phase. The script checks the deployed client digest and runs target phases under a host timeout.

The `old-table` client prints `sample=BLUE exit=0` and the B reference and B replacement print `sample=GOLD exit=0`. The BLUE result is a regression against B's expected bytes. The client exits zero because its acquisition completed. Compare manager PID and retirement messages, `guest.txt` for the client digests and guest identity, and `A.training` and `B.training` for learning output. The `ref-wake` and `table-wake` phases should observe `POLLIN` in the waiter. The `ref-mute` phase should report waiter `TIMEOUT` with post-edge readiness `1`. A full run should exit zero and print `PASS`.

If a phase fails, open its `.stdout` and `.manager` files and the SSH smoke transcript. Check for a manager still running or another invocation holding the lab lock before retrying. For learning, compare the `.queries.jsonl` journal and `.training` file. For a wake failure, compare the registration and waiter checks with [the notification exercise](CODELAB.md#9-break-the-wakeup-without-breaking-readiness).

`TODO(evidence)` For judging, pin the clean checkout commit, the exact SDP and QEMU versions, the `mkqnximage` options, the serial startup, the verbose `qcc` build, SSH guest identity and the complete target run directory. Record the manager PIDs, the reference retirement before replacement, the client digest on each run and the observed wake and timeout. Publish sanitized evidence and the original source.
