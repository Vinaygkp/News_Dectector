import asyncio
import html
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import List, Dict, Any, Optional
from urllib.parse import quote_plus
import httpx

from app.core.logging import get_logger

logger = get_logger("truthlens.rss_service")

# Legitimate public RSS feeds covering all required categories
RSS_FEEDS_BY_CATEGORY: Dict[str, List[Dict[str, str]]] = {
    "world": [
        {"url": "https://feeds.bbci.co.uk/news/world/rss.xml", "source": "BBC World News"},
        {"url": "https://feeds.npr.org/1004/rss.xml", "source": "NPR World"},
    ],
    "politics": [
        {"url": "https://feeds.bbci.co.uk/news/politics/rss.xml", "source": "BBC Politics"},
        {"url": "https://feeds.npr.org/1014/rss.xml", "source": "NPR Politics"},
    ],
    "technology": [
        {"url": "https://feeds.bbci.co.uk/news/technology/rss.xml", "source": "BBC Technology"},
        {"url": "https://feeds.arstechnica.com/arstechnica/index", "source": "Ars Technica"},
    ],
    "business": [
        {"url": "https://feeds.bbci.co.uk/news/business/rss.xml", "source": "BBC Business"},
        {"url": "https://www.cnbc.com/id/100003114/device/rss/rss.html", "source": "CNBC Business"},
    ],
    "sports": [
        {"url": "https://feeds.bbci.co.uk/sport/rss.xml", "source": "BBC Sport"},
        {"url": "https://www.espn.com/espn/rss/news", "source": "ESPN"},
    ],
    "science": [
        {"url": "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml", "source": "BBC Science"},
        {"url": "https://www.sciencedaily.com/rss/all.xml", "source": "ScienceDaily"},
    ],
    "health": [
        {"url": "https://feeds.bbci.co.uk/news/health/rss.xml", "source": "BBC Health"},
        {"url": "https://feeds.npr.org/1128/rss.xml", "source": "NPR Health"},
    ],
    "education": [
        {"url": "https://feeds.bbci.co.uk/news/education/rss.xml", "source": "BBC Education"},
        {"url": "https://feeds.npr.org/1013/rss.xml", "source": "NPR Education"},
    ],
}

TAG_RE = re.compile(r"<[^>]+>")


def _clean_html(raw: Optional[str]) -> str:
    if not raw:
        return ""
    text = html.unescape(raw)
    text = TAG_RE.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip()


def _parse_rss_date(raw: Optional[str]) -> Optional[str]:
    if not raw:
        return None
    try:
        dt = parsedate_to_datetime(raw.strip())
        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
        return dt.isoformat()
    except Exception:
        try:
            cleaned = raw.strip().replace("Z", "+00:00")
            dt = datetime.fromisoformat(cleaned)
            if dt.tzinfo is not None:
                dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
            return dt.isoformat()
        except Exception:
            return None


def _extract_image_from_item(item: ET.Element) -> Optional[str]:
    for child in item:
        tag = child.tag.lower()
        if tag.endswith("thumbnail") or tag.endswith("content"):
            url = child.attrib.get("url")
            if url and url.startswith("http"):
                return url
        if tag == "enclosure":
            enc_type = child.attrib.get("type", "")
            url = child.attrib.get("url")
            if url and ("image" in enc_type or url.lower().endswith((".jpg", ".jpeg", ".png", ".webp"))):
                return url
    return None


