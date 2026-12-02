#!/usr/bin/env python3
"""Project memory layer: five ledgers that let each episode improve the next."""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
MEM = BASE / "memory"
CST = timezone(timedelta(hours=8))

STAGE_WHITELIST = {"萌芽", "验证", "争议", "落地", "衰退"}


def _load(name, default):
    p = MEM / name
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return default


def _save(name, data):
    MEM.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, indent=2)
    (MEM / name).write_text(text, encoding="utf-8")


def normalize_title(title):
    t = unicodedata.normalize("NFKC", title).lower()
    t = re.sub(r"[\s\-_·•:：,，.。!！?？;；'\"“”‘’()（）\[\]【】]+", "", t)
    return t


def topic_seen(title):
    data = _load("topics.json", {"topics": []})
    key = normalize_title(title)
    return any(normalize_title(t["title"]) == key for t in data["topics"])


def add_topic(title, stage, date):
    if stage not in STAGE_WHITELIST:
        return False
    if topic_seen(title):
        return False
    data = _load("topics.json", {"topics": []})
    data["topics"].append({"title": title, "stage": stage, "added": date})
    _save("topics.json", data)
    return True


def record_source(source, field):
    data = _load("source_ledger.json", {"sources": {}})
    entry = data["sources"].setdefault(
        source, {"used": 0, "rejected": 0, "confirmed": 0, "refuted": 0})
    entry[field] = entry.get(field, 0) + 1
    _save("source_ledger.json", data)


def source_weight(source):
    data = _load("source_ledger.json", {"sources": {}})
    e = data["sources"].get(source)
    if not e:
        return 1.0
    score = (e.get("confirmed", 0) * 2 + e.get("used", 0)
             - e.get("rejected", 0) * 2 - e.get("refuted", 0) * 3)
    return max(0.2, min(2.0, 1.0 + score * 0.1))


def add_anchor(claim, episode_date, due_hours=72):
    data = _load("anchors.json", {"anchors": []})
    base = datetime.strptime(episode_date, "%Y-%m-%d").replace(tzinfo=CST)
    due = base + timedelta(hours=due_hours)
    data["anchors"].append({
        "claim": claim, "from_episode": episode_date,
        "due": due.strftime("%Y-%m-%d"), "status": "open"})
    _save("anchors.json", data)


def due_anchors(today):
    data = _load("anchors.json", {"anchors": []})
    return [a for a in data["anchors"]
            if a["status"] == "open" and a["due"] <= today]


def close_anchor(claim, outcome):
    data = _load("anchors.json", {"anchors": []})
    for a in data["anchors"]:
        if a["claim"] == claim and a["status"] == "open":
            a["status"] = outcome
            _save("anchors.json", data)
            return True
    return False
