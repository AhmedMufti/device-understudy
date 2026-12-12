# Inside the recording

The film runs 2:23. Every terminal shot is a real PTY recording made on December 12, 2026 against a QNX 8.0 x86-64 guest. One recording is the one-command judge, which passed in 193 seconds, and the other is the live release gate. [Watch the narrated MP4](device-understudy.mp4) · [Contact sheet](contact-sheet.jpg)

| Time | What to look for |
|---|---|
| 0:00 | The hook. On QNX's serial driver and on `devc-pty`, write A, flush, read returns EAGAIN. On a FIFO from the `pipe` manager, the same calls return the stale A. |
| 0:12 | What Device Understudy does: it learns the device, then stands in for it or gates a release. |
| 0:23 | Live judge. `pidin` shows the stock `devc-pty`, and the learner fits seven states. The same client SHA-256 matches all eight held-out workflows on the learned table. |
| 0:38 | It learns the FIFO. `devc-pty` matches its approved pin, and the FIFO DIFFERs. The witnesses replay on the live services, and the learned FIFO double scores 8/8. |
| 0:52 | It learns the real UART driver `devc-ser8250` on `/dev/ser2`. Its machine MATCHes `devc-pty` and DIFFERs from the FIFO. The learned serial double scores 8/8. |
| 1:07 | The learned machines, drawn from their tables by `host/diagram.py`. |
| 1:21 | Live release gate. Firmware A returns exit 0. Firmware B returns exit 1 with `ARM EDGE_BLUE EDGE_GOLD READ`, expected BLUE, got GOLD. |
| 1:34 | A muted notification trigger, then firmware C, which becomes readable one edge late. Both return exit 1. |
| 1:42 | The device is unplugged. The result is INCONCLUSIVE, exit 2. |
| 1:49 | The first experiment. The old table returns BLUE where firmware B returns GOLD. `pidin` shows the reference, and the learned replacement returns GOLD after the reference exits. |
| 2:01 | CI, the clean-clone judge and the stated bounds. |
| 2:16 | Repository and license. |

## Editing notes

Every terminal shot shows its source, the cut, the playback rate or hold, and the source timestamp. Cuts skip learning and boot waits. The muted and firmware C shot plays at 0.68×, and the green/red gate shot plays at 0.41×. In the gate recording, `scripts/gate_view.py` shortens each `python3 -m host.understudy check ...` command line to `understudy check --approved A.table ...` and adds a label for the fixture. It also drops the device path and witness file lines. The full unfiltered logs are in [film/gate](../evidence/film/gate/). The cards, colors, captions and narration are editorial. The narration is a neural text-to-speech voice reading the captions. The hook card's values come from the recorded witness in [conform](../evidence/conform/witness.json).

[Judge cast](demo.cast) · [Gate cast](gate.cast) · [Edit and captions](edit.json) · [Film run manifest](manifest.json) · [Film run evidence](../evidence/film/)

## Reproduce

Record fresh casts on the prepared Linux or WSL host. Timings and process IDs will differ.

```bash
film=$(mktemp -d)
python3 scripts/capture_terminals.py host "$film"
python3 scripts/capture_terminals.py gate "$film"
bash scripts/stop_guest.sh
```

Then render on Windows with Python, Pillow, FFmpeg and `pip install edge-tts`. To use your own voice, replace any `voice-NN-M.wav` (mono, 16-bit, 22,050 Hz) with a recording of the same caption.

```powershell
python scripts/voice_neural.py "$env:TEMP/understudy-voice"
python scripts/render_terminals.py "$env:TEMP/understudy-voice" "$env:TEMP/device-understudy.mp4"
```

The 2:20 film from December 4, which covered only the bench instrument, is in the git history at commit `5b5e409`.
