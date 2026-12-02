#!/usr/bin/env python3
"""Publisher: render the GitHub Pages podcast site into docs/.

Rules (2026-11-30): audio retained on a rolling 7-day cycle; reports are
permanent. The publish gate lives in run_daily: this module is only called
after review PASS + audio QC PASS (audit fix #7 - a rejected episode must
never reach the site).
"""
from __future__ import annotations

import html
import json
import shutil
from email.utils import format_datetime
from pathlib import Path
import datetime as dt

AUDIO_KEEP_DAYS = 7
BASE_URL = "https://yunyu-x.github.io/parallax"


def prune_old_audio(episodes_root, keep_days=AUDIO_KEEP_DAYS):
    dirs = sorted([d for d in episodes_root.iterdir() if d.is_dir()],
                  reverse=True)
    for old in dirs[keep_days:]:
        mp3 = old / "audio_briefing.mp3"
        if mp3.exists():
            mp3.unlink()
            meta_f = old / "meta.json"
            if meta_f.exists():
                meta = json.loads(meta_f.read_text(encoding="utf-8"))
                meta["mp3_rel"] = ""
                meta["archived"] = True
                meta_f.write_text(json.dumps(meta, ensure_ascii=False,
                                             indent=2), encoding="utf-8")


def publish(date_str, audio_path, report_md, docs_dir):
    docs_dir = Path(docs_dir)
    ep_dir = docs_dir / "episodes" / date_str
    ep_dir.mkdir(parents=True, exist_ok=True)
    has_audio = False
    size = 0
    if audio_path and Path(audio_path).exists():
        shutil.copy2(audio_path, ep_dir / "audio_briefing.mp3")
        has_audio = True
        size = (ep_dir / "audio_briefing.mp3").stat().st_size
    (ep_dir / "report.md").write_text(report_md, encoding="utf-8")
    lines = [ln.strip() for ln in report_md.splitlines() if ln.strip()]
    meta = {"date": date_str,
            "mp3_rel": f"episodes/{date_str}/audio_briefing.mp3" if has_audio else "",
            "size": size,
            "summary": " ".join(lines[:6])[:320]}
    (ep_dir / "meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    prune_old_audio(docs_dir / "episodes")
    _render_index_and_feed(docs_dir)
    return ep_dir


def _episodes(docs_dir):
    root = docs_dir / "episodes"
    eps = []
    if not root.exists():
        return eps
    for d in sorted(root.iterdir(), reverse=True):
        if not d.is_dir():
            continue
        meta_f = d / "meta.json"
        ep = (json.loads(meta_f.read_text(encoding="utf-8"))
              if meta_f.exists() else {"date": d.name, "summary": ""})
        mp3 = d / "audio_briefing.mp3"
        ep["mp3_rel"] = f"episodes/{d.name}/audio_briefing.mp3" if mp3.exists() else ""
        ep["size"] = mp3.stat().st_size if mp3.exists() else 0
        eps.append(ep)
    return eps


def _render_index_and_feed(docs_dir):
    eps = _episodes(docs_dir)
    cards = []
    for i, ep in enumerate(eps):
        badge = '<span class="badge">最新一期</span>' if i == 0 else ""
        audio = (f'<audio controls preload="metadata" src="{html.escape(ep["mp3_rel"])}"></audio>'
                 if ep.get("mp3_rel") else
                 '<p class="summary">（音频已超过 7 天滚动保留期，文稿永久保留）</p>')
        cards.append(
            f'<article class="card"><div class="meta"><span>{ep["date"]}</span>{badge}</div>'
            f'<h2>前沿科技每日综述 · {ep["date"]}</h2>'
            f'<p class="summary">{html.escape(ep.get("summary", ""))}</p>{audio}</article>')
    page = ("<!doctype html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
            "<title>Parallax · 前沿科技每日播客</title></head><body>"
            "<h1>Parallax · 前沿科技每日播客与文稿</h1>"
            "<p>每日 07:00 更新 · 音频滚动保留 7 天 · 文稿永久</p>"
            + "".join(cards) + "</body></html>")
    (docs_dir / "index.html").write_text(page, encoding="utf-8")
    items = []
    for ep in eps:
        if not ep.get("mp3_rel"):
            continue
        pub = dt.datetime.strptime(ep["date"], "%Y-%m-%d").replace(
            hour=7, tzinfo=dt.timezone(dt.timedelta(hours=8)))
        items.append(
            f"<item><title>前沿科技每日综述 · {ep['date']}</title>"
            f"<description>{html.escape(ep.get('summary', ''))}</description>"
            f"<pubDate>{format_datetime(pub)}</pubDate>"
            f"<guid isPermaLink=\"false\">parallax-{ep['date']}</guid>"
            f"<enclosure url=\"{BASE_URL}/{ep['mp3_rel']}\" length=\"{ep['size']}\" "
            "type=\"audio/mpeg\"/></item>")
    feed = ('<?xml version="1.0" encoding="UTF-8"?>'
            '<rss version="2.0"><channel><title>Parallax · 前沿科技每日播客</title>'
            f"<link>{BASE_URL}</link><language>zh-cn</language>"
            + "".join(items) + "</channel></rss>")
    (docs_dir / "feed.xml").write_text(feed, encoding="utf-8")
