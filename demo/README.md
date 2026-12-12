# Inside the recording

The film runs 2:47. Every terminal shot is a real PTY recording made on December 12, 2026 against a QNX 8.0 x86-64 guest. One recording is the one-command judge, which passed in 194 seconds, and the other is the live release gate. [Watch the narrated MP4](device-understudy.mp4) · [Contact sheet](contact-sheet.jpg)

| Time | What to look for |
|---|---|
| 0:00 | The hook. On QNX's serial driver and on `devc-pty`, write A, flush, read returns EAGAIN. On a FIFO from the `pipe` manager, the same calls return the stale A. |
| 0:12 | Four uses: learn, stand in, gate, and test your tests. |
| 0:24 | How it works: the host learner, call sequences over SSH, and a `resmgr_attach` table server at the same path. |
| 0:38 | Live judge. `devc-pty` is learned as 7 states, and the same client binary matches 8/8 held-out workflows on the learned table. |
| 0:53 | The FIFO DIFFERs from `devc-pty`: EAGAIN against the stale `byte=A`. The witnesses replay live, and the FIFO double scores 8/8. |
| 1:07 | The real UART driver `devc-ser8250` MATCHes `devc-pty` and DIFFERs from the FIFO. The serial double scores 8/8. |
| 1:22 | The learned machines, drawn from their tables. |
| 1:36 | Mutation testing: 47 driver bugs, and the integration workflows catch 36. The surviving bugs, served live on QNX, pass the suite. The generated 14 workflows catch 47/47. |
| 1:54 | Live release gate. Firmware A returns exit 0. Firmware B returns exit 1, expected BLUE, got GOLD. |
| 2:06 | A muted notification trigger, then firmware C. Both return exit 1. |
| 2:15 | The first experiment. The reference retires, and the learned replacement returns GOLD to the unchanged client. |
| 2:25 | Scoreboard for all three services, the release gate and mutation testing. |
| 2:39 | Repository and license. |

## Editing notes

Every terminal shot shows its source, the cut, the playback rate or hold, and the source timestamp. Cuts skip learning and boot waits. The muted and firmware C shot plays at 0.68×, the green/red gate shot at 0.41×, and the mutation shot at 2.2×. In the gate recording, `scripts/gate_view.py` shortens each `python3 -m host.understudy check ...` command line to `understudy check --approved A.table ...` and adds a label for the fixture. It also drops the device path and witness file lines. The full unfiltered logs are in [film/gate](../evidence/film/gate/). The cards, colors, amber highlight boxes, captions and narration are editorial. The highlight boxes mark text the terminal actually printed and change none of it. The narration is a neural text-to-speech voice reading the captions. The hook card's values come from the recorded witness in [conform](../evidence/conform/witness.json).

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
