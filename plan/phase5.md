# Phase 5 · YouTube upload

**Upload `demo/device-understudy.mp4` from the repository root.** In the hackathon workspace the file is `understudy/demo/device-understudy.mp4`. The narrated, captioned film runs **2:19.667**. [Download the MP4](https://github.com/AhmedMufti/device-understudy/blob/main/demo/device-understudy.mp4)

## YouTube title

Same QNX 8.0 Client, Wrong Four Bytes | Device Understudy | QNX Global Hackathon

## YouTube description

A shared instrument changes firmware. The same QNX client still exits zero, but reads BLUE when it should read GOLD. Can you catch that change when someone else has the bench?

Device Understudy learns a resettable instrument’s behavior from its public interface. A QNX resource manager then serves the learned table at the original device path. Watch us stop the reference, check that the path disappears, and run the unchanged client against the replacement. We also wake a blocked poll waiter and show what happens when we mute the trigger.

Recorded on QNX 8.0 x86-64 in QEMU with team-authored simulated instruments. The learner found four states in 212 queries on revision B and five states on a two-edge variant. Two earlier A/B reliability campaigns passed 400 of 400 trials each. The terminal footage labels cuts, playback rates and holds. English narration and captions are included.

QNX Global Hackathon · Developer Tooling & Host Tools · MIT-licensed project source

Get the source, build instructions and hands-on codelab at https://github.com/AhmedMufti/device-understudy

## YouTube tags

Device Understudy, QNX 8.0, QNX Global Hackathon, QNX SDP, QNX resource manager, embedded systems, device drivers, active automata learning, firmware testing, bench testing, continuous integration, QEMU, developer tooling

## Recording and checks

- A clean WSL checkout at `90a987e5cf0d63c962805c9edd8a65d082d2ad71` ran `python3 -m host.understudy judge --guest`. It cold-booted the 1 GiB guest, built four native programs, learned all three revisions and returned PASS in 114.402 seconds. The host test suite passed 29/29.
- The SSH terminal is a separate live repeat on that same boot and deployment. The old table returned BLUE. Reference PID 3653654 returned GOLD, then its device path disappeared. Table-server PID 3694614 restored the path and returned GOLD. The SHA-256 of the client ELF agreed before both GOLD reads. The registered table waiter woke, and the deliberately muted reference waiter timed out while the sender saw POLLIN.
- The 800 trial count comes from two earlier A/B builds. Each had eight log files with 50 numbered passes. The five-state result comes from revision C in the newly filmed judge. The campaign totals, the new run and the later interactive process IDs are identified separately in the film.
- The edit uses actual timed terminal output, offline Microsoft Zira narration and burned-in English captions. The source clock identifies excerpts. Two passages play at 0.7×, the remaining motion plays at 1×, and freeze frames say HOLD. The 125-second silent cut was replaced. It remains available in Git history.
- FFprobe verified 1920×1080 H.264, 24 fps, yuv420p and a 48 kHz AAC narration track. The MP4 metadata precedes the media for fast start. A contact sheet sampled all 15 shots. Full-size decoded frames were checked for the ELF hash, waiter result and repository URL. The final edit leaves the timeout on screen and keeps long terminal lines legible. [Contact sheet](https://github.com/AhmedMufti/device-understudy/blob/main/demo/contact-sheet.jpg) · [Casts, edit and manifest](https://github.com/AhmedMufti/device-understudy/tree/main/demo)

GitHub reported the repository as private on December 2, 2026. A signed-out check of the repository and film returned HTTP 404. The authenticated GitHub download matched the local upload file byte for byte (SHA-256 `bef3637d0e91f43442adacc4c4d61ce3fca64ca462c44c802e96f3ad379347a5`). Public access for judges, the YouTube upload and the Devpost video URL are pending.
