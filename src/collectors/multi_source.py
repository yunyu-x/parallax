from __future__ import annotations

import datetime as dt
import os
import re
from dataclasses import dataclass, asdict
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import List, Set
import feedparser
import httpx
import yaml

HEADERS = {"User-Agent": "Parallax-Frontier-Bot/0.2 (+https://github.com/yunyu-x/parallax)"}
URL_RE = re.compile(r"https?://[^\s\)\]>]+")


@dataclass
class RawItem:
    title: str
    url: str
    source: str
    category: str
    published: str
    summary: str
    grade_hint: str = "B"


def _load_recent_used_urls(days: int = 7) -> Set[str]:
    """加载过去 N 天日报中已收录的 URL，防止跨日重复。"""
    used: Set[str] = set()
    reports_root = Path("data/daily_reports")
    if not reports_root.exists():
        return used
    for day_dir in sorted(reports_root.iterdir(), reverse=True)[:days]:
        if not day_dir.is_dir():
            continue
        for fname in ("human_report.md", "agent_iteration_data.json"):
            fp = day_dir / fname
            if fp.exists():
                used.update(URL_RE.findall(fp.read_text(encoding="utf-8")))
    return used


def _within_lookback(published_str: str, lookback_hours: int) -> bool:
    if not published_str:
        return True
    cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=lookback_hours)
    try:
        parsed = parsedate_to_datetime(published_str)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed >= cutoff
    except Exception:
        pass
    try:
        iso = published_str.replace("Z", "+00:00")
        parsed = dt.datetime.fromisoformat(iso)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed >= cutoff
    except Exception:
        return True


def fetch_arxiv(categories: List[str], lookback_hours: int, max_per_cat: int = 5) -> List[RawItem]:
    items: List[RawItem] = []
    with httpx.Client(timeout=15.0, headers=HEADERS, follow_redirects=True) as client:
        for cat in categories:
            api_url = (
                f"https://export.arxiv.org/api/query?search_query=cat:{cat}"
                f"&sortBy=submittedDate&sortOrder=descending&max_results={max_per_cat}"
            )
            try:
                resp = client.get(api_url)
                if resp.status_code != 200:
                    continue
                feed = feedparser.parse(resp.text)
            except Exception as exc:
                print(f"[WARN] arXiv fetch failed for {cat}: {exc}")
                continue
            for entry in feed.entries:
                pub = getattr(entry, "published", "")
                if not _within_lookback(pub, max(lookback_hours, 72)):
                    continue
                items.append(
                    RawItem(
                        title=entry.title.replace("\n", " ").strip(),
                        url=entry.link,
                        source=f"arXiv:{cat}",
                        category="paper",
                        published=pub,
                        summary=entry.summary.replace("\n", " ").strip()[:1200],
                        grade_hint="B",
                    )
                )
    return items


def fetch_rss_feeds(feeds: List[dict], lookback_hours: int, max_per_feed: int = 6) -> List[RawItem]:
    items: List[RawItem] = []
    with httpx.Client(timeout=15.0, headers=HEADERS, follow_redirects=True) as client:
        for f in feeds:
            try:
                resp = client.get(f["url"])
                if resp.status_code != 200:
                    continue
                parsed = feedparser.parse(resp.text)
            except Exception as exc:
                print(f"[WARN] RSS fetch failed for {f.get('name')}: {exc}")
                continue
            for entry in parsed.entries[:max_per_feed]:
                pub = getattr(entry, "published", "") or getattr(entry, "updated", "")
                if not _within_lookback(pub, lookback_hours):
                    continue
                items.append(
                    RawItem(
                        title=getattr(entry, "title", "").strip(),
                        url=getattr(entry, "link", "").strip(),
                        source=f["name"],
                        category="news_or_journal",
                        published=pub,
                        summary=getattr(entry, "summary", "")[:900],
                        grade_hint=f.get("default_grade_hint", "C"),
                    )
                )
    return items


def _fetch_github_readme_excerpt(client: httpx.Client, full_name: str) -> str:
    try:
        resp = client.get(
            f"https://api.github.com/repos/{full_name}/readme",
            headers={"Accept": "application/vnd.github.raw+json"},
        )
        if resp.status_code == 200:
            return resp.text.strip()[:1200]
    except Exception:
        pass
    return ""


def fetch_github_trending(topics: List[str], max_per_topic: int = 3) -> List[RawItem]:
    items: List[RawItem] = []
    headers = {**HEADERS, "Accept": "application/vnd.github+json"}
    token = os.getenv("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=14)).strftime("%Y-%m-%d")
    with httpx.Client(timeout=15.0, headers=headers) as client:
        for topic in topics:
            try:
                resp = client.get(
                    "https://api.github.com/search/repositories",
                    params={
                        "q": f"topic:{topic} pushed:>={since}",
                        "sort": "stars",
                        "order": "desc",
                        "per_page": max_per_topic,
                    },
                )
                if resp.status_code != 200:
                    continue
            except Exception as exc:
                print(f"[WARN] GitHub topic fetch failed for {topic}: {exc}")
                continue
            for repo in resp.json().get("items", []):
                full_name = repo["full_name"]
                desc = (repo.get("description") or "").strip()
                readme_excerpt = _fetch_github_readme_excerpt(client, full_name)
                combined_summary = f"{desc}\n[README摘要]: {readme_excerpt}" if readme_excerpt else desc
                items.append(
                    RawItem(
                        title=f"{full_name} (★{repo['stargazers_count']})",
                        url=repo["html_url"],
                        source=f"GitHub:{topic}",
                        category="open_source",
                        published=repo.get("pushed_at", ""),
                        summary=combined_summary[:1400],
                        grade_hint="B",
                    )
                )
    return items


def collect_all(config_path: Path = Path("config/sources.yaml")) -> List[dict]:
    cfg = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    lookback_hours = int(os.getenv("LOOKBACK_HOURS", "48"))
    used_urls = _load_recent_used_urls(days=7)

    papers = fetch_arxiv(cfg.get("arxiv_categories", []), lookback_hours=lookback_hours)
    journals = fetch_rss_feeds(cfg.get("rss_feeds", []), lookback_hours=lookback_hours)
    repos = fetch_github_trending(cfg.get("github_topics", []))

    def _filter_unique(bucket: List[RawItem], quota: int, seen: Set[str]) -> List[dict]:
        out: List[dict] = []
        for item in bucket:
            if not item.url or item.url in seen or item.url in used_urls:
                continue
            seen.add(item.url)
            out.append(asdict(item))
            if len(out) >= quota:
                break
        return out

    # 配额平衡采样：确保论文、期刊产业与 GitHub 开源项目均不会被截断
    seen_urls: Set[str] = set()
    balanced: List[dict] = []
    balanced.extend(_filter_unique(papers, quota=15, seen=seen_urls))
    balanced.extend(_filter_unique(journals, quota=15, seen=seen_urls))
    balanced.extend(_filter_unique(repos, quota=10, seen=seen_urls))
    print(f"[INFO] Collected balanced pool: {len(balanced)} items (lookback={lookback_hours}h, deduped against {len(used_urls)} recent URLs)")
    return balanced
