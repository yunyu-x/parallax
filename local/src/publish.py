"""Publish one episode to the local docs/ tree (GitHub Pages source).

Writes episodes/<date>/report.md + report.html (styled, UTF-8) +
audio_briefing.mp3 + meta.json, regenerates index.html and feed.xml,
and prunes audio older than AUDIO_KEEP_DAYS (text is kept forever).
The actual git push goes through the custom.github-parallax connector
helper, not from here.
"""
from __future__ import annotations

import html
import json
import re
import shutil
from datetime import date
from pathlib import Path

AUDIO_KEEP_DAYS = 7

NAV_MAIN = '<nav class="top"><a class="on" href="index.html">每日综述</a><a href="x/index.html">X 每日热点</a></nav>'
NAV_X = '<nav class="top"><a href="../index.html">每日综述</a><a class="on" href="index.html">X 每日热点</a></nav>'

CSS = """
:root{--bg:#f7f5f0;--card:#fff;--ink:#1c1a17;--muted:#6f6a61;--line:#e5e0d5;--accent:#b3541e;--accent-soft:#f3e2d3}
@media (prefers-color-scheme:dark){:root{--bg:#16140f;--card:#201d16;--ink:#ece7db;--muted:#a39a89;--line:#37332a;--accent:#e08a4c;--accent-soft:#3a2a1a}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,"PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif;line-height:1.75}
.wrap{max-width:760px;margin:0 auto;padding:32px 20px 64px}
header.site{padding:28px 0 8px;border-bottom:2px solid var(--ink);margin-bottom:28px}
header.site h1{font-size:30px;margin:0 0 6px;letter-spacing:.02em}
header.site p{margin:0;color:var(--muted);font-size:15px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:22px 24px;margin:0 0 20px}
.card .date{font-size:13px;color:var(--accent);font-weight:600;letter-spacing:.08em}
.card .badge{display:inline-block;background:var(--accent-soft);color:var(--accent);border-radius:999px;padding:0 10px;font-size:12px;margin-left:8px;vertical-align:1px}
.card h2{font-size:21px;margin:8px 0 10px;line-height:1.45}
.card p.sum{color:var(--muted);font-size:15px;margin:0 0 14px}
.card audio{width:100%;margin:2px 0 10px}
.card .links a{color:var(--accent);text-decoration:none;font-size:14px;margin-right:18px}
.card .links a:hover{text-decoration:underline}
.card .archived{color:var(--muted);font-size:14px}
article.report{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:30px 30px 12px}
article.report h1{font-size:25px;line-height:1.4;margin:0 0 18px}
article.report h2{font-size:20px;margin:26px 0 8px}
article.report h3{font-size:17px;margin:20px 0 6px}
article.report p{margin:0 0 14px;font-size:16px}
article.report blockquote{margin:0 0 14px;padding:10px 16px;border-left:3px solid var(--accent);background:var(--accent-soft);border-radius:0 8px 8px 0}
article.report blockquote p{margin:0}
article.report hr{border:none;border-top:1px solid var(--line);margin:20px 0}
article.report ul,article.report ol{margin:0 0 14px;padding-left:22px}
.back{display:inline-block;margin:18px 0 0;color:var(--accent);text-decoration:none;font-size:14px}
nav.top{display:flex;gap:10px;margin:0 0 22px}
nav.top a{color:var(--muted);text-decoration:none;font-size:14px;padding:4px 14px;border:1px solid var(--line);border-radius:999px;background:var(--card)}
nav.top a.on{color:var(--accent);border-color:var(--accent);font-weight:600}
.xlatest{border-style:dashed}
footer{color:var(--muted);font-size:13px;text-align:center;margin-top:36px}
footer a{color:var(--accent);text-decoration:none}
"""


