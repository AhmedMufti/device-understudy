"""Render the Phase 5 edit from its timed PTY recordings and offline voice tracks."""

import argparse
import bisect
import json
import math
from pathlib import Path
import subprocess
import tempfile
import wave

from PIL import Image, ImageDraw, ImageFont


DEMO = Path(__file__).resolve().parents[1] / "demo"
FPS = 24
HZ = 22050
PAPER, INK = "#f1efe6", "#152723"
DARK, BAR, WHITE = "#0e2221", "#1d3532", "#f2f6ed"
MINT, AMBER, RED = "#a8ebbd", "#ffd38c", "#ffaaa3"
MUTED, TEAL = "#b0c8bf", "#226752"
URL = "https://github.com/AhmedMufti/device-understudy"
FONTS = Path("C:/Windows/Fonts")


def font(name, size):
    return ImageFont.truetype(str(FONTS / name), size)


META = font("consolab.ttf", 27)
LABEL = font("segoeuib.ttf", 29)
HEAD = font("segoeuib.ttf", 63)
SUB = font("segoeui.ttf", 44)
CAP = font("seguisb.ttf", 43)


def wrap(value, face, width):
    lines = [""]
    for word in value.split():
        trial = (lines[-1] + " " + word).strip()
        if lines[-1] and face.getlength(trial) > width:
            lines.append(word)
        else:
            lines[-1] = trial
    return lines


def timestamp(t):
    return f"{int(t)//60:02}:{int(t)%60:02}"


class Cast:
    def __init__(self, name):
        data = (DEMO / f"{name}.cast").read_text().splitlines()
        self.times, self.ends = [], []
        chunks = []
        size = 0
        for t, kind, raw in map(json.loads, data[1:]):
            assert kind == "o"
            raw = raw.replace("\r", "")
            assert all(ch == "\n" or 32 <= ord(ch) < 127 for ch in raw)
            chunks.append(raw)
            size += len(raw)
            self.times.append(t)
            self.ends.append(size)
        self.text = "".join(chunks)
        self.rows = [0]
        for i, char in enumerate(self.text):
            if char == "\n":
                self.rows.append(i + 1)

    def excerpt(self, t, row):
        i = bisect.bisect_right(self.times, t)
        return self.text[self.rows[row]:self.ends[i-1] if i else 0]


def color(line):
    t = line.strip()
    if t.startswith("=="):
        return "#9ad8dc"
    if t.startswith(("Held-out", "Verdict", "Replayed", "serial:", "Generated")):
        return MINT
    if t.startswith(("survives", "Live ")):
        return AMBER
    if t.startswith(("Conformance", "Serial driver", "Learned serial double", "MATCH", "devc-pty:", "expected ", "exit=0", "Learned FIFO double",
                     "Witnesses replayed")) or "held-out traces" in t:
        return MINT
    if t.startswith(("DIFFER", "fifo:", "CONFIRMED", "actual ", "exit=1")):
        return RED
    if t.startswith(("INCONCLUSIVE", "exit=2")):
        return AMBER
    if "sample=BLUE" in line or line.startswith("REGRESSION"):
        return RED
    if "TIMEOUT" in line or "No such file" in line:
        return AMBER
    if ("sample=GOLD" in line or "waiter=POLLIN" in line or "Verdict  PASS" in line
            or "States=" in line or "400/400" in line or "reference=GOLD" in line):
        return MINT
    if line.startswith(("qnx#", "wsl$", "$ ")):
        return "#9ad8dc"
    return WHITE


def canvas():
    image = Image.new("RGB", (1920, 1080), PAPER)
    draw = ImageDraw.Draw(image)
    draw.rectangle((68, 46, 81, 69), fill=TEAL)
    draw.rectangle((87, 36, 100, 69), fill=TEAL)
    draw.text((120, 54), "DEVICE UNDERSTUDY", fill=INK, font=LABEL, anchor="lm")
    draw.text((1848, 54), "QNX GLOBAL HACKATHON   /   DEVELOPER TOOLING",
              fill=TEAL, font=META, anchor="rm")
    draw.line((68, 92, 1852, 92), fill="#acbbb0", width=2)
    return image


