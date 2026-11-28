from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import re
from dataclasses import dataclass, asdict, field
from typing import Dict, List, Tuple
import httpx

URL_PATTERN = re.compile(r"https?://[^\s\)\]>]+")
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; ParallaxVerifier/0.2; +https://github.com/yunyu-x/parallax)"}

OVERCLAIM_PATTERNS = [
    (re.compile(r"(小鼠|动物实验).{0,30}(彻底攻克|人类治愈|已可临床普及)"), "RL-002"),
    (re.compile(r"(仿真|模拟).{0,25}(已实现大规模量产|全面落地)"), "RL-002"),
]
LIMITATION_PATTERN = re.compile(r"(局限|约束|瓶颈|风险|待证|样本量)")
MARKDOWN_SYNTAX_PATTERN = re.compile(r"(^#{1,6}\s|\*\*|__|```|\[[^\]]+\]\(https?://)", re.MULTILINE)


@dataclass
class VerificationResult:
    passed: bool
    urls_checked: int
    broken_urls: List[str]
    protected_urls: List[str] = field(default_factory=list)
    violations: List[Dict[str, str]] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def _check_single_url(url: str) -> Tuple[str, str]:
    """返回 (status_kind, detail)，区分真死链(broken)与反爬保护(protected)。"""
    clean_url = url.rstrip(".,;\"'")
    try:
        with httpx.Client(timeout=10.0, follow_redirects=True, headers=HEADERS) as client:
            resp = client.head(clean_url)
            if resp.status_code in (403, 405, 429):
                resp = client.get(clean_url)
            if resp.status_code < 400:
                return ("ok", clean_url)
            if resp.status_code in (401, 403, 429):
                # 权威期刊/社区常返回 403/429 反爬，不误杀为死链
                return ("protected", f"{clean_url} (HTTP {resp.status_code})")
            return ("broken", f"{clean_url} (HTTP {resp.status_code})")
    except Exception as exc:
        return ("broken", f"{clean_url} ({type(exc).__name__})")


def verify_markdown(text: str | None, check_live_urls: bool = True) -> VerificationResult:
    text = text or ""
    urls = sorted({u.rstrip(".,;\"'") for u in URL_PATTERN.findall(text)})
    violations: List[Dict[str, str]] = []
    broken_urls: List[str] = []
    protected_urls: List[str] = []

    if not urls:
        violations.append({"code": "RL-001", "detail": "文稿中未检测到任何可溯源 URL"})

    if check_live_urls and urls:
        with ThreadPoolExecutor(max_workers=8) as pool:
            futures = [pool.submit(_check_single_url, u) for u in urls]
            for fut in as_completed(futures):
                kind, detail = fut.result()
                if kind == "broken":
                    broken_urls.append(detail)
                elif kind == "protected":
                    protected_urls.append(detail)

    if broken_urls:
        violations.append({"code": "RL-001", "detail": f"存在真死链 URL: {', '.join(broken_urls[:5])}"})

    for pattern, code in OVERCLAIM_PATTERNS:
        if pattern.search(text):
            violations.append({"code": code, "detail": f"命中跨尺度外推高危表述: {pattern.pattern}"})

    if text.strip() and not LIMITATION_PATTERN.search(text):
        violations.append({"code": "RL-003", "detail": "文稿缺少方法学局限、工程约束或风险披露"})

    return VerificationResult(
        passed=len(violations) == 0,
        urls_checked=len(urls),
        broken_urls=broken_urls,
        protected_urls=protected_urls,
        violations=violations,
    )


def verify_audio_script(script_text: str | None) -> VerificationResult:
    """校验音频口播稿是否包含原始 URL 或未清理的 Markdown 标记（RL-004）。"""
    text = script_text or ""
    violations: List[Dict[str, str]] = []
    if URL_PATTERN.search(text):
        violations.append({"code": "RL-004", "detail": "音频口播稿包含原始 URL"})
    if MARKDOWN_SYNTAX_PATTERN.search(text):
        violations.append({"code": "RL-004", "detail": "音频口播稿包含未清理的 Markdown 语法标记"})
    return VerificationResult(
        passed=len(violations) == 0,
        urls_checked=0,
        broken_urls=[],
        violations=violations,
    )
