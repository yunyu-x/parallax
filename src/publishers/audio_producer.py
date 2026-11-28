from __future__ import annotations

import asyncio
import re
from pathlib import Path
import edge_tts


def clean_for_speech(script_text: str) -> str:
    """确保口播稿不含原始 URL 与 Markdown 符号。"""
    text = re.sub(r"https?://\S+", "", script_text)
    text = re.sub(r"[#*_`>\[\]]+", "", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


async def _synthesize_edge_tts(text: str, out_path: Path, voice: str, rate: str, pitch: str) -> None:
    communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch)
    await communicate.save(str(out_path))


def generate_audio(script_text: str, out_mp3: Path, tts_cfg: dict) -> Path:
    cleaned = clean_for_speech(script_text)
    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    provider = tts_cfg.get("provider", "edge-tts")
    if provider == "edge-tts":
        asyncio.run(
            _synthesize_edge_tts(
                text=cleaned,
                out_path=out_mp3,
                voice=tts_cfg.get("voice", "zh-CN-YunxiNeural"),
                rate=tts_cfg.get("rate", "+5%"),
                pitch=tts_cfg.get("pitch", "+0Hz"),
            )
        )
    else:
        raise NotImplementedError(f"Unsupported TTS provider: {provider}")
    return out_mp3
