from __future__ import annotations

import re
from dataclasses import dataclass, asdict
from typing import Dict, List
import httpx

URL_PATTERN = re.compile(r"https?://[^\s\)\]>]+")
OVERCLAIM_PATTERNS = [
    (re.compile(r"(小鼠|动物实验).{0,30}(彻底攻克|人类治愈|已可临床普及)"), "RL-002"),
    (re.compile(r"(仿真|模拟).{0,25}(已实现大规模量产|全面落地)"), "RL-002"),
]


@dataclass
class VerificationResult:
    passed: bool
    urls_checked: int
    broken_urls: List[str]
    violations: List[Dict[str, str]]

    def to_dict(self) -> dict:
        return asdict(self)


def verify_markdown(text: str, check_live_urls: bool = True) -> VerificationResult:
    urls = sorted(set(URL_PATTERN.findall(text)))
    violations: List[Dict[str, str]] = []
    broken_urls: List[str] = []

    if not urls:
        violations.append({"code": "RL-001", "detail": "文稿中未检测到任何可溯源 URL"})

    if check_live_urls and urls:
        with httpx.Client(timeout=10.0, follow_redirects=True) as client:
            for url in urls:
                try:
                    resp = client.head(url)
                    if resp.status_code >= 400:
                        resp = client.get(url)
                    if resp.status_code >= 400:
                        broken_urls.append(f"{url} (HTTP {resp.status_code})")
                except Exception as exc:
                    broken_urls.append(f"{url} ({type(exc).__name__})")

    if broken_urls:
        violations.append({"code": "RL-001", "detail": f"存在不可达 URL: {', '.join(broken_urls[:5])}"})

    for pattern, code in OVERCLAIM_PATTERNS:
        if pattern.search(text):
            violations.append({"code": code, "detail": f"命中跨尺度外推高危表述: {pattern.pattern}"})

    return VerificationResult(
        passed=len(violations) == 0,
        urls_checked=len(urls),
        broken_urls=broken_urls,
        violations=violations,
    )
