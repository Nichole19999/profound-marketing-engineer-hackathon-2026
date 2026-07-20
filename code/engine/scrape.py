"""
批量网页抓取 —— 当你的输入是"一个域名下的几百个页面"时用它。

典型用法（贴合你看过的那个 FAQ agent 的放大版）：
    urls = discover_urls("https://example.com")   # 从 sitemap 找全站 URL
    pages = scrape_many(urls[:500])                # 并发抓 500 页
然后把每页内容喂进 engine.llm.run_batch 去并行产 AEO 内容。
"""

from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass

import httpx

try:
    from selectolax.parser import HTMLParser  # 轻量快，pip install selectolax
    _HAS_SELECTOLAX = True
except ImportError:
    _HAS_SELECTOLAX = False


@dataclass
class Page:
    url: str
    ok: bool
    text: str = ""
    title: str = ""
    error: str = ""


def _extract_text(html: str) -> tuple[str, str]:
    if _HAS_SELECTOLAX:
        tree = HTMLParser(html)
        for tag in tree.css("script, style, nav, footer, header"):
            tag.decompose()
        title = tree.css_first("title")
        title_text = title.text(strip=True) if title else ""
        body = tree.body
        text = body.text(separator=" ", strip=True) if body else ""
        return title_text, re.sub(r"\s+", " ", text)[:8000]
    # 退化方案：粗暴去标签
    text = re.sub(r"<[^>]+>", " ", html)
    return "", re.sub(r"\s+", " ", text)[:8000]


def discover_urls(domain: str, limit: int = 1000) -> list[str]:
    """从 /sitemap.xml 取全站 URL；取不到就只返回首页。"""
    domain = domain.rstrip("/")
    try:
        r = httpx.get(f"{domain}/sitemap.xml", timeout=30.0, follow_redirects=True)
        if r.status_code == 200:
            urls = re.findall(r"<loc>(.*?)</loc>", r.text)
            return urls[:limit]
    except Exception:  # noqa: BLE001
        pass
    return [domain]


async def _scrape_one(client: httpx.AsyncClient, url: str, sem: asyncio.Semaphore) -> Page:
    async with sem:
        try:
            r = await client.get(url, timeout=30.0, follow_redirects=True)
            if r.status_code != 200:
                return Page(url=url, ok=False, error=f"http {r.status_code}")
            title, text = _extract_text(r.text)
            return Page(url=url, ok=True, text=text, title=title)
        except Exception as e:  # noqa: BLE001
            return Page(url=url, ok=False, error=str(e))


async def _scrape_many_async(urls: list[str], max_concurrency: int = 20) -> list[Page]:
    sem = asyncio.Semaphore(max_concurrency)
    headers = {"User-Agent": "Mozilla/5.0 (hackathon scale-engine)"}
    async with httpx.AsyncClient(headers=headers) as client:
        return list(await asyncio.gather(*(_scrape_one(client, u, sem) for u in urls)))


def scrape_many(urls: list[str], max_concurrency: int = 20) -> list[Page]:
    return asyncio.run(_scrape_many_async(urls, max_concurrency))