def parse_rss_xml(xml_bytes: bytes, default_source: str, category: str) -> List[Dict[str, Any]]:
    """Parse RSS 2.0 or Atom XML into normalized article dictionaries."""
    articles: List[Dict[str, Any]] = []
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as e:
        logger.warning(f"RSS XML parse error for {default_source}: {e}")
        return []

    # RSS 2.0 <item>
    items = root.findall(".//item")
    for item in items:
        title = _clean_html(item.findtext("title"))
        link = (item.findtext("link") or "").strip()
        if not title or not link:
            continue
        desc = _clean_html(item.findtext("description"))
        pub_date = _parse_rss_date(item.findtext("pubDate"))
        source_el = item.find("source")
        source_name = (source_el.text.strip() if source_el is not None and source_el.text else default_source)

        # Google News RSS often appends " - Source Name" to title
        if default_source == "Google News RSS" and " - " in title:
            parts = title.rsplit(" - ", 1)
            if len(parts[1]) < 50:
                title = parts[0].strip()
                if source_name == default_source:
                    source_name = parts[1].strip()

        articles.append({
            "title": title,
            "description": desc or title,
            "content": desc or title,
            "source_name": source_name,
            "author": source_name,
            "url": link,
            "image_url": _extract_image_from_item(item),
            "published_at": pub_date or datetime.utcnow().isoformat(),
            "category": category.upper(),
        })

    # Atom <entry> fallback
    if not items:
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        entries = root.findall(".//atom:entry", ns) or root.findall(".//entry")
        for entry in entries:
            title_el = entry.find("atom:title", ns) or entry.find("title")
            link_el = entry.find("atom:link", ns) or entry.find("link")
            summary_el = entry.find("atom:summary", ns) or entry.find("summary")
            updated_el = entry.find("atom:updated", ns) or entry.find("updated")
            title = _clean_html(title_el.text if title_el is not None else "")
            link = (link_el.attrib.get("href", "") if link_el is not None else "").strip()
            if not title or not link:
                continue
            desc = _clean_html(summary_el.text if summary_el is not None else "")
            pub_date = _parse_rss_date(updated_el.text if updated_el is not None else None)
            articles.append({
                "title": title,
                "description": desc or title,
                "content": desc or title,
                "source_name": default_source,
                "author": default_source,
                "url": link,
                "image_url": None,
                "published_at": pub_date or datetime.utcnow().isoformat(),
                "category": category.upper(),
            })

    return articles


async def fetch_rss_feed(client: httpx.AsyncClient, feed_url: str, source_name: str, category: str, max_items: int = 12) -> List[Dict[str, Any]]:
    for attempt in range(2):
        try:
            resp = await client.get(feed_url, follow_redirects=True)
            if resp.status_code == 200 and resp.content:
                return parse_rss_xml(resp.content, source_name, category)[:max_items]
            logger.warning(f"RSS feed {source_name} returned HTTP {resp.status_code}")
        except Exception as e:
            if attempt == 0:
                await asyncio.sleep(0.3)
            else:
                logger.warning(f"RSS fetch failed for {source_name}: {e}")
    return []


async def fetch_rss_categories(categories: Optional[List[str]] = None, max_per_feed: int = 8) -> List[Dict[str, Any]]:
    target_cats = categories or list(RSS_FEEDS_BY_CATEGORY.keys())
    headers = {"User-Agent": "TruthLens-NewsAggregator/1.0 (+https://news-detector.vercel.app)"}
    all_articles: List[Dict[str, Any]] = []
    async with httpx.AsyncClient(timeout=8.0, headers=headers) as client:
        tasks = []
        for cat in target_cats:
            cat_key = cat.lower()
            if cat_key in ("international", "international news", "general"):
                cat_key = "world"
            for feed in RSS_FEEDS_BY_CATEGORY.get(cat_key, []):
                tasks.append(fetch_rss_feed(client, feed["url"], feed["source"], cat_key, max_items=max_per_feed))
        results = await asyncio.gather(*tasks, return_exceptions=True)
        for res in results:
            if isinstance(res, list):
                all_articles.extend(res)
    return all_articles


async def search_google_news_rss(query: str, max_items: int = 10) -> List[Dict[str, Any]]:
    """Search recent public news via Google News RSS (no API key required)."""
    if not query or not query.strip():
        return []
    encoded = quote_plus(query.strip()[:120])
    url = f"https://news.google.com/rss/search?q={encoded}&hl=en-US&gl=US&ceid=US:en"
    headers = {"User-Agent": "TruthLens-VerificationEngine/1.0"}
    try:
        async with httpx.AsyncClient(timeout=7.0, headers=headers) as client:
            return await fetch_rss_feed(client, url, "Google News RSS", "SEARCH", max_items=max_items)
    except Exception as e:
        logger.warning(f"Google News RSS search failed: {e}")
        return []
