#!/usr/bin/env python3
"""TTS stage: sentence-split synthesis via the Muse tts CLI.

Trial-episode lessons baked in (2026-11-30):
- Edge TTS (Yunxi) is unreachable from this VM (egress proxy breaks its
  WebSocket), so production voice is Alex (avocado_v2:MAI_01).
- Paragraph-level turns deterministically garble on English-term-dense
  sentences; split into sentence turns of <= 78 chars.
- After synthesis, run the audio QC standard (waveform + full-track ASR
  alignment) before anything is published.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

VOICE = "avocado_v2:MAI_01"
SPEED = 105
MAX_TURN = 78


def split_turns(script: str) -> list[str]:
    turns: list[str] = []
    for para in script.split("\n\n"):
        parts = re.split(r"(?<=[。！？])", para.replace("\n", ""))
        for s in parts:
            s = s.strip()
            if not s:
                continue
            if turns and len(s) < 12:
                turns[-1] += s
            else:
                turns.append(s)
    long_turns = [t for t in turns if len(t) > MAX_TURN]
    if long_turns:
        raise ValueError(f"{len(long_turns)} turns exceed {MAX_TURN} chars")
    return turns


def synthesize(script: str, out_mp3: Path, workdir: Path) -> dict:
    turns = split_turns(script)
    script_file = workdir / "tts_script.txt"
    script_file.write_text(
        "\n\n".join("主持人: " + t for t in turns) + "\n", encoding="utf-8")
    r = subprocess.run(
        ["/opt/hatch/bin/tts", "synthesize-script", "--script", str(script_file),
         "--speaker", f"主持人={VOICE}", "--output", str(out_mp3),
         "--language", "zh", "--speed", str(SPEED)],
        capture_output=True, text=True, timeout=1800)
    if r.returncode != 0:
        raise RuntimeError(f"tts failed: {r.stdout[-500:]} {r.stderr[-500:]}")
    dur = subprocess.run(
        ["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(out_mp3)],
        capture_output=True, text=True).stdout.strip()
    return {"turns": len(turns), "duration_secs": float(dur)}


def to_site_mp3(src: Path, dst: Path) -> None:
    """Site copy: 32kbps mono (~4.8MB per 20-min episode)."""
    subprocess.run(
        ["ffmpeg", "-y", "-v", "quiet", "-i", str(src), "-codec:a",
         "libmp3lame", "-b:a", "32k", "-ac", "1", "-ar", "24000", str(dst)],
        check=True)
