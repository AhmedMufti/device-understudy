"""Render record_demo.sh's line-oriented asciinema v2 capture with English captions."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import textwrap


def caption(line, previous):
    # Captions follow observed phase events. Terminal text stays in source order.
    if line.startswith("Device Understudy"):
        return "The previous run found a regression. The same client read BLUE from its replacement and GOLD from revision B."
    if line.startswith("$ bash"):
        return "Live run. The judge starts or reuses a 1 GiB QNX guest, builds four executables with qcc and checks the deployed bytes."
    if line.startswith("Learn "):
        return "The learner starts from an empty table. Its only device observations come from calls through a guest probe over SSH."
    if "suffix=READ" in line:
        return "Two histories leave the device readable. Appending READ distinguishes the four bytes waiting in each state."
    if line.startswith("States="):
        return "Four states survived the challenge queries. A fixed breadth-first query schedule now gets the same symbol budget."
    if line.startswith("Budget "):
        return "Both tables match the same 262 guest workflows. The adaptive candidate appeared at 334 operations. Fixed-order observations supported it at 830."
    if line.startswith("REGRESSION"):
        return "After reset and reacquisition, the old table retains the first edge. Revision B retains the latest. Both reads exit successfully."
    if line.startswith("replacement "):
        return "The B reference has exited. A fresh open reaches its learned replacement. The unchanged client reads GOLD."
    if line.startswith("RESET fault"):
        return "In a separate fault injection, RESET acknowledges a discarded capture but leaves its bytes readable. The acquisition client detects the stale data."
    if line.startswith("ref-wake"):
        return "The sender waits for positive registration and a sleeping waiter in pidin before delivering the edge."
    if line.startswith("ref-mute"):
        return "Muting only the notify trigger strands the blocked reader. A separate process still sees the sample as readable."
    if line.startswith("Client   SHA"):
        return "The manifest ties the observed bytes to this client hash, both table pins, the manager PIDs and the QNX version."
    return previous


def stamp(t):
    cs = round(t * 100)
    return f"{cs//360000}:{cs//6000%60:02}:{cs//100%60:02}.{cs%100:02}"


def escape(s):
    return s.replace("\\", "＼").replace("{", "｛").replace("}", "｝")


def dialogue(start, end, style, text):
    return f"Dialogue: 0,{stamp(start)},{stamp(end)},{style},,0,0,0,,{text}\n"


def render(cast, output):
    records = [json.loads(s) for s in cast.read_text().splitlines()]
    if records[0]["version"] != 2:
        raise ValueError("expected an asciinema v2 cast")
    screen = []
    frames = {}
    narrative = ""
    for t, kind, value in records[1:]:
        if kind != "o":
            continue
        line = re.sub(r"\x1b\[[0-9;]*m", "", value.rstrip("\r\n"))
        narrative = caption(line, narrative)
        color = "&HACD58A&" if "Verdict  PASS" in line or line.startswith("replacement ") else (
            "&H70BBFF&" if line.startswith(("REGRESSION", "RESET fault", "ref-mute")) else "&HE7E6DC&")
        for chunk in textwrap.wrap(line, width=96, replace_whitespace=False,
                                   drop_whitespace=False) or [" "]:
            screen.append(r"{\c" + color + "}" + escape(chunk))
        frames[round(t * 4) / 4] = (r"\N".join(screen[-14:]), narrative)
    times = list(frames)
    duration = times[-1] + 1
    mono = "Consolas" if os.name == "nt" else "DejaVu Sans Mono"
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1280
PlayResY: 720
WrapStyle: 2
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Heading,{mono},27,&H00BED99D,&H0,&H0,&H0,-1,0,0,0,100,100,0,0,1,0,0,7,42,40,30,1
Style: Term,{mono},23,&H00ECECEC,&H0,&H0,&H0,0,0,0,0,100,100,0,0,1,0,0,7,42,40,95,1
Style: Caption,Arial,29,&H00FFFFFF,&H0,&H0,&H0,0,0,0,0,100,100,0,0,1,0,0,7,42,38,558,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    script = [header, dialogue(0, duration, "Heading", "Device Understudy     /     QNX 8.0 x86-64")]
    for i, start in enumerate(times):
        end = times[i+1] if i+1 < len(times) else duration
        content, note = frames[start]
        script.append(dialogue(start, end, "Term", content))
        script.append(dialogue(start, end, "Caption", r"\N".join(textwrap.wrap(note, 82))))
    with TemporaryDirectory() as work:
        (Path(work) / "screen.ass").write_text("".join(script), encoding="utf-8")
        filters = "drawbox=x=0:y=530:w=iw:h=ih-530:c=0x203028:t=fill,subtitles=screen.ass"
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-n", "-f", "lavfi",
                        "-i", f"color=c=0x101B21:s=1280x720:r=4:d={duration}",
                        "-vf", filters, "-c:v", "libx264", "-threads", "2",
                        "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                        str(output.resolve())], cwd=work, check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cast", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    render(args.cast, args.output)
