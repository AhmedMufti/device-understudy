"""Cut the submission film from a recorded judge cast and its matching guest logs."""
import argparse
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from textwrap import wrap

from render_demo import dialogue, escape


def edit(cast_path, run, matrix, output):
    rows = [json.loads(line) for line in cast_path.read_text().splitlines()]
    events = [(t, re.sub(r"\x1b\[[0-9;]*m", "", value.strip()))
              for t, kind, value in rows[1:] if kind == "o"]
    live = events[next(i for i, (_, line) in enumerate(events) if line == "$ bash scripts/judge.sh"):]
    manifest = json.loads((run / "manifest.json").read_text())

    def line(prefix):
        return next(value for _, value in live if value.startswith(prefix))

    def manager(phase):
        lines = (run / (phase + ".manager")).read_text().splitlines()
        return [x.rstrip() for x in lines if x.startswith("$ pidin") or " RECEIVE " in x]

    def client(label):
        captured = line(label)
        assert captured.endswith((run / (label + ".stdout")).read_text().strip())
        return captured

    # Reconcile the cast, manager logs and guest identity before cutting.
    swap = line("Swap ")
    for phase in ("B", "replacement"):
        assert str(manifest["managers"][phase]["pid"]) in swap
    serial = (run / "serial.log").read_text()
    assert manifest["qnx"] in serial and manifest["qnx"] == line("QNX noname")
    total = 0
    for revision in "AB":
        for kind in ("reference", "table"):
            for order in ("before", "after"):
                raw = (matrix / f"{revision}-{kind}-{order}.log").read_text()
                passed = [int(i) for i in re.findall(r"^pass (\d+)$", raw, re.M)]
                assert passed == list(range(1, 51))
                total += len(passed)

    trace = [(t, value) for t, value in live if value.startswith("Trace B")]
    # These four lines appear at their original relative times inside this scene.
    trace_rows = [(1 + t - trace[0][0], value) for t, value in trace]
    blocked = (run / "ref-mute.manager").read_text().splitlines()
    qnx_wait = next(x.strip() for x in blocked if "SIGWAITINFO" in x)
    run_id = manifest["commit"][:7]
    scenes = [
        (14, "When the bench is booked", "Same QNX client  /  recorded output",
         [(1, client("old-table")), (4, client("new-reference")), (8, client("replacement"))],
         "A shared instrument goes offline. Its firmware changed which sample it keeps. Learn its replies while it is available and CI can run the same client later."),
        (12, "Which four bytes survived?", "The client sends BLUE, then GOLD",
         [(0, client("old-table")), (2, client("new-reference")), (4, client("replacement"))],
         "Revision A keeps the first sample. Revision B keeps the latest. Both reads succeed. Only a byte check catches the old replacement returning BLUE."),
        (12, "Inside the target", "QEMU serial console and SSH  /  QNX 8.0",
         [(0, "Serial console"), (0, "Startup complete"), (2, "$ uname -a"),
          (2, manifest["qnx"]), (5, line("Built "))],
         "The host cross-compiles four programs. The probe, client and two device managers run on this x86-64 QNX guest with 1 GiB of RAM."),
        (14, "How the device teaches the learner", "Live query trace  /  revision B",
         trace_rows,
         "The probe tries short sequences and rewinds. BLUE and GOLD both look ready. Asking for a read reveals different bytes, so the learner keeps two distinct states."),
        (13, "Unplug the reference", "/dev/understudy0  /  two successive QNX processes",
         [(0, value) for value in manager("B")] +
         [(3, next(x for x in (run / "B.manager").read_text().splitlines() if x.startswith("retired")))] +
         [(5, value) for value in manager("replacement")] + [(8, client("replacement"))],
         "QNX confirms the original process exited and its pathname disappeared. A fresh open reaches the learned table. The client executable has the same hash."),
        (13, "Ready data can still strand a reader", "Native poll  /  injected notification fault",
         [(0, line("table-wake")), (3, qnx_wait), (6, line("ref-mute"))],
         "QNX shows the waiter asleep. Suppressing only the wakeup leaves data readable to another process while the waiting reader times out."),
        (15, "What if the instrument waits for two edges?", "Revision C  /  same probe and learner",
         [(0, line("After one edge")), (4, line("After two edges")),
          (7, line("Trace C  q=136"))],
         "The old table delivers a sample one edge too early. C waits for a second edge. The learner finds a fifth state and its replacement reproduces both reads."),
        (12, "How much testing did it take?", "QNX reference measurements  /  finite test suite",
         [(0, "A and B   4 states each    212 queries each    2,014 operations each"),
          (2, "C         5 states         238 queries         2,166 operations"),
          (4, "C         Active 262/262 exact     Fixed schedule 262 abstentions")],
         "With the same operation budget, the fixed query order lacked enough observations to build C. These results cover the published workflows and three simulated instruments."),
        (10, "Did the reader wake?", "Earlier A/B scored-build campaign  /  7c52f13",
         [(0, f"{total} / 400 native trials passed"), (3, "Edge before poll             200 / 200"),
          (4, "Edge after reader blocked    200 / 200")],
         "Each of the two firmware revisions ran 50 trials per ordering on each manager. The campaign checked bytes and readiness. It did not measure a timing deadline."),
        (10, "Run Device Understudy", f"Guest capture {run_id}  /  English QNX codelab in docs/CODELAB.md",
         [(0, line("Verdict ")), (0, "python3 -m host.understudy judge --guest"),
          (0, "github.com/AhmedMufti/device-understudy")],
         "Prepare the licensed QNX SDP 8.0 image using docs/BUILD.md. The command rebuilds, deploys, learns and checks all three revisions.")
    ]
    # Verify each data card against this run, including abstentions.
    for rev, counts in zip("ABC", [(212, 2014), (212, 2014), (238, 2166)]):
        table = manifest["tables"][rev]
        assert (table["queries"], table["operations"]) == counts
    scores = json.loads((run / "C.comparison.json").read_text())
    assert scores["active"]["total"]["exact"] == scores["fixed"]["total"]["abstained"] == 262
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1280
PlayResY: 720
WrapStyle: 2
[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
"""
    def style(name, font, size, color, y, bold=0):
        return (f"Style: {name},{font},{size},{color},&H0,&H0,&H0,{bold},0,0,0,"
                f"100,100,0,0,1,0,0,7,54,44,{y},1\n")

    script = [header, style("Brand", "Arial", 24, "&HCCDAC1", 34),
              style("Title", "Arial", 54, "&HFCFCFC", 82, -1),
              style("Source", "Arial", 27, "&HADCEAC", 166),
              style("Term", "Consolas", 29, "&HEDECEB", 235),
              style("Caption", "Arial", 34, "&HFCFCFC", 550),
              "[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n"]
    start = 0
    for seconds, title, source, reveals, caption in scenes:
        end = start + seconds
        for tag, value in [("Brand", "DEVICE UNDERSTUDY     /     QNX 8.0"),
                           ("Title", title), ("Source", source), ("Caption", caption)]:
            script.append(dialogue(start, end, tag, r"\N".join(wrap(escape(value), 78))))
        times = sorted({delay for delay, _ in reveals})
        for i, delay in enumerate(times):
            lines = [escape(v) for t, v in reveals if t <= delay]
            until = times[i+1] if i+1 < len(times) else seconds
            if not 0 <= delay < until <= seconds:
                raise ValueError(f"invalid cue in {title}")
            script.append(dialogue(start + delay, start + until, "Term", r"\N".join(lines)))
        start = end
    with TemporaryDirectory() as tmp:
        (Path(tmp) / "cut.ass").write_text("".join(script), encoding="utf-8")
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-n", "-f", "lavfi",
                        "-i", f"color=c=0x102126:s=1280x720:r=8:d={start}", "-vf",
                        "drawbox=x=0:y=518:w=iw:h=202:c=0x204239:t=fill,subtitles=cut.ass",
                        "-c:v", "libx264", "-threads", "2", "-crf", "18", "-pix_fmt", "yuv420p",
                        "-movflags", "+faststart", str(output.resolve())], cwd=tmp, check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("cast", "run", "matrix", "output"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    edit(args.cast, args.run, args.matrix, args.output)
