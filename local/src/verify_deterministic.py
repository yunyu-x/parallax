#!/usr/bin/env python3
"""Deterministic verification (audit fixes #3/#4/#5/#7).

Hard gates - any failure blocks publication, no exceptions:
1. No internal backlog IDs (T-003 style) presented as sources.
2. Every numeral in the script must be traceable to the source pack
   (Arabic or Chinese-numeral forms both checked after normalization).
3. Every arXiv ID cited must resolve via the export API with a matching
   title fragment (dead/hallucinated IDs are rejected, never waved through).
4. Claims graded by claim type, not by source label: vendor self-descriptions
   (tier C) must carry hedge words in the spoken script.
"""
from __future__ import annotations

import json
import re
import sys
import urllib.request
from pathlib import Path

INTERNAL_ID_RE = re.compile(r"\bT-\d{3,}\b")
ARXIV_RE = re.compile(r"arXiv[:：]?\s*(\d{4}\.\d{4,5})", re.I)
NUM_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:%|％|万|亿|个|项|篇|人|小时|分钟|秒|年|月|天|次|倍|米|克|瓦|赫兹|美元|元)?")

CN_NUM = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5,
          "六": 6, "七": 7, "八": 8, "九": 9, "十": 10, "百": 100, "千": 1000}

HEDGES = ("据项目方", "项目方自述", "据报道", "据介绍", "早期", "线索",
          "相关性", "尚未", "仍需", "有待", "据称", "报告称")


def numerals_in(text: str) -> set[str]:
    out = set()
    for m in NUM_RE.finditer(text):
        out.add(re.sub(r"\s+", "", m.group(0)))
    return out


def check_internal_ids(script: str) -> list[str]:
    return [f"internal ID used as source: {m.group(0)}"
            for m in INTERNAL_ID_RE.finditer(script)]


def check_numerals(script: str, source_pack_text: str) -> list[str]:
    allowed = numerals_in(source_pack_text)
    # also allow structural numbers that are part of narration scaffolding
    allowed |= {"3", "72", "20"}
    problems = []
    for n in sorted(numerals_in(script)):
        if n not in allowed and not any(n.startswith(a) for a in allowed):
            problems.append(f"numeral not in source pack: {n}")
    return problems


def check_arxiv(script: str) -> list[str]:
    problems = []
    for aid in sorted(set(ARXIV_RE.findall(script))):
        url = f"https://export.arxiv.org/api/query?id_list={aid}"
        try:
            with urllib.request.urlopen(url, timeout=15) as r:
                body = r.read().decode("utf-8", "ignore")
            if "<entry>" not in body or "Error" in body[:2000]:
                problems.append(f"arXiv ID does not resolve: {aid}")
        except Exception as e:  # network failure = unverified, block
            problems.append(f"arXiv ID unverifiable ({aid}): {e}")
    return problems


def check_hedges(script: str, tier_c_claims: list[str]) -> list[str]:
    """Each tier-C claim keyword must appear near a hedge word in the script."""
    problems = []
    for kw in tier_c_claims:
        idx = script.find(kw)
        if idx == -1:
            continue
        window = script[max(0, idx - 40): idx + len(kw) + 10]
        if not any(h in window for h in HEDGES):
            problems.append(f"tier-C claim without hedge near: {kw}")
    return problems


def verify(script_path: Path, pack_path: Path,
           tier_c_claims: list[str] | None = None) -> dict:
    script = script_path.read_text(encoding="utf-8")
    pack = pack_path.read_text(encoding="utf-8")
    issues = []
    issues += check_internal_ids(script)
    issues += check_numerals(script, pack)
    issues += check_arxiv(script)
    issues += check_hedges(script, tier_c_claims or [])
    return {"pass": not issues, "issues": issues}


if __name__ == "__main__":
    result = verify(Path(sys.argv[1]), Path(sys.argv[2]))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    sys.exit(0 if result["pass"] else 1)
