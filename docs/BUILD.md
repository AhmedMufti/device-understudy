# Build and run Device Understudy

Gate 1 ran on QNX 8.0.0 x86-64. The saved run includes the toolchain versions, both SSH identities, live tables and native waiter results. [Gate 1 evidence](../evidence/guest/)

| Component | Configuration |
| --- | --- |
| Target OS | QNX OS 8.0, x86-64 |
| Target machine | QEMU `pc`, two virtual CPUs, 1 GiB RAM, headless serial console, a second UART (COM2, `/dev/ser2` under `devc-ser8250`) whose host end is the socket `ser2.sock`, software acceleration (TCG) |
| Build SDK | QNX SDP 8.0 for Linux hosts, activated non-commercial entitlement. The package-by-package Software Center update list was not captured. |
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

Close the foreground codelab manager. Run as the owner of the prepared image in Ubuntu. The judge sources the SDK, boots or reuses the managed guest, forces a fresh serial qcc build, and verifies each uploaded ELF by reading it back. The default managed connection uses the generated host key and the image owner's dedicated identity. No SSH alias or agent setup is needed for this command.

```bash
python3 -m host.understudy judge --guest
bash scripts/stop_guest.sh
```

Set `SDP`, `UNDERSTUDY_VM` and `UNDERSTUDY_KEY` if your local installation paths differ. Leave `SSH_HOST` and `SSH_PORT` unset for the managed VM. For manual deployment to a separately configured target, the low-level `scripts/deploy.sh` and `scripts/run_exhibit.sh` accept those two SSH settings.

The archived run at `7c52f13` produced the following lines from a fresh temporary clone. [Full transcript](../evidence/judge/exhibit.log) · [Manifest](../evidence/judge/manifest.json)

```text
old-table      sample=BLUE exit=0
new-reference  sample=GOLD exit=0
REGRESSION     old table returned BLUE where revision B returned GOLD
replacement    sample=GOLD exit=0
RESET fault    acknowledged reset; stale BLUE still readable
ref-mute       mute waiter=TIMEOUT post-edge-POLLIN=1
```

Each invocation writes a fresh `evidence/judge-*` directory. Use `--output DIR` to select its parent. Inspect the phase's `.manager` and `.stdout` files for process retirement, registration, blocked thread state, sender replies and client output. The manifest records the guest identity, executable and model hashes, PIDs and timings. The learner records training, fixed-schedule and scoring queries separately. A failed phase exits nonzero and leaves the run directory available for diagnosis.

To repeat the reliability campaign, keep the guest running after the judge, set `RUN` to the directory it printed and choose a new matrix directory. The script uses the two learned exports already in that guest session. A separate host timeout bounds each 50-trial cell.

```bash
bash scripts/reliability.sh "$RUN" "$RUN/matrix"
bash scripts/stop_guest.sh
python3 -m host.understudy judge --guest
```

The two boots and all eight matrix cells are available under [reliability evidence](../evidence/reliability/). The [image settings](../evidence/guest/image.txt), [serial banner](../evidence/guest/serial.log), [toolchain versions](../evidence/guest/versions.txt) and [clean build log](../evidence/judge/build.log) identify the reproduction environment.

The current guest judge also learns revision C. It checks one edge and two edges against the old B table, a fresh C reference, then the pinned C table after the reference retires. Expect `C reference=EAGAIN  C table=EAGAIN` after one edge and `reference=GOLD  table=GOLD` after two. C's fixed-order comparator has 262 abstentions at its matched budget. The offline rehearsal covers A and B. [Three-revision capture](../evidence/phase4/exhibit.log) · [Build and ELF hashes](../evidence/phase4/)