def _inline_md(text: str) -> str:
    text = html.escape(text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    return text


def md_to_html(md: str) -> str:
    out, para, quote, lst = [], [], [], None

    def flush_para():
        if para:
            out.append("<p>" + _inline_md("".join(para)) + "</p>")
            para.clear()

    def flush_quote():
        if quote:
            out.append("<blockquote><p>" + _inline_md("".join(quote)) + "</p></blockquote>")
            quote.clear()

    def flush_list():
        nonlocal lst
        if lst:
            tag, items = lst
            out.append(f"<{tag}>" + "".join(f"<li>{_inline_md(i)}</li>" for i in items) + f"</{tag}>")
            lst = None

    for raw in md.splitlines():
        line = raw.strip()
        if not line:
            flush_para(); flush_quote(); flush_list(); continue
        m = re.match(r"^(#{1,4})\s+(.*)$", line)
        if m:
            flush_para(); flush_quote(); flush_list()
            out.append(f"<h{len(m.group(1))}>{_inline_md(m.group(2))}</h{len(m.group(1))}>")
            continue
        if line in ("---", "***"):
            flush_para(); flush_quote(); flush_list()
            out.append("<hr>")
            continue
        if line.startswith(">"):
            flush_para(); flush_list()
            quote.append(line.lstrip("> ").strip())
            continue
        m = re.match(r"^[-*]\s+(.*)$", line)
        if m:
            flush_para(); flush_quote()
            if not lst or lst[0] != "ul":
                flush_list(); lst = ("ul", [])
            lst[1].append(m.group(1))
            continue
        m = re.match(r"^\d+[.、]\s+(.*)$", line)
        if m:
            flush_para(); flush_quote()
            if not lst or lst[0] != "ol":
                flush_list(); lst = ("ol", [])
            lst[1].append(m.group(1))
            continue
        flush_quote(); flush_list()
        para.append(line)
    flush_para(); flush_quote(); flush_list()
    return "\n".join(out)


def _page(title: str, body: str) -> str:
    return ("<!DOCTYPE html>\n<html lang=\"zh-CN\">\n<head>\n<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
            f"<title>{html.escape(title)}</title>\n<style>{CSS}</style>\n</head>\n"
            f"<body>\n<div class=\"wrap\">\n{body}\n</div>\n</body>\n</html>\n")


def _episodes(docs: Path):
    eps = []
    ep_dir = docs / "episodes"
    if not ep_dir.exists():
        return eps
    for d in sorted(ep_dir.iterdir(), reverse=True):
        meta_f = d / "meta.json"
        if not meta_f.exists():
            continue
        meta = json.loads(meta_f.read_text(encoding="utf-8"))
        mp3 = d / "audio_briefing.mp3"
        meta["mp3_rel"] = f"episodes/{d.name}/audio_briefing.mp3" if mp3.exists() else None
        meta["size"] = mp3.stat().st_size if mp3.exists() else meta.get("size", 0)
        eps.append(meta)
    return eps


def _render_index_and_feed(docs: Path, base_url: str):
    eps = _episodes(docs)
    cards = []
    for i, e in enumerate(eps):
        badge = '<span class="badge">最新一期</span>' if i == 0 else ""
        if e.get("mp3_rel"):
            player = (f'<audio controls preload="none" src="{e["mp3_rel"]}"></audio>'
                      f'<div class="links"><a href="{e["mp3_rel"]}">下载音频</a>'
                      f'<a href="episodes/{e["date"]}/report.html">阅读文稿</a></div>')
        else:
            player = ('<p class="archived">本期音频已超过 7 天滚动保留期，仅提供文字稿。</p>'
                      f'<div class="links"><a href="episodes/{e["date"]}/report.html">阅读文稿</a></div>')
        sum_src = e.get("overview_text") or e.get("summary", "")
        cards.append(
            f'<section class="card"><div class="date">{e["date"]}{badge}</div>'
            f'<h2>前沿科技每日综述 · {e["date"]}</h2>'
            f'<p class="sum">{html.escape(sum_src[:260])}</p>{player}</section>')
    x_eps = _episodes(docs / "x") if (docs / "x").exists() else []
    x_card = ""
    if x_eps:
        xe = x_eps[0]
        xsum = html.escape((xe.get("overview_text") or xe.get("summary", ""))[:200])
        x_card = ('<section class="card xlatest"><div class="date">X 每日热点 · 最新一期</div>'
                  f'<h2>X 热点速览 · {xe["date"]}</h2><p class="sum">{xsum}</p>'
                  '<div class="links"><a href="x/index.html">进入 X 每日热点 →</a></div></section>')
    body = (f'{NAV_MAIN}'
            '<header class="site"><h1>Parallax · 前沿科技每日综述</h1>'
            '<p>每天一期，约 20 分钟。由浅入深，讲清前沿科技的来龙去脉与证据边界。</p></header>'
            + x_card + "".join(cards)
            + '<footer>音频滚动保留 7 天，文稿永久保留 · <a href="feed.xml">RSS 订阅</a></footer>')
    (docs / "index.html").write_text(_page("Parallax · 前沿科技每日综述", body), encoding="utf-8")
    items = []
    for e in eps:
        if not e.get("mp3_rel"):
            continue
        items.append(
            "<item>"
            f"<title>前沿科技每日综述 {e['date']}</title>"
            f"<link>{base_url}/</link>"
            f"<guid>{base_url}/{e['mp3_rel']}</guid>"
            f"<pubDate>{e['date']}T07:00:00+08:00</pubDate>"
            f"<description>{html.escape(e.get('summary', '')[:300])}</description>"
            f'<enclosure url="{base_url}/{e["mp3_rel"]}" length="{e.get("size", 0)}" type="audio/mpeg"/>'
            "</item>")
    feed = ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<rss version="2.0"><channel>'
            "<title>Parallax 前沿科技每日综述</title>"
            f"<link>{base_url}/</link>"
            "<language>zh-CN</language>"
            + "".join(items) +
            "</channel></rss>\n")
    (docs / "feed.xml").write_text(feed, encoding="utf-8")


