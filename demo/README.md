# Inside the recording

The film follows four bytes from a simulated bench instrument through an unchanged QNX client. The host builds and probes the device. An SSH shell then repeats the swap using the same booted QNX 8.0 x86-64 guest, deployed executables and learned tables. [Watch the narrated MP4](https://raw.githubusercontent.com/AhmedMufti/device-understudy/main/demo/device-understudy.mp4) · [Contact sheet](contact-sheet.jpg)

| Time | What to look for |
|---|---|
| 0:00 | Both reads succeed. The old table returns BLUE where the revised instrument returns GOLD. |
| 0:16 | Start the guest judge in WSL. Check the OS over SSH. Watch the learner distinguish four B states in 212 queries. |
| 0:44 | The guest shell runs the old table, then the B reference. Read the client hash and the two different samples. |
| 0:59 | Stop the reference. See the missing device path, the new table-server PID, the same hash, and GOLD on a fresh open. |
| 1:16 | Observe the blocked waiter wake on the table. Muting the reference trigger leaves a readable sample and a five-second timeout. |
| 1:39 | A two-edge variant needs a fifth state. The host prints the reference and table replies and the judge verdict. |
| 1:57 | Two earlier A/B campaigns passed 400 trials each. Their original per-trial records are linked below. |
| 2:08 | Repository, codelab and MIT license. |

## Source recordings

The cast timestamps come from the PTY output clock, including command echo. The guest shell uses the project's pinned SSH transport. The guest repeat has its own process IDs. The judge manifest records the earlier automated swaps in the same deployment. [Host cast](demo.cast) · [Host transcript](terminal.txt) · [Guest SSH cast](guest.cast) · [Guest transcript](guest-terminal.txt) · [Manifest](manifest.json)

The opening previews two readings from the host cast. Every terminal excerpt identifies its source, cut, playback rate or hold, and source time. The learner and wake registration shots play at 0.7×. The notification control plays at 1× through the timeout. A cut in the host command shot omits boot wait time. Colors, headings, captions and narration are editorial. The archive terminal reads the two published campaign totals. [Edit and narration](edit.json) · [Archive cast](archive.cast) · [Original campaigns](../evidence/reliability/README.md)

## Reproduce

From the repository root on Windows, with Python, Pillow, FFmpeg and the Microsoft Zira Desktop voice available, render the published edit from the included casts. The WAV tracks are generated locally.

```powershell
powershell -ExecutionPolicy Bypass -File scripts/voice_demo.ps1 "$env:TEMP/understudy-voice"
python scripts/render_terminals.py "$env:TEMP/understudy-voice" "$env:TEMP/device-understudy.mp4"
```

To make new recordings, first prepare the SDK and image. Use a fresh output directory on the Linux or WSL host. Supply the exact manifest printed by that judge when recording the SSH repeat. Fresh timings and process IDs will differ from this edit. [Build guide](../docs/BUILD.md)

```bash
film=$(mktemp -d)
python3 scripts/capture_terminals.py host "$film"
read -r -p "Paste the Evidence directory printed by the judge: " run
python3 scripts/capture_terminals.py guest "$film" --manifest "$run/manifest.json"
python3 scripts/capture_terminals.py archive "$film"
bash scripts/stop_guest.sh
```
