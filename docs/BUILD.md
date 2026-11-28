# Build and run Device Understudy

**Submission draft.** `TODO(evidence)` marks target checks awaiting a real QNX run. Expected outputs are acceptance checks.

| Component | Configuration |
| --- | --- |
| Target OS | QNX OS 8.0, x86-64 |
| Target machine | QEMU `pc`, two virtual CPUs, 1 GiB RAM, headless serial console, software acceleration (TCG) |
| Build SDK | QNX SDP 8.0 for Linux hosts, activated non-commercial entitlement. `TODO(evidence)` Record the exact installed SDP build and package updates from QNX Software Center. |
| C toolchain | QNX `qcc -Vgcc_ntox86_64`, GNU C11 via the guest Makefile. `TODO(evidence)` Record `qcc --version` and the compiler selected in the verbose target build. |
| Host | Ubuntu 24.04 x86-64 with Bash, GNU Make, OpenSSH client, Python 3.10+, Git and QEMU. Ubuntu under WSL2 uses the same commands. `TODO(evidence)` Record the working host and QEMU version. |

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

Expected · `TODO(evidence)` The compile and link commands use `gcc_ntox86_64`, `make` exits zero, and the executable targets under `guest/build/` are x86-64 ELF binaries. Keep the verbose link output alongside `file` so the captured toolchain identifies QNX.

If `qcc` or `mkqnximage` is missing, re-source the SDP script in this terminal and check the installed packages. A missing `gcc_ntox86_64` configuration points to the x86-64 toolchain package or a mismatched SDK environment. If a guest program or rule is absent from the checkout, check the release revision and stop that target step until its sources are present.

`table_server` links OpenSSL 3 `libcrypto` for the model checksum. If `<openssl/evp.h>` or `-lcrypto` is missing, review the OpenSSL development package in the SDP. [QNX cryptography libraries](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.security.system/topic/manual/crypto_integrators.html)

## 3. Generate and boot the x86-64 QNX image

Use a private directory outside the checkout. In the VM terminal, with the SDP environment sourced:

```bash
mkdir -p "$HOME/.ssh" "$HOME/understudy-vm"
test -f "$HOME/.ssh/qnx_demo" || ssh-keygen -t ed25519 -N '' -f "$HOME/.ssh/qnx_demo"
cd "$HOME/understudy-vm"
mkqnximage --type=qemu --arch=x86_64 --ssh-ident="$HOME/.ssh/qnx_demo.pub" --build
test -s output/ifs.bin && qemu-img info output/disk-qemu.vmdk
set -o pipefail
qemu-system-x86_64 -machine pc -accel tcg -cpu max -smp 2 -m 1024 \
  -kernel output/ifs.bin -drive file=output/disk-qemu.vmdk,format=vmdk,if=ide \
  -netdev user,id=n0,hostfwd=tcp:127.0.0.1:2222-:22 -device virtio-net-pci,netdev=n0 \
  -object rng-random,filename=/dev/urandom,id=rng0 -device virtio-rng-pci,rng=rng0 \
  -display none -monitor none -serial stdio 2>&1 | tee serial.log
```

