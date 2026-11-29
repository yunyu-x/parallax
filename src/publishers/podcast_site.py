from __future__ import annotations

import datetime as dt
import html
import json
import os
import re
import shutil
from email.utils import format_datetime
from pathlib import Path


def _repo_slug() -> str:
    return os.getenv("GITHUB_REPOSITORY", "yunyu-x/parallax").strip()


def _base_pages_url() -> str:
    repo = _repo_slug()
    if "/" in repo:
        owner, name = repo.split("/", 1)
        return f"https://{owner}.github.io/{name}"
    return "https://yunyu-x.github.io/parallax"


def _inline_md(text: str) -> str:
    escaped = html.escape(text)
    escaped = re.sub(
        r"\[([^\]]+)\]\((https?://[^\)]+)\)",
        r'<a href="\2" target="_blank" rel="noopener noreferrer">\1</a>',
        escaped,
    )
    escaped = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped)
    return escaped


def _md_to_html(md_text: str) -> str:
    lines = md_text.splitlines()
    out: list[str] = []
    in_list = False
    for raw in lines:
        line = raw.strip()
        if not line:
            if in_list:
                out.append("</ul>")
                in_list = False
            continue
        if line.startswith("### "):
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f"<h3>{_inline_md(line[4:])}</h3>")
        elif line.startswith("## "):
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f"<h2>{_inline_md(line[3:])}</h2>")
        elif line.startswith("# "):
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f"<h1>{_inline_md(line[2:])}</h1>")
        elif line.startswith("- ") or line.startswith("* "):
            if not in_list:
                out.append("<ul>")
                in_list = True
            out.append(f"<li>{_inline_md(line[2:])}</li>")
        else:
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f"<p>{_inline_md(line)}</p>")
    if in_list:
        out.append("</ul>")
    return "\n".join(out)