def card(shot, host):
    image = canvas()
    d = ImageDraw.Draw(image)
    if shot["card"] == "open":
        d.text((68, 184), "QNX 8.0   /   RESOURCE MANAGERS", font=META, fill=TEAL)
        title = font("segoeuib.ttf", 145)
        d.text((58, 221), "Device", font=title, fill=INK)
        d.text((58, 372), "Understudy", font=title, fill=INK)
        d.text((70, 610), "Learn the bench device. Run it in CI.", font=SUB, fill=INK)
        d.rounded_rectangle((1020, 201, 1850, 729), 18, fill=DARK)
        d.text((1070, 250), "JUDGE EXCERPT   /   HOLD", font=META, fill=MUTED)
        for y, label, name, tint in [(355, "OLD TABLE", "old-table", RED),
                                     (533, "NEW REFERENCE", "new-reference", MINT)]:
            sample = next(line.split(None, 1)[1] for line in host.text.splitlines() if line.startswith(name))
            d.text((1070, y), label, font=META, fill=MUTED)
            d.text((1068, y+42), sample, font=font("consolab.ttf", 57), fill=tint)
    elif shot["card"] == "hook":
        d.text((68, 150), "MEASURED ON QNX 8.0   /   STOCK SERVICES", font=META, fill=TEAL)
        d.text((58, 190), shot["title"], font=font("segoeuib.ttf", 104), fill=INK)
        mono = font("consolab.ttf", 50)
        panels = [(68, "devc-ser8250 UART DRIVER   /   and devc-pty", MINT,
                   [("write A", WHITE), ("tcflush", WHITE), ("  rc=0", MINT), ("read", WHITE),
                    ("  EAGAIN   queue is empty", MINT)]),
                  (972, "FIFO STAND-IN   /   pipe manager", RED,
                   [("write A", WHITE), ("tcflush", WHITE), ("  ENOTTY", RED), ("read", WHITE),
                    ("  A   stale byte", RED)])]
        for x, label, tint, rows in panels:
            d.rounded_rectangle((x, 360, x + 880, 830), 16, fill=DARK)
            d.text((x + 40, 405), label, font=META, fill=MUTED)
            for i, (text, colour) in enumerate(rows):
                d.text((x + 40, 470 + i * 70), text, font=mono, fill=colour)
    elif shot["card"] == "list":
        d.text((68, 150), shot.get("kicker", "QNX 8.0"), font=META, fill=TEAL)
        d.text((58, 190), shot["title"], font=font("segoeuib.ttf", 96), fill=INK)
        y = 340
        h = 140 if len(shot["items"]) <= 3 else 108
        for head, body in shot["items"]:
            d.rounded_rectangle((68, y, 1852, y + h), 14, fill=DARK)
            if h == 140:
                d.text((110, y + 22), head, font=font("segoeuib.ttf", 46), fill=MINT)
                d.text((110, y + 84), body, font=font("segoeui.ttf", 34), fill=WHITE)
            else:
                d.text((110, y + h // 2), head, font=font("segoeuib.ttf", 44), fill=MINT, anchor="lm")
                d.text((470, y + h // 2), body, font=font("segoeui.ttf", 34), fill=WHITE, anchor="lm")
            y += h + 20
    elif shot["card"] == "arch":
        d.text((68, 150), "HOW IT WORKS ON QNX 8.0", font=META, fill=TEAL)
        d.text((58, 190), shot["title"], font=font("segoeuib.ttf", 80), fill=INK)
        def box(x0, y0, x1, y1, head, lines, tint=MINT):
            d.rounded_rectangle((x0, y0, x1, y1), 16, fill=DARK)
            d.text((x0 + 30, y0 + 24), head, font=META, fill=MUTED)
            for i, (text, colour) in enumerate(lines):
                d.text((x0 + 30, y0 + 70 + i * 50), text, font=font("segoeuib.ttf", 34), fill=colour)
        def arrow(x0, y, x1, label, back=False):
            d.line((x0, y, x1, y), fill=TEAL, width=5)
            tip = x0 if back else x1
            sign = 1 if back else -1
            d.polygon([(tip, y), (tip + sign * 22, y - 13), (tip + sign * 22, y + 13)], fill=TEAL)
            d.text(((x0 + x1) / 2, y - 28), label, font=META, fill=TEAL, anchor="mm")
        box(68, 330, 620, 615, "LINUX HOST   /   PYTHON",
            [("Learner: observation table", WHITE), ("conform: shortest diff", WHITE), ("check: release gate", WHITE),
             ("mutate: driver bugs vs tests", WHITE)])
        box(1180, 330, 1852, 615, "QNX 8.0 GUEST   /   STOCK SERVICES",
            [("devc-ser8250  (UART driver)", WHITE), ("devc-pty   /   pipe (FIFO)", WHITE), ("open read write devctl poll", MUTED)])
        arrow(640, 410, 1160, "call sequences over SSH")
        arrow(640, 490, 1160, "replies + readiness", back=True)
        box(68, 640, 1852, 845, "QNX 8.0 GUEST   /   LEARNED DOUBLE",
            [("table server: resmgr_attach + native read, write, devctl, notify handlers", MINT),
             ("one table edge per message   ->   same path   ->   unchanged client, same SHA-256", WHITE)])
    elif shot["card"] == "scores":
        d.text((68, 150), "MEASURED ON A QNX 8.0 GUEST", font=META, fill=TEAL)
        d.text((58, 190), shot["title"], font=font("segoeuib.ttf", 80), fill=INK)
        d.rounded_rectangle((68, 320, 1852, 830), 16, fill=DARK)
        cols = (110, 760, 1060, 1360)
        for x, h in zip(cols, ("SERVICE", "STATES", "DOUBLE", "VS SERIAL DRIVER")):
            d.text((x, 350), h, font=META, fill=MUTED)
        rows = [("devc-ser8250  UART driver", "7", "8/8", "reference", WHITE),
                ("devc-pty", "7", "8/8", "MATCH", MINT),
                ("FIFO  (pipe)", "7", "8/8", "DIFFER: stale byte", RED)]
        big = font("segoeuib.ttf", 40)
        for i, (name, n, dbl, verdict, tint) in enumerate(rows):
            y = 395 + i * 64
            d.text((cols[0], y), name, font=big, fill=WHITE)
            d.text((cols[1], y), n, font=big, fill=WHITE)
            d.text((cols[2], y), dbl, font=big, fill=MINT)
            d.text((cols[3], y), verdict, font=big, fill=tint)
        d.line((110, 600, 1810, 600), fill=BAR, width=3)
        mid = font("segoeuib.ttf", 36)
        d.text((cols[0], 618), "RELEASE GATE", font=META, fill=MUTED)
        gate = [("A  exit 0", MINT), ("B  exit 1", RED), ("C  exit 1", RED), ("muted  exit 1", RED), ("unplugged  exit 2", AMBER)]
        x = cols[0]
        for text, tint in gate:
            d.text((x, 660), text, font=mid, fill=tint)
            x += mid.getlength(text) + 64
        d.text((cols[0], 732), "MUTATION TESTING   /   47 DRIVER BUGS", font=META, fill=MUTED)
        d.text((cols[0], 770), "integration suite  36/47", font=mid, fill=AMBER)
        d.text((cols[0] + 560, 770), "generated suite  47/47, live 11/11", font=mid, fill=MINT)
    elif shot["card"] == "diagram":
        d.text((65, 126), shot["title"], font=HEAD, fill=INK)
        for i, name in enumerate(shot["images"]):
            img = Image.open(DEMO.parent / name).convert("RGB")
            img.thumbnail((880, 620))
            x = 68 + i * 904 + (880 - img.width) // 2
            image.paste(img, (x, 230 + (620 - img.height) // 2))
    else:
        d.text((70, 175), "QNX 8.0   /   DEVELOPER TOOLING & HOST TOOLS", font=META, fill=TEAL)
        d.text((60, 246), shot["title"], font=font("segoeuib.ttf", 115), fill=INK)
        d.text((72, 452), shot.get("sub", "Source, build instructions and hands-on codelab"), font=SUB, fill=INK)
        d.rounded_rectangle((68, 563, 1852, 717), 14, fill=DARK)
        d.text((112, 633), URL, font=font("consolab.ttf", 57), fill=MINT, anchor="lm")
        d.text((70, 751), "MIT LICENSE", font=META, fill=TEAL)
    return image


def terminal_base(shot):
    image = canvas()
    d = ImageDraw.Draw(image)
    d.text((65, 126), shot["title"], font=HEAD, fill=INK)
    d.rounded_rectangle((68, 244, 1852, 833), 16, fill=DARK)
    d.rounded_rectangle((68, 244, 1852, 319), 16, fill=BAR)
    d.rectangle((68, 299, 1852, 319), fill=BAR)
    labels = {"demo": "WSL HOST   /   LIVE JUDGE", "guest": "QNX GUEST   /   SSH REPEAT",
              "archive": "WSL HOST   /   EARLIER A+B CAMPAIGNS",
              "gate": "WSL HOST   /   LIVE RELEASE GATE ON THE QNX GUEST"}
    d.text((108, 280), labels[shot["source"]], font=META, fill=MINT, anchor="lm")
    return image


def terminal(frame, content, face, leading, tag, marks=()):
    d = ImageDraw.Draw(frame)
    d.text((1812, 280), tag, font=META, fill=MUTED, anchor="rm")
    cols = int(1692 / face.getlength("M"))
    lines = []
    for raw in content.split("\n"):
        line = raw.rstrip()
        for i in range(0, max(1, len(line)), cols):
            lines.append((line[i:i+cols], color(line)))
    visible = lines[-(475 // leading):]
    for i, (line, tint) in enumerate(visible):
        y = 344 + leading*i
        if line and tint in (RED, MINT, AMBER):
            d.rectangle((90, y+5, 95, y+leading-4), fill=tint)
        d.text((108, y), line, font=face, fill=tint, anchor="lt")
        for mark, note in marks:
            at = line.find(mark)
            if at >= 0:
                x0 = 108 + face.getlength(line[:at]) - 8
                x1 = 108 + face.getlength(line[:at + len(mark)]) + 8
                d.rounded_rectangle((x0, y - 5, x1, y + leading - 3), 8, outline=AMBER, width=4)
                nx = max(x1, 108 + face.getlength(line)) + 26
                if note and nx + font("segoeuib.ttf", 34).getlength("<- " + note) < 1830:
                    d.text((nx, y + leading // 2 - 2), "<- " + note, font=font("segoeuib.ttf", 34),
                           fill=AMBER, anchor="lm")
    # A cursor shows the end of a partial line exactly where the PTY last wrote.
    if content and not content.endswith("\n") and visible:
        x = 108 + round(face.getlength(visible[-1][0]))
        d.rectangle((x+2, y+face.size, x+face.size//2, y+face.size+2), fill=MINT)


def caption(frame, value):
    draw = ImageDraw.Draw(frame)
    lines = wrap(value, CAP, 1668)
    assert len(lines) <= 2, value
    draw.rectangle((68, 876, 76, 1010), fill=TEAL)
    y = 942 - (len(lines)-1)*29
    for line in lines:
        draw.text((110, y), line, font=CAP, fill=INK, anchor="lm")
        y += 58


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("audio", type=Path, help="directory of voice_demo.ps1 WAVs")
    p.add_argument("output", type=Path)
    args = p.parse_args()
    shots = json.loads((DEMO / "edit.json").read_text(encoding="utf-8"))
    casts = {name: Cast(name) for name in ["demo", "guest", "archive", "gate"]
             if (DEMO / f"{name}.cast").exists()}
    total_frames = 0
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        playlist = []
        with wave.open(str(tmp / "narration.wav"), "wb") as audio:
            audio.setparams((1, 2, HZ, 0, "NONE", "not compressed"))
            for index, shot in enumerate(shots):
                clips, boundaries = [], []
                pcm = bytearray(round(.22 * HZ)*2)
                for j, value in enumerate(shot["captions"]):
                    with wave.open(str(args.audio / f"voice-{index:02}-{j}.wav")) as w:
                        assert w.getparams()[:3] == (1, 2, HZ)
                        if j == 1 and "second_caption_at" in shot:
                            pad = round(HZ * shot["second_caption_at"])*2 - len(pcm)
                            pcm.extend(bytes(max(0, pad)))
                        boundaries.append(len(pcm)/(2*HZ))
                        pcm.extend(w.readframes(w.getnframes()))
                        pcm.extend(bytes(round(.12 * HZ)*2))
                rate = shot.get("rate", 1)
                skip_start, skip_end = shot.get("skip", [0, 0])
                gap = skip_end - skip_start
                play = (shot["to"]-shot["from"]-gap)/rate if "source" in shot else 0
                frames = math.ceil((max(len(pcm)/(2*HZ), play)+.40)*FPS)
                end = round((total_frames+frames)*HZ/FPS)
                pcm.extend(bytes((end - audio.getnframes())*2 - len(pcm)))
                audio.writeframes(pcm)
                if "card" in shot:
                    base = card(shot, casts["demo"])
                else:
                    base = terminal_base(shot)
                    cast = casts[shot["source"]]
                    excerpt = cast.excerpt(shot["to"], shot["row"])
                    longest = min(100, max(len(x.rstrip()) for x in excerpt.splitlines()))  # longer lines wrap
                    for size in range(49, 28, -1):
                        face = font("consola.ttf", size)
                        if longest * face.getlength("M") <= 1692:
                            break
                    leading = max(size+5, min(size+13, 475//max(1, len(excerpt.splitlines()))))
                previous = None
                for n in range(frames):
                    t = n/FPS
                    j = max(0, bisect.bisect_right(boundaries, t)-1)
                    content, tag = "", ""
                    if "source" in shot:
                        pos = shot["from"] + t*rate
                        if gap and pos >= skip_start:
                            pos += gap
                        pos = min(pos, shot["to"])
                        mode = "HOLD" if t >= play else f"{rate:g}×"
                        tag = f"CUT   /   {mode}   /   {timestamp(pos)}"
                        content = cast.excerpt(pos, shot["row"])
                    state = (content, tag, j)
                    if state != previous:
                        frame = base.copy()
                        if "source" in shot:
                            terminal(frame, content, face, leading, tag,
                                     [tuple(m) for m in shot.get("marks", [])])
                        caption(frame, shot["captions"][j])
                        name = f"f{index:02}-{n:04}.png"
                        frame.save(tmp / name, compress_level=2)
                        clips.append([name, 0])
                        previous = state
                    clips[-1][1] += 1
                for name, count in clips:
                    playlist.extend([f"file '{name}'", f"option framerate {FPS}", f"duration {count/FPS:.9f}"])
                print(f"{total_frames/FPS:7.2f}  {frames/FPS:5.2f}  {shot['title']}", flush=True)
                total_frames += frames
        playlist.extend([f"file '{name}'", f"option framerate {FPS}"])
        (tmp / "frames.txt").write_text("\n".join(playlist) + "\n")
        assert total_frames / FPS < 170
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-threads", "2",
                        "-f", "concat", "-safe", "0", "-i", str(tmp / "frames.txt"),
                        "-i", str(tmp / "narration.wav"), "-vf", f"fps={FPS}", "-t", f"{total_frames/FPS:.6f}",
                        "-c:v", "libx264", "-threads", "2", "-preset", "veryfast", "-crf", "16",
                        "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000", "-b:a", "128k",
                        "-af", "loudnorm=I=-16:TP=-1.5:LRA=7", "-movflags", "+faststart",
                        str(args.output)], check=True)


if __name__ == "__main__":
    main()
