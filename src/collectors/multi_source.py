from __future__ import annotations

import datetime as dt
import os
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import List
import feedparser
import httpx
import yaml


@dataclass
class RawItem:
    title: str
    url: str
    source: str
    category: str
    published: str
    summary: str
    grade_hint: str = "B"


def fetch_arxiv(categories: List[str], max_per_cat: int = 5) -> List[RawItem]:
    items: List[RawItem] = []
    for cat in categories:
        api_url = (
            f"https://export.arxiv.org/api/query?search_query=cat:{cat}"
            f"&sortBy=submittedDate&sortOrder=descending&max_results={max_per_cat}"
        )
        feed = feedparser.parse(api_url)
        for entry in feed.entries:
            items.append(
                RawItem(
                    title=entry.title.replace("\n", " ").strip(),
                    url=entry.link,
                    source=f"arXiv:{cat}",
                    category="paper",
                    published=getattr(entry, "published", ""),
                    summary=entry.summary.replace("\n", " ").strip()[:600],
                    grade_hint="B",
                )
            )
    return items


def fetch_rss_feeds(feeds: List[dict], max_per_feed: int = 6) -> List[RawItem]:
    items: List[RawItem] = []
    for f in feeds:
        parsed = feedparser.parse(f["url"])
        for entry in parsed.entries[:max_per_feed]:
            items.append(
                RawItem(
                    title=getattr(entry, "title", "").strip(),
                    url=getattr(entry, "link", "").strip(),
                    source=f["name"],
                    category="news_or_journal",
                    published=getattr(entry, "published", ""),
                    summary=getattr(entry, "summary", "")[:600],
                    grade_hint=f.get("default_grade_hint", "C"),
                )
            )
    return items


def fetch_github_trending(topics: List[str], max_per_topic: int = 3) -> List[RawItem]:
    items: List[RawItem] = []
    headers = {"Accept": "application/vnd.github+json"}
    token = os.getenv("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=14)).strftime("%Y-%m-%d")
    with httpx.Client(timeout=15.0, headers=headers) as client:
        for topic in topics:
            resp = client.get(
                "https://api.github.com/search/repositories",
                params={"q": f"topic:{topic} pushed:>={since}", "sort": "stars", "order": "desc", "per_page": max_per_topic},
            )
            if resp.status_code != 200:
                continue
            for repo in resp.json().get("items", []):
                items.append(
                    RawItem(
                        title=f"{repo['full_name']} (★{repo['stargazers_count']})",
                        url=repo["html_url"],
                        source=f"GitHub:{topic}",
                        category="open_source",
                        published=repo.get("pushed_at", ""),
                        summary=(repo.get("description") or "")[:400],
                        grade_hint="B",
                    )
                )
    return items


def collect_all(config_path: Path = Path("config/sources.yaml")) -> List[dict]:
    cfg = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    results: List[RawItem] = []
    results.extend(fetch_arxiv(cfg.get("arxiv_categories", [])))
    results.extend(fetch_rss_feeds(cfg.get("rss_feeds", [])))
    results.extend(fetch_github_trending(cfg.get("github_topics", [])))

    # URL 去重
    seen = set()
    deduped = []
    for item in results:
        if item.url and item.url not in seen:
            seen.add(item.url)
            deduped.append(asdict(item))
    return deduped