def _prune_old_audio(docs: Path):
    eps = _episodes(docs)
    for e in eps[AUDIO_KEEP_DAYS:]:
        mp3 = docs / e["mp3_rel"] if e.get("mp3_rel") else None
        if mp3 and mp3.exists():
            mp3.unlink()
            meta_f = docs / "episodes" / e["date"] / "meta.json"
            meta = json.loads(meta_f.read_text(encoding="utf-8"))
            meta["mp3_rel"] = None
            meta["audio_archived"] = True
            meta_f.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")


def render_episode_page(docs: Path, date_str: str, section: str = ""):
    base = docs / section if section else docs
    ep = base / "episodes" / date_str
    md = (ep / "report.md").read_text(encoding="utf-8")
    back = "../../../index.html" if section else "../../index.html"
    title = "X 每日热点" if section else "前沿科技每日综述"
    body = (f'<article class="report">{md_to_html(md)}</article>'
            f'<a class="back" href="{back}">← 返回全部期次</a>')
    (ep / "report.html").write_text(_page(f"{title} · {date_str}", body), encoding="utf-8")


def render_all_episode_pages(docs: Path):
    ep_dir = docs / "episodes"
    if ep_dir.exists():
        for d in ep_dir.iterdir():
            if (d / "report.md").exists():
                render_episode_page(docs, d.name)