def _write_episode_report_html(ep_dir: Path, date_str: str, md_text: str, has_audio: bool) -> None:
    body_html = _md_to_html(md_text)
    audio_block = (
        '<audio controls preload="metadata" src="audio_briefing.mp3" type="audio/mpeg"></audio>'
        if has_audio
        else '<p style="color:#8b949e;font-size:0.85rem;margin:4px 0;">（本期仅提供文字综述）</p>'
    )
    page = f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>前沿科技每日学术综述 · {html.escape(date_str)}</title>
  <style>
    :root {{ color-scheme: dark; --bg: #0b0f17; --card: #131a26; --text: #e6edf3; --muted: #8b949e; --accent: #58a6ff; }}
    body {{ margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: var(--bg); color: var(--text); line-height: 1.75; }}
    .wrap {{ max-width: 820px; margin: 0 auto; padding: 28px 20px 72px; }}
    .topbar {{ position: sticky; top: 0; background: rgba(11,15,23,0.92); backdrop-filter: blur(8px); border-bottom: 1px solid #222c3c; padding: 12px 0; margin-bottom: 24px; z-index: 10; }}
    .back {{ color: var(--accent); text-decoration: none; font-size: 0.9rem; display: inline-block; margin-bottom: 8px; }}
    audio {{ width: 100%; }}
    article {{ background: var(--card); border: 1px solid #222c3c; border-radius: 14px; padding: 24px; }}
    h1 {{ font-size: 1.5rem; margin-top: 0; }}
    h2 {{ font-size: 1.2rem; margin-top: 26px; color: #79c0ff; border-bottom: 1px solid #222c3c; padding-bottom: 6px; }}
    h3 {{ font-size: 1.05rem; margin-top: 18px; }}
    a {{ color: var(--accent); }}
    code {{ background: #1c2433; padding: 2px 6px; border-radius: 4px; font-size: 0.88em; }}
    ul {{ padding-left: 20px; }}
    li {{ margin-bottom: 8px; }}
  </style>
</head>
<body>
  <div class="wrap">
    <div class="topbar">
      <a class="back" href="../../index.html">← 返回 Parallax 历史播客与文稿目录</a>
      {audio_block}
    </div>
    <article>
      {body_html}
    </article>
  </div>
</body>
</html>
"""
    (ep_dir / "report.html").write_text(page, encoding="utf-8")


def _prune_old_mp3s(episodes_root: Path, keep_days: int = 30) -> None:
    if not episodes_root.exists():
        return
    dirs = sorted([d for d in episodes_root.iterdir() if d.is_dir()], reverse=True)
    for old_dir in dirs[keep_days:]:
        mp3 = old_dir / "audio_briefing.mp3"
        if mp3.exists():
            mp3.unlink()


def publish_podcast_page(
    date_str: str,
    audio_path: Path | None,
    report_path: Path,
    docs_dir: Path = Path("docs"),
) -> Path:
    ep_dir = docs_dir / "episodes" / date_str
    ep_dir.mkdir(parents=True, exist_ok=True)

    target_mp3 = ep_dir / "audio_briefing.mp3"
    has_audio = False
    mp3_size = 0
    if audio_path and audio_path.exists() and audio_path.stat().st_size > 1024:
        shutil.copy2(audio_path, target_mp3)
        has_audio = True
        mp3_size = target_mp3.stat().st_size

    summary = ""
    if report_path.exists():
        md_text = report_path.read_text(encoding="utf-8")
        (ep_dir / "report.md").write_text(md_text, encoding="utf-8")
        _write_episode_report_html(ep_dir, date_str, md_text, has_audio)
        lines = [ln.strip() for ln in md_text.splitlines() if ln.strip()]
        summary = " ".join(lines[:6])[:320]

    meta = {
        "date": date_str,
        "mp3_rel": f"episodes/{date_str}/audio_briefing.mp3" if has_audio else "",
        "size": mp3_size,
        "summary": summary,
        "has_report": (ep_dir / "report.html").exists(),
    }
    (ep_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    episodes_root = docs_dir / "episodes"
    _prune_old_mp3s(episodes_root, keep_days=30)

    episodes = []
    if episodes_root.exists():
        for d in sorted(episodes_root.iterdir(), reverse=True):
            if not d.is_dir():
                continue
            meta_file = d / "meta.json"
            mp3_file = d / "audio_briefing.mp3"
            if meta_file.exists():
                ep = json.loads(meta_file.read_text(encoding="utf-8"))
            else:
                ep = {"date": d.name, "summary": "", "has_report": (d / "report.html").exists()}
            ep["mp3_rel"] = f"episodes/{d.name}/audio_briefing.mp3" if mp3_file.exists() else ""
            ep["size"] = mp3_file.stat().st_size if mp3_file.exists() else 0
            ep["report_rel"] = f"episodes/{d.name}/report.html" if (d / "report.html").exists() else ""
            if ep["mp3_rel"] or ep["report_rel"]:
                episodes.append(ep)

    base_url = _base_pages_url()
    rss_url = f"{base_url}/feed.xml"

    cards_html = []
    for idx, ep in enumerate(episodes):
        badge = '<span class="badge">最新一期</span>' if idx == 0 else ""
        report_link = (
            f'<a class="read-btn" href="{html.escape(ep["report_rel"])}">阅读当日完整综述 →</a>'
            if ep.get("report_rel")
            else ""
        )
        audio_html = (
            f'<audio controls preload="metadata" src="{html.escape(ep["mp3_rel"])}" type="audio/mpeg"></audio>'
            if ep.get("mp3_rel")
            else '<p class="summary">（本期仅提供文字综述，或音频已超过30天滚动保留期）</p>'
        )
        cards_html.append(
            f"""
        <article class="card">
          <div class="meta">
            <span class="date">{html.escape(ep['date'])}</span>
            {badge}
          </div>
          <h2>前沿科技每日学术综述 · {html.escape(ep['date'])}</h2>
          <p class="summary">{html.escape(ep.get('summary', ''))}</p>
          {audio_html}
          <div class="actions">
            <div class="speeds">
              <button onclick="setRate(this, 1.0)">1.0x</button>
              <button onclick="setRate(this, 1.25)">1.25x</button>
              <button onclick="setRate(this, 1.5)">1.5x</button>
              <button onclick="setRate(this, 2.0)">2.0x</button>
            </div>
            {report_link}
          </div>
        </article>"""
        )

    index_html = f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Parallax · 前沿科技每日学术播客与文稿</title>
  <style>
    :root {{ color-scheme: dark; --bg: #0b0f17; --card: #131a26; --text: #e6edf3; --muted: #8b949e; --accent: #58a6ff; }}
    body {{ margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: var(--bg); color: var(--text); line-height: 1.6; }}
    .wrap {{ max-width: 760px; margin: 0 auto; padding: 32px 18px 64px; }}
    header {{ margin-bottom: 28px; }}
    h1 {{ font-size: 1.6rem; margin: 0 0 8px; }}
    .sub {{ color: var(--muted); font-size: 0.95rem; margin: 0 0 14px; }}
    .rss-btn {{ display: inline-block; padding: 7px 14px; border-radius: 8px; background: rgba(88,166,255,0.14); color: var(--accent); text-decoration: none; font-size: 0.88rem; border: 1px solid rgba(88,166,255,0.35); cursor: pointer; }}
    .card {{ background: var(--card); border: 1px solid #222c3c; border-radius: 14px; padding: 18px; margin-bottom: 16px; }}
    .meta {{ display: flex; align-items: center; gap: 10px; font-size: 0.85rem; color: var(--muted); }}
    .badge {{ background: #1f6feb; color: #fff; padding: 2px 8px; border-radius: 999px; font-size: 0.75rem; }}
    h2 {{ font-size: 1.12rem; margin: 8px 0; }}
    .summary {{ font-size: 0.9rem; color: var(--muted); margin: 0 0 12px; }}
    audio {{ width: 100%; margin-top: 4px; }}
    .actions {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 10px; margin-top: 10px; }}
    .speeds {{ display: flex; gap: 8px; }}
    .speeds button {{ background: #1c2433; color: var(--text); border: 1px solid #2c384d; border-radius: 6px; padding: 4px 10px; font-size: 0.8rem; cursor: pointer; }}
    .speeds button:hover {{ border-color: var(--accent); color: var(--accent); }}
    .read-btn {{ color: var(--accent); text-decoration: none; font-size: 0.88rem; font-weight: 500; }}
    .read-btn:hover {{ text-decoration: underline; }}
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <h1>Parallax · 前沿科技每日学术播客与文稿</h1>
      <p class="sub">碳基生命 → 碳硅融合 → 硅基智能与物理底座 · 每日 07:00 自动归档（近30天同源在线播客 + 永久全文库）</p>
      <a class="rss-btn" href="feed.xml" target="_blank">订阅 Podcast RSS</a>
    </header>
    {''.join(cards_html)}
  </div>
  <script>
    function setRate(btn, rate) {{
      const audio = btn.closest('.card').querySelector('audio');
      if (audio) {{ audio.playbackRate = rate; audio.play(); }}
    }}
  </script>
</body>
</html>
"""
    (docs_dir / "index.html").write_text(index_html, encoding="utf-8")

    rss_items = []
    for ep in episodes:
        if not ep.get("mp3_rel"):
            continue
        ep_url = f"{base_url}/{ep['mp3_rel']}"
        try:
            pub_dt = dt.datetime.strptime(ep["date"], "%Y-%m-%d").replace(
                hour=7, tzinfo=dt.timezone(dt.timedelta(hours=8))
            )
        except ValueError:
            pub_dt = dt.datetime.now(dt.timezone.utc)
        rss_items.append(
            f"""    <item>
      <title>前沿科技每日学术综述 · {html.escape(ep['date'])}</title>
      <description>{html.escape(ep.get('summary', ''))}</description>
      <pubDate>{format_datetime(pub_dt)}</pubDate>
      <guid isPermaLink="false">parallax-{html.escape(ep['date'])}</guid>
      <enclosure url="{html.escape(ep_url)}" length="{ep.get('size', 0)}" type="audio/mpeg" />
    </item>"""
        )

    feed_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd">
  <channel>
    <title>Parallax · 前沿科技每日学术播客</title>
    <link>{html.escape(base_url)}</link>
    <description>每日 07:00 自动凝结前沿科技学术综述与深度音频解读</description>
    <language>zh-cn</language>
    <itunes:author>Parallax RSI System</itunes:author>
    <link rel="self" href="{html.escape(rss_url)}" />
{chr(10).join(rss_items)}
  </channel>
</rss>
"""
    (docs_dir / "feed.xml").write_text(feed_xml, encoding="utf-8")
    return docs_dir / "index.html"