Expected · `TODO(evidence)` `mkqnximage` produces a boot IFS and VMDK, and QEMU displays the QNX startup banner and serial console. Leave the VM running. The SSH forward binds to the host loopback address. Keep the generated image, private key, SDK files and license state local. [QNX image builder](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/m/mkqnximage.html), [QNX headless QEMU example](https://qnx.software/en/blog/2026/setting-up-qnx-build-pipelines-in-open-source-repositories)

If the image layout differs, inspect the generated `output/` files and image settings with `mkqnximage --options`. If QEMU reports that the forward cannot bind, close the earlier lab VM that owns TCP 2222 or choose a free port and update every SSH command consistently. For a boot failure, start with `serial.log` and the reported disk format.

## 4. Verify SSH and a target executable

In a second Bash terminal at the repository root:

```bash
export SDP="$HOME/qnx800"
source "$SDP/qnxsdp-env.sh"
ssh -o IdentitiesOnly=yes -i "$HOME/.ssh/qnx_demo" -p 2222 root@127.0.0.1 'uname -a'
```

On first contact, compare the displayed SSH host key fingerprint against the guest's host public key via the serial console, then accept it. For an ED25519 host key, use `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` on the console if the guest image provides `ssh-keygen`.

```bash
mkdir -p evidence
set -o pipefail
QNX=(ssh -T -o BatchMode=yes -o IdentitiesOnly=yes -i "$HOME/.ssh/qnx_demo" -p 2222 root@127.0.0.1)
printf '%s\n' '#include <stdio.h>' 'int main(void) { puts("hello from QNX"); return 0; }' > evidence/hello.c
qcc -Vgcc_ntox86_64 -Wall -o evidence/hello evidence/hello.c
"${QNX[@]}" 'umask 077; mkdir -p /tmp/understudy && cat > /tmp/understudy/hello && chmod 700 /tmp/understudy/hello' < evidence/hello
"${QNX[@]}" 'uname -a && /tmp/understudy/hello' | tee evidence/guest-smoke.txt
```

Expected · `TODO(evidence)` The SSH transcript identifies QNX 8.0 on x86-64, prints `hello from QNX` and exits zero. Save the serial startup and smoke transcript from the same VM.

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

Expected · `TODO(evidence)` The check exits zero. For a permissions or full-filesystem error, inspect the guest's `/tmp` and its mount policy. Use the [codelab](CODELAB.md#6-extend-the-manager-into-an-acquisition-device) to start and query a reference, export a live table, and replace the manager by hand.

Check the shared library resolution with `"${QNX[@]}" 'ldd /tmp/understudy/table_server'` on images that provide `ldd`. If `libcrypto.so.3` is missing, locate the matching x86-64 library with `find "$QNX_TARGET/x86_64" -name libcrypto.so.3`. With the VM stopped, add `libcrypto.so.3=<absolute SDK library path>` to `$HOME/understudy-vm/local/snippets/ifs_files.understudy`, rerun the build in step 3, boot, and repeat the deploy and loader checks. `TODO(evidence)` Record the resolved guest library path. [QNX shared libraries](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.building/topic/config/shared_libraries.html)

## 6. Run the target exhibit

Close any foreground codelab manager first. From the repository root, with the SDP environment sourced and the VM running, load the guest SSH identity. Use a new agent if you do not have one in this Bash session:

```bash
test -n "${SSH_AUTH_SOCK:-}" || eval "$(ssh-agent -s)"
ssh-add "$HOME/.ssh/qnx_demo"
SSH_HOST=root@127.0.0.1 SSH_PORT=2222 sh scripts/run_exhibit.sh
```

The script deploys a fresh copy to the guest and prints a fresh `evidence/guest-*` directory on the host. `SSH_HOST` is the OpenSSH destination and `SSH_PORT` is the host TCP port. The guest supervisor acquires the lab device lock and retires the manager it starts at the end of each phase. The script checks the deployed client digest and runs target phases under a host timeout.

Expected · `TODO(evidence)` The `old-table` client prints `sample=BLUE exit=0` and the B reference and B replacement print `sample=GOLD exit=0`. The BLUE result is a regression against B's expected bytes. The client exits zero because its acquisition completed. Compare manager PID and retirement messages, `guest.txt` for the client digests and guest identity, and `A.training` and `B.training` for learning output. The `ref-wake` and `table-wake` phases should observe `POLLIN` in the waiter. The `ref-mute` phase should report waiter `TIMEOUT` with post-edge readiness `1`. A full run should exit zero and print `PASS`.

If a phase fails, open its `.stdout` and `.manager` files and the SSH smoke transcript. Check for a manager still running or another invocation holding the lab lock before retrying. For learning, compare the `.queries.jsonl` journal and `.training` file. For a wake failure, compare the registration and waiter checks with [the notification exercise](CODELAB.md#9-break-the-wakeup-without-breaking-readiness).

`TODO(evidence)` For judging, pin the clean checkout commit, the exact SDP and QEMU versions, the `mkqnximage` options, the serial startup, the verbose `qcc` build, SSH guest identity and the complete target run directory. Record the manager PIDs, the reference retirement before replacement, the client digest on each run and the observed wake and timeout. Publish sanitized evidence and the original source.
