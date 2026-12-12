# Teach a QNX device when to wake a reader

Start in the repository root on Ubuntu 24.04 or Ubuntu under WSL2. You need basic C and shell skills, an authorized myQNX account and the Linux-host SDK. Use a second Bash terminal for a foreground manager. Sections 1 through 4 prepare the host and guest. Skip to section 5 when you already have a working Gate 1 environment, an initialized SDK shell, the SSH alias and a temporary lab directory.

You will publish a device pathname from a user-space process, observe how an acquisition client sees bytes and readiness, then use Device Understudy to learn and replace a simulated instrument between fresh client opens.

## 1. Install QNX SDP 8.0

1. Sign in to myQNX, request the free non-commercial SDP 8.0 entitlement, and accept and deploy the license in the myQNX License Manager. [Get QNX](https://www.qnx.com/getqnx)
2. Download **QNX Software Center for Linux Hosts**. Put the downloaded installer in your Ubuntu home directory. Make it executable and run it as your ordinary user. Replace the filename on the first line with the one you downloaded. [QNX Software Center downloads](https://www.qnx.com/download/group.html?programid=29178)

   ```bash
   installer="$HOME/qnx-setup-2.0.4-202501021438-linux.run"
   chmod u+x "$installer"
   "$installer"
   ```

3. Launch Software Center, sign in with the entitled account, activate the deployed key, and use **Add Installation** to install **QNX Software Development Platform 8.0** (`com.qnx.qnx800`). Select the Linux-host baseline and keep the dependencies for the x86-64 compiler, target runtime and image tools. Review the package and cache size before installing. Set the destination to `~/qnx800`. [QNX SDP installation guide](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.qnxsdp.quickstart/topic/install_host.html), [QNX on WSL2](https://qnx.software/en/blog/2026/using-qnx-sdp-with-wsl2-on-windows)

   ```bash
   source "$HOME/qnx800/qnxsdp-env.sh"
   qcc --version
   qcc -V
   command -v mkqnximage
   ```

**Observed.** Gate 1 selected `12.2.0,gcc_ntox86_64` and generated the x86-64 image. [Compiler versions](../evidence/guest/versions.txt) · [Image build](../evidence/guest/image.txt)

**Troubleshooting.** If the license is absent, check that it was accepted and deployed to the account used by Software Center. If the GUI fails under WSL, check WSLg and the Java dependencies in the vendor guide. If `qcc` is missing, source `qnxsdp-env.sh` from the actual install directory. Check both Ubuntu and Windows free space if using WSL2.

## 2. Cross-compile a QNX executable

Install the Ubuntu dependencies in [Build step 2](BUILD.md#2-install-the-toolchain-and-build-the-guest-binaries). Then build a smoke executable with the x86-64 target selected explicitly:

```bash
source "$HOME/qnx800/qnxsdp-env.sh"
LAB=$(mktemp -d)
printf '%s\n' '#include <stdio.h>' 'int main(void) { puts("hello from QNX"); return 0; }' > "$LAB/hello.c"
qcc -Vgcc_ntox86_64 -Wall -o "$LAB/hello" "$LAB/hello.c"
file "$LAB/hello"
```

**Observed.** The compiler exits zero and `file` reports a 64-bit x86-64 ELF. Keep this Bash session open so `$LAB` stays defined.

**Troubleshooting.** If the target configuration is missing, check the SDK component list and `qcc -V`. If Ubuntu reports an interpreter or executable format error when you launch `hello` locally, deploy it in step 4 and run it inside QNX.

## 3. Boot QNX on x86-64 QEMU

In the VM terminal, source `~/qnx800/qnxsdp-env.sh` and execute [Build step 3](BUILD.md#3-generate-and-boot-the-x86-64-qnx-image). That recipe embeds a dedicated SSH public key with `mkqnximage --type=qemu --arch=x86_64`, then boots the generated IFS and disk with QEMU. The helper runs the VM in the background.

**Observed.** The serial log records `Startup complete` and `QNX noname 8.0.0`. The boot helper prints `Guest ready` after SSH succeeds. QEMU forwards host TCP port 2222 on loopback to guest port 22.

**Troubleshooting.** If QEMU exits early, inspect `serial.log`, confirm both image files exist, and check whether another process already owns port 2222. If boot text never reaches the console, compare the IFS and storage arguments with the generated image settings.

## 4. Deploy over SSH

In your build terminal, make the first `ssh` connection and verify its host key as described in [Build step 4](BUILD.md#4-verify-ssh-and-a-target-executable). Then deploy the executable built in step 2:

```bash
QNX=(ssh -T -o BatchMode=yes device-understudy)
"${QNX[@]}" 'umask 077; mkdir -p /tmp/understudy && cat > /tmp/understudy/hello && chmod 700 /tmp/understudy/hello' < "$LAB/hello"
"${QNX[@]}" 'uname -a && /tmp/understudy/hello'
```

**Observed.** `uname` identifies the QNX 8.0 x86-64 guest and the executable prints `hello from QNX` and exits zero. [Guest output](../evidence/guest/hello.txt)

**Troubleshooting.** A refused connection calls for a check of the host forward and the guest SSH service. An authentication failure calls for a check of the key pair. The SSH stdin copy works on images without the SCP SFTP subsystem.

## 5. Write a read-only resource manager

Write the following to `$LAB/lab_device.c`. Follow the path from `resmgr_attach()` to `read_lab()`. The resource manager gets an open-control block (`ocb`) for each open. Use its offset to return `BLUE` once, then EOF. The pointer passed to `_RESMGR_PTR` refers to static storage that remains valid for the reply.

```c
#include <sys/iofunc.h>
#include <sys/dispatch.h>
#include <sys/stat.h>
#include <errno.h>
#include <stdio.h>

static char sample[] = "BLUE";

static int read_lab(resmgr_context_t *ctp, io_read_t *msg, iofunc_ocb_t *ocb)
{
    int status = iofunc_read_verify(ctp, msg, ocb, NULL);
    if (status != EOK)
        return status;
    if ((msg->i.xtype & _IO_XTYPE_MASK) != _IO_XTYPE_NONE)
        return ENOSYS;
    if (ocb->offset < 0)
        return EINVAL;

    size_t count = _IO_READ_GET_NBYTES(msg);
    size_t offset = (size_t)ocb->offset;
    size_t length = sizeof(sample) - 1;
    if (offset >= length || count == 0) {
        _IO_SET_READ_NBYTES(ctp, 0);
        return EOK;
    }
    if (count > length - offset)
        count = length - offset;
    ocb->offset += count;
    _IO_SET_READ_NBYTES(ctp, count);
    return _RESMGR_PTR(ctp, sample + offset, count);
}

int main(void)
{
    resmgr_connect_funcs_t connect;
    resmgr_io_funcs_t io;
    iofunc_attr_t attr;

    dispatch_t *dispatch = dispatch_create();
    if (!dispatch) {
        perror("dispatch_create");
        return 1;
    }
    iofunc_func_init(_RESMGR_CONNECT_NFUNCS, &connect, _RESMGR_IO_NFUNCS, &io);
    io.read = read_lab;
    iofunc_attr_init(&attr, S_IFCHR | 0444, NULL, NULL);
    if (resmgr_attach(dispatch, NULL, "/dev/understudy-lab", _FTYPE_ANY, 0,
                      &connect, &io, &attr) == -1) {
        perror("resmgr_attach");
        return 1;
    }
    dispatch_context_t *ctx = dispatch_context_alloc(dispatch);
    if (!ctx) {
        perror("dispatch_context_alloc");
        return 1;
    }
    puts("serving /dev/understudy-lab");
    fflush(stdout);
    for (;;) {
        dispatch_context_t *next = dispatch_block(ctx);
        if (!next) {
            if (errno == EINTR)
                continue;
            perror("dispatch_block");
            return 1;
        }
        ctx = next;
        dispatch_handler(ctx);
    }
}
```

Build and launch it. This SSH session stays attached to the manager:

```bash
qcc -Vgcc_ntox86_64 -std=gnu11 -Wall -Wextra -o "$LAB/lab_device" "$LAB/lab_device.c"
"${QNX[@]}" 'cat > /tmp/understudy/lab_device && chmod 700 /tmp/understudy/lab_device' < "$LAB/lab_device"
ssh -tt -o BatchMode=yes device-understudy \
  'exec /tmp/understudy/lab_device'
```

Run `cat` twice from another Bash terminal. Each invocation opens a fresh descriptor:

```bash
ssh -o BatchMode=yes device-understudy \
  'cat /dev/understudy-lab && printf "\n" && cat /dev/understudy-lab && printf "\n"'
```

**Observed.** The manager prints `serving /dev/understudy-lab`, both fresh opens returned `BLUE`, and the path disappeared after retirement. [Lab transcript](../evidence/judge/codelab.log) Press Ctrl+C in the manager's SSH terminal to stop it. A new `cat` should then fail to open the pathname.

**Troubleshooting.** If `resmgr_attach()` fails with a permission error, check the guest process's pathspace ability and image policy. If `cat` keeps reading, check that the handler increments `ocb->offset` and subsequently replies with a zero-byte read. If the name is missing, read the launch terminal for a dispatch or attachment error. [QNX read handler](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.getting_started/topic/s1_resmgr_io_read.html), [QNX pathname attachment](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.getting_started/topic/s1_resmgr_resmgr_attach.html)

## 6. Extend the manager into an acquisition device

Compare your read-only manager with the bench implementation. Read [`guest/device.h`](../guest/device.h) for the controls, [`guest/ref_device.c`](../guest/ref_device.c) for state, and [`guest/server.c`](../guest/server.c) for the QNX handlers. The reader opens the device in nonblocking mode. A separate writable descriptor delivers edges. Both opens share the instrument state.

1. Follow `_IO_DEVCTL` into `on_devctl()`. ARM prepares a capture, RESET drops it, and EDGE can populate a single four-byte slot. Repeated ARM returns the `devctl()` code `EBUSY`. The lab-only REWIND has its own command so learning can independently restore power-on state.
2. Follow `_IO_READ` into `on_read()`. A four-byte read consumes a pending sample. An empty slot means `read()` returns `-1` with `errno=EAGAIN`. Zero-length and unsupported sizes leave the slot alone.
3. Follow `_IO_NOTIFY` into `on_notify()`. `iofunc_notify()` takes `_NOTIFY_COND_INPUT` as a bit in its current-readiness mask. After committing an empty-to-readable transition, `iofunc_notify_trigger()` takes `IOFUNC_NOTIFY_INPUT` as the input watch-list index. Closing a descriptor cleans up its registrations. [QNX notification example](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.resmgr/topic/messages_Sample_IO_NOTIFY.html)

[Build the guest programs](BUILD.md#2-install-the-toolchain-and-build-the-guest-binaries) and [deploy the four project binaries](BUILD.md#5-deploy-the-project). Use an extra Bash terminal for the reference. Start B and leave that session open:

```bash
ssh -tt -o BatchMode=yes device-understudy \
  'printf "reference_pid=%s\n" "$$"; exec /tmp/understudy/ref_device -r B'
```

In the build terminal, predict the two READ replies and the readiness bit immediately after RESET. Then send this independent exercise to the guest probe:

```bash
printf '%s\n' REWIND ARM EDGE_BLUE RESET READ ARM EDGE_BLUE EDGE_GOLD READ READ \
  | "${QNX[@]}" /tmp/understudy/probe
```

**Observed.** `INITIAL 0` is the power-on reply. The RESET reply is `0 - - 0` and the next READ returns `-1 EAGAIN - 0`. The first READ after reacquiring returns `4 - 474f4c44 0` (`GOLD` in ASCII hex). The duplicate READ again returns `-1 EAGAIN - 0`. The last column is the post-call readiness snapshot.

**Troubleshooting.** If the probe cannot open the device, inspect the reference launch terminal for attachment failure and check `ls -l /dev/understudy0` over SSH. A `424c5545` (`BLUE`) result after the two edges calls for checking that the reference was started with `-r B`. A valid readiness snapshot by itself does not indicate that a waiting process received a wakeup.

## 7. Learn the live device

Keep revision B running. Start a fresh learning directory and give the host learner the SSH command for one persistent probe. The learner rewinds between queries and sends known operations. Pick two prefixes that leave the slot readable, `ARM EDGE_BLUE` and `ARM EDGE_GOLD`. Predict which one-symbol suffix tells them apart.

```bash
mkdir -p evidence
RUN=$(mktemp -d "$PWD/evidence/codelab-XXXXXX")
set -o pipefail
python3 -m host.ssh_probe "$RUN/B.table" "${QNX[@]}" /tmp/understudy/probe \
  | tee "$RUN/learn-B.txt"
sed -n '1,3p' "$RUN/B.table"
grep -n ' READ ' "$RUN/B.table"
tail -n 1 "$RUN/B.table"
```

**Observed.** The captured B learner used 212 queries and 2,014 symbols, discovered four states, and reported zero challenge counterexamples. It prints observations that distinguish states, and saves `B.table` and `B.queries.jsonl`. READ reveals the pending bytes. Inspect the `DUTABLE 1` header, the state readiness bits, and one READ cell. The adjacent row fields are source state, operation, destination state, result, errno, hex bytes, and post-call readiness. The trailer pins the SHA-256 of the payload preceding the trailer.

**Troubleshooting.** If the learner reports an invalid reply or reaches its budget, stop other clients and repeat the same short word against an idle, rewound reference. Check SSH and the probe with the command in step 6. Treat an inconclusive run as a stop for the swap.

## 8. Replace the reference and reopen the same pathname

Run the unchanged acquisition client once against B and hash the deployed ELF over SSH. The client exercises reset with data pending, a late edge, reacquisition with BLUE then GOLD, and a duplicate read. `set -o pipefail` makes an SSH failure fail the hash pipeline.

```bash
"${QNX[@]}" /tmp/understudy/client
"${QNX[@]}" 'cat /tmp/understudy/client' | sha256sum | tee "$RUN/client-before.txt"
```

Stop the reference with Ctrl+C in its launch terminal. Confirm its session ended, note its PID from step 6, and verify that the process and pathname are gone before uploading the replacement:

```bash
read -r -p 'Stopped reference PID: ' REFERENCE_PID
[[ $REFERENCE_PID =~ ^[1-9][0-9]*$ ]] && \
  "${QNX[@]}" "if kill -0 $REFERENCE_PID 2>/dev/null; then exit 1; fi; test ! -e /dev/understudy0 && echo 'device path absent'" && \
  "${QNX[@]}" 'umask 077; cat > /tmp/understudy/B.table' < "$RUN/B.table" && \
  printf 'Use this run directory in the other terminal: %s\n' "$RUN"
```

In the terminal where the reference ran, enter the printed run directory when prompted. Leave the table server in the foreground:

```bash
read -r -p 'Codelab run directory: ' RUN
PIN=$(awk '$1 == "SHA256" {print $2}' "$RUN/B.table")
[[ $PIN =~ ^[0-9a-f]{64}$ ]] && \
  ssh -tt -o BatchMode=yes device-understudy \
    "printf 'table_pid=%s\n' \"\$\$\"; exec /tmp/understudy/table_server -p $PIN /tmp/understudy/B.table"
```

Back in the build terminal:

```bash
set -o pipefail
"${QNX[@]}" 'ls -l /dev/understudy0 && /tmp/understudy/client'
"${QNX[@]}" 'cat /tmp/understudy/client' | sha256sum | tee "$RUN/client-after.txt"
cmp "$RUN/client-before.txt" "$RUN/client-after.txt"
```

**Observed.** The first and second client runs both return `sample=GOLD exit=0`, their SHA-256 checks agree, and the replacement PID differs from the stopped reference PID. The pathname was absent between the two servers. This lab swaps managers between client runs and each client opens the path afresh.

**Troubleshooting.** If the path never disappears, stop and verify which process owns the device. If the table server refuses to attach, compare the uploaded table to the export and check the pinned payload digest. If the second client times out or returns different bytes, keep both traces and locate the first different operation before retrying. Press Ctrl+C in the table server terminal when you finish.

## 9. Break the wakeup without breaking readiness

Predict what changes when you suppress only the `iofunc_notify_trigger()` call. In [Build step 6](BUILD.md#6-run-the-target-exhibit), run the exhibit against the same guest. It learns both revisions and then runs `probe --wait` controls with the normal reference, learned table and muted reference. Use the fresh evidence directory printed by the run:

```bash
read -r -p 'Path to the evidence/judge-* directory: ' RUN
for phase in ref-wake table-wake ref-mute; do
  printf '\n%s\n' "$phase"
  cat "$RUN/$phase.manager" "$RUN/$phase.stdout"
done
```

**Observed.** In the normal controls the waiting probe completes with `POLLIN`. With the reference's `-m` switch, the edge still makes the sample readable and a separate probe sees `post-edge-POLLIN=1`, while the waiter times out. Inspect the pre-edge registration in the guest manager log. The supervisor captured the registered waiter in `SIGWAITINFO` with `pidin -p "$waiter"` before sending the edge. Find that row in each manager log. [QNX `pidin`](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/p/pidin.html)

**Troubleshooting.** If the muted waiter wakes, verify `-m` actually reached the active manager and the waiter registered on an empty slot. If both waiters time out, inspect the empty-to-readable transition in `guest/server.c` and check for notification errors or unexpected poll flags. If the snapshot itself sees no data, troubleshoot ARM and EDGE before diagnosing a wakeup.

For a follow-up exercise, change the reference's coalescing policy, rebuild and redeploy the reference, then repeat steps 6–8 in a fresh run directory. Predict which READ cell changes for `ARM EDGE_BLUE EDGE_GOLD READ`. Check the first divergent prefix and compare the model's predicted bytes to the new reference before swapping.

**Prediction for the optional edit.** Changing B to keep the first edge makes that READ return BLUE and changes the learned table digest. If the table still predicts GOLD, confirm you rebuilt the reference you deployed, selected revision B on launch, and saved the new table to a fresh directory.

## 10. Measure how much the query order matters

Run `python3 -m host.understudy judge --guest`. Watch for the READ suffix at query 84. At that point both histories are readable. READ reveals whether the pending bytes are BLUE or GOLD. At query 110 the learner has a complete candidate and begins checking challenges.

Open `B.comparison.json` from the printed run directory. Each schedule spent 2,014 symbol operations. The active candidate was available after 334, while the fixed breadth-first schedule needed observations through operation 830 to reconstruct the same table. Both scored 262/262 on fresh reference transcripts. Compare the rewind counts and the unseen subsets before interpreting the operation figures. [B results](../evidence/judge/B.comparison.json)

Inspect `reset-good.stdout` and `reset-fault.stdout` side by side. After ARM and EDGE_BLUE, both managers acknowledge RESET. The learned B table clears POLLIN and READ returns EAGAIN. The injected stale-reset fault leaves POLLIN set and READ returns four old bytes. The unchanged acquisition client reports `acquisition failed exit=1` against that fault. [Healthy reset](../evidence/judge/reset-good.stdout) · [Fault](../evidence/judge/reset-fault.stdout) · [Client](../evidence/judge/stale-client.stdout)

## 11. Find a state you cannot see with a single poll

In revision C the first edge qualifies the input and the second makes a sample readable. Predict the read after each edge in `ARM EDGE_BLUE READ EDGE_GOLD READ`. Compare all three runs side by side. The columns show the old B table, C firmware and the replacement learned from C.

```bash
paste "$RUN/one-edge.stdout" "$RUN/two-edge.stdout" "$RUN/qualified-table.stdout"
```

Read row two's last field in each column. The B table already has POLLIN=1. Both C runs still have POLLIN=0, yet the next edge will make them readable. Row three therefore returns BLUE on B and EAGAIN on C. The last C read returns four bytes, hex `474f4c44` (GOLD). Find the fifth state and its READ witness in the training log, then check the fixed schedule's abstention count. [C trace](../evidence/phase4/C.training) · [Scores](../evidence/phase4/C.comparison.json)

## 12. Catch a test double that lies about a stock QNX service

So far every device was one we wrote. Now point the same idea at two services that ship with QNX 8.0. `pty_client` opens a reader without blocking and runs a word of operations. A and B write one byte through descriptor 3, R reads one byte, F calls `tcflush(fd, TCIFLUSH)` and O closes the reader and opens it again. It prints the return code, errno, byte and POLLIN after each operation. `pty_pair` gives it a fresh pseudo-terminal from `devc-pty` for each word. `fifo_pair` gives it a FIFO from the stock `pipe` manager. Build both workers and copy them to the guest.

```bash
make -C guest pty
dir=$(bash scripts/guest_ssh.sh 'mktemp -d /tmp/lab.XXXXXX')
for exe in pty_pair fifo_pair pty_client; do
  bash scripts/guest_ssh.sh "cat > $dir/$exe && chmod 700 $dir/$exe" < guest/build/$exe
done
```

Predict what `AFR` (write A, flush, read) returns on each service, then run it.

```bash
echo AFR | bash scripts/guest_ssh.sh "cd $dir && ./pty_pair"
echo AFR | bash scripts/guest_ssh.sh "cd $dir && ./fifo_pair"
```

On `devc-pty` the flush returns 0 and the read returns `EAGAIN`. On the FIFO the flush fails with `ENOTTY` and the read returns the stale `A`. Do not hard-code that. Let the learner find it. This command learns both services from fresh queries, diffs the two machines and replays the shortest witnesses live:

```bash
out=$(mktemp -d)
bash scripts/stock_pty.sh "$out/pty"
bash scripts/stock_conform.sh "$out/pty"
python3 -m host.diagram "$out/pty/conform/fifo/raw.table" --title "My FIFO" > fifo.svg
```

Open `fifo.svg` and find the red `ENOTTY` loops. Then run `bash scripts/stock_ser.sh "$out/pty"`. It learns QNX's real UART driver `devc-ser8250` on `/dev/ser2`, fed from the host end of the guest's second serial line, and confirms that the pty is a faithful double of it while the FIFO is not. Then edit one row of `$out/pty/raw.table` and run `python3 -m host.conform evidence/real_target/raw.table "$out/pty/raw.table"`. The approved pin now exits 1 and names the shortest word that reaches your edit. [Diff](../host/conform.py) · [FIFO worker](../guest/fifo_pair.c) · [Captured run](../evidence/conform/)
