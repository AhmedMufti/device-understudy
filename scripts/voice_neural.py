"""Synthesize one narration WAV per caption in demo/edit.json with a neural voice.

Uses the edge-tts package (network). The script text is the published captions.
Replace any WAV with your own recording of the same caption to re-voice the film.
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys

DEMO = Path(__file__).resolve().parents[1] / "demo"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("--voice", default="en-US-AndrewNeural")
    p.add_argument("--rate", default="+4%")
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    shots = json.loads((DEMO / "edit.json").read_text(encoding="utf-8"))
    for i, shot in enumerate(shots):
        for j, text in enumerate(shot["captions"]):
            spoken = shot.get("spoken", shot["captions"])[j]
            wav = args.out / f"voice-{i:02}-{j}.wav"
            mp3 = wav.with_suffix(".mp3")
            subprocess.run([sys.executable, "-m", "edge_tts", "--voice", args.voice,
                            f"--rate={args.rate}", "--text", spoken, "--write-media", str(mp3)], check=True)
            subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(mp3),
                            "-ac", "1", "-ar", "22050", "-sample_fmt", "s16", str(wav)], check=True)
            mp3.unlink()
            print(wav.name, text)


if __name__ == "__main__":
    main()
