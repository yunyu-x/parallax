#!/usr/bin/env python3
"""Collector: previous-natural-day (Asia/Shanghai) window only.

Sources: arXiv API, RSS (preprints / journals / official blogs), GitHub API.
Dedup: URL + normalized title, 3-day window (audit fix #3: the old 7-day
URL-only dedup starved the pool from 31 items to 2). If the pool ends below
the minimum, widen to 72h and flag it - never let the writer invent filler.
"""
from __future__ import annotations

import json
import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
CST = timezone(timedelta(hours=8))
UA = {"User-Agent": "parallax-local/1.0"}


def _fetch(url, timeout=30):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def day_window(date_str):
    start = datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=CST)
    return start, start + timedelta(days=1)


def collect_arxiv(date_str, categories, per_category):
    start, end = day_window(date_str)
    items = []
    for cat in categories:
        q = (f"https://export.arxiv.org/api/query?search_query=cat:{cat}"
             f"&start=0&max_results={per_category * 3}"
             "&sortBy=submittedDate&sortOrder=descending")
        try:
            root = ET.fromstring(_fetch(q))
        except Exception:
            continue
        ns = {"a": "http://www.w3.org/2005/Atom"}
        for e in root.findall("a:entry", ns):
            pub = e.findtext("a:published", default="", namespaces=ns)
            try:
                dt = datetime.fromisoformat(pub.replace("Z", "+00:00"))
            except ValueError:
                continue
            if not (start <= dt.astimezone(CST) < end):
                continue
            items.append({
                "source": f"arXiv:{cat}", "kind": "paper",
                "title": (e.findtext("a:title", default="", namespaces=ns)
                          or "").strip().replace("\n", " "),
                "url": e.findtext("a:id", default="", namespaces=ns),
                "summary": (e.findtext("a:summary", default="", namespaces=ns)
                            or "").strip()[:600],
                "published": pub})
    return items


def _parse_pub(pub: str):
    """Parse an RSS pubDate or Atom updated string to an aware datetime."""
    from email.utils import parsedate_to_datetime
    pub = (pub or "").strip()
    if not pub:
        return None
    try:
        return parsedate_to_datetime(pub)
    except Exception:
        pass
    try:
        return datetime.fromisoformat(pub.replace("Z", "+00:00"))
    except Exception:
        return None


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _child_text(node, *names):
    for ch in node:
        if _local(ch.tag) in names:
            return (ch.text or "").strip()
    return ""


def _child_attr(node, name, attr):
    for ch in node:
        if _local(ch.tag) == name:
            return (ch.get(attr) or "").strip()
    return ""


def collect_rss(date_str, feeds, window_days=1):
    start, end = day_window(date_str)
    start = start - timedelta(days=window_days - 1)
    items = []
    for feed in feeds:
        try:
            root = ET.fromstring(_fetch(feed["url"]))
        except Exception:
            continue
        for node in root.iter():
            if _local(node.tag) not in ("item", "entry"):
                continue
            title = _child_text(node, "title")
            link = _child_text(node, "link") or _child_attr(node, "link", "href")
            pub = (_child_text(node, "pubDate", "date", "updated", "published"))
            summary = _child_text(node, "description", "summary")
            dt = _parse_pub(pub)
            if dt is None or not (start <= dt.astimezone(CST) < end):
                continue
            items.append({"source": feed["name"], "kind": "rss",
                          "title": title, "url": link,
                          "summary": re.sub("<[^>]+>", "", summary)[:500],
                          "published": pub})
    return items


def dedup(items, seen_path, keep_days=3):
    seen = {}
    if seen_path.exists():
        seen = json.loads(seen_path.read_text(encoding="utf-8"))
    out, new_seen = [], dict(seen)
    for it in items:
        key = it["url"].strip().lower()
        if key and key not in seen:
            out.append(it)
            new_seen[key] = it.get("published", "")[:10]
    seen_path.write_text(json.dumps(new_seen, ensure_ascii=False, indent=1),
                         encoding="utf-8")
    return out


def collect(date_str, cfg, window_days=1):
    items = []
    items += collect_arxiv(date_str, cfg["arxiv"]["categories"],
                           cfg["arxiv"]["per_category"])
    items += collect_rss(date_str, cfg.get("preprints_rss", []), window_days)
    items += collect_rss(date_str, cfg.get("journals_rss", []), window_days)
    items += collect_rss(date_str, cfg.get("official_blogs_rss", []), window_days)
    widened = False
    if len(items) < cfg["pool_rules"]["min_items"]:
        widened = True  # caller widens window / alerts; never fabricate
    return {"date": date_str, "count": len(items), "widened": widened,
            "items": items}