def publish(date_str: str, audio_mp3, report_md: str, docs_dir,
            base_url: str = "https://yunyu-x.github.io/parallax",
            overview_md: str = "") -> Path:
    docs = Path(docs_dir)
    ep = docs / "episodes" / date_str
    ep.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(audio_mp3, ep / "audio_briefing.mp3")
    if overview_md:
        report_md = overview_md.rstrip() + "\n\n---\n\n" + report_md
    (ep / "report.md").write_text(report_md, encoding="utf-8")
    summary = re.sub(r"\s+", " ", report_md).strip()[:400]
    meta = {"date": date_str, "mp3_rel": f"episodes/{date_str}/audio_briefing.mp3",
            "size": (ep / "audio_briefing.mp3").stat().st_size,
            "summary": summary, "has_report": True}
    if overview_md:
        meta["overview_text"] = re.sub(r"[#>*`\-]", "", re.sub(r"\s+", " ", overview_md)).strip()[:400]
    (ep / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    render_episode_page(docs, date_str)
    _prune_old_audio(docs)
    _render_index_and_feed(docs, base_url)
    return ep


def _render_x_index_and_feed(docs: Path, base_url: str):
    xdir = docs / "x"
    eps = _episodes(xdir)
    cards = []
    for i, e in enumerate(eps):
        badge = '<span class="badge">最新一期</span>' if i == 0 else ""
        sum_src = e.get("overview_text") or e.get("summary", "")
        if e.get("mp3_rel"):
            player = (f'<audio controls preload="none" src="{e["mp3_rel"]}"></audio>'
                      f'<div class="links"><a href="{e["mp3_rel"]}">下载音频</a>'
                      f'<a href="episodes/{e["date"]}/report.html">阅读文稿</a></div>')
        else:
            player = ('<p class="archived">本期音频已超过 7 天滚动保留期，仅提供文字稿。</p>'
                      f'<div class="links"><a href="episodes/{e["date"]}/report.html">阅读文稿</a></div>')
        cards.append(
            f'<section class="card"><div class="date">{e["date"]}{badge}</div>'
            f'<h2>X 热点速览 · {e["date"]}</h2>'
            f'<p class="sum">{html.escape(sum_src[:260])}</p>{player}</section>')
    body = (f'{NAV_X}'
            '<header class="site"><h1>Parallax · X 每日热点</h1>'
            '<p>每天一期，5 到 8 分钟。速览前一天 X 上真正热起来的科技话题：发生了什么、为什么热、值不值得信。</p></header>'
            + "".join(cards)
            + '<footer>音频滚动保留 7 天，文稿永久保留 · <a href="feed.xml">RSS 订阅</a></footer>')
    (xdir / "index.html").write_text(_page("Parallax · X 每日热点", body), encoding="utf-8")
    items = []
    for e in eps:
        if not e.get("mp3_rel"):
            continue
        items.append(
            "<item>"
            f"<title>X 每日热点 {e['date']}</title>"
            f"<link>{base_url}/x/</link>"
            f"<guid>{base_url}/x/{e['mp3_rel']}</guid>"
            f"<pubDate>{e['date']}T08:00:00+08:00</pubDate>"
            f"<description>{html.escape(e.get('summary', '')[:300])}</description>"
            f'<enclosure url="{base_url}/x/{e["mp3_rel"]}" length="{e.get("size", 0)}" type="audio/mpeg"/>'
            "</item>")
    feed = ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<rss version="2.0"><channel>'
            "<title>Parallax X 每日热点</title>"
            f"<link>{base_url}/x/</link>"
            "<language>zh-CN</language>"
            + "".join(items) +
            "</channel></rss>\n")
    (xdir / "feed.xml").write_text(feed, encoding="utf-8")


def publish_x_episode(date_str: str, audio_mp3, report_md: str, docs_dir,
                      base_url: str = "https://yunyu-x.github.io/parallax",
                      overview_md: str = "") -> Path:
    docs = Path(docs_dir)
    xdir = docs / "x"
    ep = xdir / "episodes" / date_str
    ep.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(audio_mp3, ep / "audio_briefing.mp3")
    if overview_md:
        report_md = overview_md.rstrip() + "\n\n---\n\n" + report_md
    (ep / "report.md").write_text(report_md, encoding="utf-8")
    summary = re.sub(r"\s+", " ", report_md).strip()[:400]
    meta = {"date": date_str, "mp3_rel": f"episodes/{date_str}/audio_briefing.mp3",
            "size": (ep / "audio_briefing.mp3").stat().st_size,
            "summary": summary, "has_report": True}
    if overview_md:
        meta["overview_text"] = re.sub(r"[#>*`\-]", "", re.sub(r"\s+", " ", overview_md)).strip()[:400]
    (ep / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    render_episode_page(docs, date_str, section="x")
    eps = _episodes(xdir)
    for e in eps[AUDIO_KEEP_DAYS:]:
        mp3 = xdir / e["mp3_rel"] if e.get("mp3_rel") else None
        if mp3 and mp3.exists():
            mp3.unlink()
            meta_f = xdir / "episodes" / e["date"] / "meta.json"
            m2 = json.loads(meta_f.read_text(encoding="utf-8"))
            m2["mp3_rel"] = None
            m2["audio_archived"] = True
            meta_f.write_text(json.dumps(m2, ensure_ascii=False, indent=2), encoding="utf-8")
    _render_x_index_and_feed(docs, base_url)
    _render_index_and_feed(docs, base_url)
    return ep


if __name__ == "__main__":
    print("publish module ok, AUDIO_KEEP_DAYS =", AUDIO_KEEP_DAYS, "| today:", date.today())
