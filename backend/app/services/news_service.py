import asyncio
import httpx
import re
import time
from datetime import datetime
from typing import Optional, List, Dict, Any, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import desc

from app.core.config import settings
from app.core.logging import get_logger
from app.models.live_news_cache import LiveNewsCache
from app.models.system_tracking import IngestionLog
from app.services.rss_service import fetch_rss_categories, search_google_news_rss

logger = get_logger("truthlens.news_service")

GNEWS_BASE_URL = "https://gnews.io/api/v4"

VALID_CATEGORIES = {
    "general", "world", "nation", "business", "politics",
    "technology", "entertainment", "sports", "science", "health", "education"
}

_MEMORY_CACHE: Dict[str, Dict[str, Any]] = {}
_LAST_SUCCESSFUL_UPDATE: Optional[str] = None
CACHE_TTL_SECONDS = 300  # 5 minutes in-memory TTL

TOPIC_KEYWORDS = {
    "SPORTS": ["nfl", "nba", "fifa", "cup", "league", "coach", "game", "quarterback", "touchdown", "stadium", "tournament", "championship", "tennis", "cricket", "olympics", "racing"],
    "TECHNOLOGY": ["ai", "artificial intelligence", "chip", "semiconductor", "nvidia", "apple", "google", "microsoft", "openai", "software", "cybersecurity", "hardware", "smartphone", "robot", "cloud", "tech", "quantum"],
    "BUSINESS": ["stock", "market", "economy", "inflation", "fed", "bank", "investor", "revenue", "oil", "crude", "trade", "tariff", "shares", "dollar", "nasdaq", "dow", "crypto", "bitcoin", "earnings", "wall street"],
    "HEALTH": ["health", "vaccine", "cancer", "medical", "doctor", "hospital", "fda", "drug", "disease", "treatment", "therapy", "nutrition", "study", "surgery", "virus", "symptoms", "clinical trial"],
    "EDUCATION": ["school", "university", "college", "students", "education", "teacher", "campus", "scholarship", "curriculum", "exam", "degree", "learning"],
    "SCIENCE": ["science", "nasa", "space", "climate", "physics", "biology", "astronomy", "planet", "research", "discovery", "laboratory", "quantum", "fossil", "genome"],
    "POLITICS": ["senate", "congress", "president", "election", "vote", "voters", "white house", "court", "justice", "lawmaker", "governor", "democrat", "republican", "bill", "legislation", "parliament", "minister"],
    "WORLD": ["ukraine", "russia", "israel", "gaza", "china", "taiwan", "nato", "united nations", "europe", "middle east", "treaty", "ambassador", "diplomacy", "global", "border", "foreign", "geneva"]
}


def normalize_title(title: str) -> str:
    return re.sub(r"[^a-z0-9\s]", "", (title or "").lower()).strip()


def detect_article_category(title: str, description: Optional[str], current_category: Optional[str]) -> str:
    c_lower = (current_category or "").lower()
    if c_lower in VALID_CATEGORIES and c_lower not in ("general", "all", "nation", "search"):
        return c_lower.upper()

    text_to_check = f"{title or ''} {description or ''}".lower()
    for cat_name, keywords in TOPIC_KEYWORDS.items():
        for kw in keywords:
            if f" {kw} " in f" {text_to_check} " or f" {kw}s " in f" {text_to_check} ":
                return cat_name

    return "WORLD" if c_lower in ("general", "nation", "all", "search", "") else c_lower.upper()


def parse_datetime(dt_str: Optional[str]) -> Optional[datetime]:
    if not dt_str:
        return None
    try:
        cleaned_str = dt_str.replace("Z", "+00:00")
        dt = datetime.fromisoformat(cleaned_str)
        return dt.replace(tzinfo=None) if dt.tzinfo else dt
    except Exception:
        try:
            return datetime.strptime(dt_str[:19], "%Y-%m-%dT%H:%M:%S")
        except Exception:
            return None


def _record_ingestion_log(
    db: Optional[Session],
    source: str,
    status: str,
    fetched: int = 0,
    inserted: int = 0,
    skipped: int = 0,
    error_message: Optional[str] = None,
    duration_ms: int = 0,
):
    if db is None:
        return
    try:
        log = IngestionLog(
            source=source,
            status=status,
            articles_fetched=fetched,
            articles_inserted=inserted,
            duplicates_skipped=skipped,
            error_message=error_message[:500] if error_message else None,
            duration_ms=duration_ms,
        )
        db.add(log)
        db.commit()
    except Exception as e:
        try:
            db.rollback()
        except Exception:
            pass
        logger.debug(f"Could not write IngestionLog: {e}")


def get_last_updated_timestamp(db: Optional[Session]) -> Optional[str]:
    global _LAST_SUCCESSFUL_UPDATE
    if db is not None:
        try:
            latest_log = (
                db.query(IngestionLog)
                .filter(IngestionLog.status == "success")
                .order_by(desc(IngestionLog.created_at))
                .first()
            )
            if latest_log and latest_log.created_at:
                return latest_log.created_at.isoformat()
            latest_art = db.query(LiveNewsCache).order_by(desc(LiveNewsCache.fetched_at)).first()
            if latest_art and latest_art.fetched_at:
                return latest_art.fetched_at.isoformat()
        except Exception:
            pass
    return _LAST_SUCCESSFUL_UPDATE


def get_cached_news_db(
    db: Optional[Session],
    category: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = 100
) -> List[Dict[str, Any]]:
    if not db:
        return []
    try:
        query = db.query(LiveNewsCache)

        if category and category.lower() not in ("all", "general", ""):
            cat_term = "world" if category.lower() in ("international", "international news") else category.lower()
            query = query.filter(LiveNewsCache.category.ilike(f"%{cat_term}%"))

        if search and search.strip():
            term = f"%{search.strip()}%"
            query = query.filter(
                (LiveNewsCache.title.ilike(term)) | (LiveNewsCache.description.ilike(term))
            )

        cached_rows = query.order_by(desc(LiveNewsCache.published_at), desc(LiveNewsCache.created_at)).limit(limit).all()

        results = []
        for row in cached_rows:
            inferred_cat = detect_article_category(row.title, row.description, row.category)
            results.append({
                "id": row.id,
                "title": row.title,
                "description": row.description,
                "content": row.content or row.description or row.title,
                "source_name": row.source_name,
                "author": row.author,
                "url": row.url,
                "image_url": row.image_url,
                "published_at": row.published_at.isoformat() if row.published_at else None,
                "fetched_at": row.fetched_at.isoformat() if row.fetched_at else None,
                "category": inferred_cat
            })
        return results
    except Exception as e:
        logger.debug(f"Database cache lookup skipped: {e}")
        return []


def save_articles_to_cache_db(db: Optional[Session], articles: List[Dict[str, Any]], category_tag: str = "general") -> Tuple[int, int]:
    """Deduplicate by URL and normalized title, and persist new articles. Returns (inserted, skipped)."""
    if not db or not articles:
        return (0, 0)
    inserted = 0
    skipped = 0
    try:
        urls = [a.get("url") for a in articles if a.get("url")]
        existing_urls = set()
        if urls:
            existing_urls = set(
                r[0] for r in db.query(LiveNewsCache.url).filter(LiveNewsCache.url.in_(urls)).all()
            )
        recent_titles = set(
            normalize_title(r[0])
            for r in db.query(LiveNewsCache.title).order_by(desc(LiveNewsCache.created_at)).limit(500).all()
            if r[0]
        )

        to_add = []
        seen_batch_urls = set()
        seen_batch_titles = set()

        for art in articles:
            url = (art.get("url") or "").strip()
            title = (art.get("title") or "").strip()
            norm_t = normalize_title(title)

            if not url or not title:
                skipped += 1
                continue
            if url in existing_urls or url in seen_batch_urls or norm_t in recent_titles or norm_t in seen_batch_titles:
                skipped += 1
                continue

            seen_batch_urls.add(url)
            seen_batch_titles.add(norm_t)

            pub_date = parse_datetime(art.get("publishedAt") or art.get("published_at"))
            detected_cat = detect_article_category(
                title,
                art.get("description"),
                art.get("_category") or art.get("category") or category_tag
            )

            source_name = (
                art.get("source", {}).get("name")
                if isinstance(art.get("source"), dict)
                else art.get("source_name") or "Live Desk"
            )
            author = (
                art.get("source", {}).get("name")
                if isinstance(art.get("source"), dict)
                else art.get("author") or source_name
            )

            to_add.append(LiveNewsCache(
                external_id=url[:250],
                title=title,
                description=art.get("description"),
                content=art.get("content") or art.get("description") or title,
                source_name=str(source_name)[:250],
                author=str(author)[:250],
                url=url,
                image_url=art.get("image") or art.get("image_url"),
                published_at=pub_date or datetime.utcnow(),
                category=detected_cat,
                fetched_at=datetime.utcnow()
            ))

        if to_add:
            db.add_all(to_add)
            db.commit()
            inserted = len(to_add)
        return (inserted, skipped)
    except Exception as e:
        try:
            db.rollback()
        except Exception:
            pass
        logger.warning(f"Database caching skipped: {e}")
        return (0, len(articles))


async def fetch_single_gnews_category(
    client: httpx.AsyncClient,
    api_key: str,
    category: str,
    lang: str = "en",
    country: str = "us",
    max_items: int = 10
) -> List[Dict[str, Any]]:
    url = f"{GNEWS_BASE_URL}/top-headlines"
    params = {"apikey": api_key, "category": category, "lang": lang, "country": country, "max": max_items}
    try:
        r = await client.get(url, params=params)
        if r.status_code == 200:
            arts = r.json().get("articles", [])
            for a in arts:
                a["_category"] = category
            return arts
        elif r.status_code == 429:
            logger.warning(f"GNews rate limited on category '{category}'.")
    except Exception as e:
        logger.debug(f"GNews fetch error for '{category}': {e}")
    return []


def _deduplicate_and_normalize(raw_articles: List[Dict[str, Any]], fallback_category: Optional[str] = None) -> List[Dict[str, Any]]:
    normalized: List[Dict[str, Any]] = []
    seen_titles = set()
    seen_urls = set()

    for art in raw_articles:
        title = (art.get("title") or "").strip()
        url = (art.get("url") or "").strip()
        norm_t = normalize_title(title)
        if not title or norm_t in seen_titles or (url and url in seen_urls):
            continue
        seen_titles.add(norm_t)
        if url:
            seen_urls.add(url)

        pub_dt = parse_datetime(art.get("publishedAt") or art.get("published_at"))
        detected_cat = detect_article_category(
            title,
            art.get("description"),
            art.get("_category") or art.get("category") or fallback_category
        )
        source_name = (
            art.get("source", {}).get("name")
            if isinstance(art.get("source"), dict)
            else art.get("source_name") or "Live Desk"
        )

        normalized.append({
            "title": title,
            "description": art.get("description"),
            "content": art.get("content") or art.get("description") or title,
            "source_name": source_name,
            "author": source_name,
            "url": url,
            "image_url": art.get("image") or art.get("image_url"),
            "published_at": pub_dt.isoformat() if pub_dt else datetime.utcnow().isoformat(),
            "category": detected_cat
        })

    normalized.sort(key=lambda x: x.get("published_at") or "", reverse=True)
    return normalized


async def refresh_live_news(db: Optional[Session], categories: Optional[List[str]] = None) -> Dict[str, Any]:
    """Actively fetch latest news from RSS + GNews, deduplicate, and persist to DB."""
    global _LAST_SUCCESSFUL_UPDATE
    t0 = time.perf_counter()
    raw_articles: List[Dict[str, Any]] = []
    sources_used: List[str] = []

    # 1. Legitimate RSS feeds (primary reliable real-time source)
    try:
        rss_arts = await fetch_rss_categories(categories=categories, max_per_feed=8)
        if rss_arts:
            raw_articles.extend(rss_arts)
            sources_used.append("RSS Feeds")
    except Exception as e:
        logger.warning(f"RSS ingestion error: {e}")

    # 2. GNews API (supplemental if key is configured)
    api_key = settings.NEWS_API_KEY.strip() if settings.NEWS_API_KEY else ""
    if api_key and api_key != "your_news_api_key_here":
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                gnews_cats = ["general", "technology", "business", "science"]
                res_list = await asyncio.gather(
                    *[fetch_single_gnews_category(client, api_key, c, max_items=6) for c in gnews_cats],
                    return_exceptions=True
                )
                added_gnews = 0
                for res in res_list:
                    if isinstance(res, list) and res:
                        raw_articles.extend(res)
                        added_gnews += len(res)
                if added_gnews > 0:
                    sources_used.append("GNews API")
        except Exception as e:
            logger.debug(f"GNews supplemental fetch skipped: {e}")

    normalized = _deduplicate_and_normalize(raw_articles)
    inserted, skipped = save_articles_to_cache_db(db, normalized)
    duration_ms = int((time.perf_counter() - t0) * 1000)

    if normalized:
        _LAST_SUCCESSFUL_UPDATE = datetime.utcnow().isoformat()
        _MEMORY_CACHE.clear()
        _record_ingestion_log(
            db,
            source=", ".join(sources_used) or "RSS+GNews",
            status="success",
            fetched=len(normalized),
            inserted=inserted,
            skipped=skipped,
            duration_ms=duration_ms,
        )
        return {
            "status": "ok",
            "fetched": len(normalized),
            "inserted": inserted,
            "duplicates_skipped": skipped,
            "sources": sources_used,
            "last_updated": _LAST_SUCCESSFUL_UPDATE,
            "duration_ms": duration_ms,
        }

    _record_ingestion_log(
        db,
        source="RSS+GNews",
        status="failed",
        fetched=0,
        inserted=0,
        skipped=0,
        error_message="No articles returned from RSS or GNews providers.",
        duration_ms=duration_ms,
    )
    return {
        "status": "failed",
        "fetched": 0,
        "inserted": 0,
        "duplicates_skipped": 0,
        "sources": sources_used,
        "last_updated": get_last_updated_timestamp(db),
        "duration_ms": duration_ms,
    }


async def search_related_news(db: Optional[Session], query: str, max_results: int = 8) -> List[Dict[str, Any]]:
    """Search both DB cache and live Google News RSS (+ GNews if available) for claim verification."""
    if not query or not query.strip():
        return []

    combined: List[Dict[str, Any]] = []

    # 1. Live Google News RSS search (no key required)
    rss_task = search_google_news_rss(query, max_items=max_results)

    # 2. GNews search if key configured
    async def _gnews_search() -> List[Dict[str, Any]]:
        api_key = settings.NEWS_API_KEY.strip() if settings.NEWS_API_KEY else ""
        if not api_key or api_key == "your_news_api_key_here":
            return []
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                r = await client.get(f"{GNEWS_BASE_URL}/search", params={"apikey": api_key, "q": query[:100], "lang": "en", "max": 5})
                if r.status_code == 200:
                    return r.json().get("articles", [])
        except Exception:
            pass
        return []

    rss_hits, gnews_hits = await asyncio.gather(rss_task, _gnews_search(), return_exceptions=True)
    if isinstance(rss_hits, list):
        combined.extend(rss_hits)
    if isinstance(gnews_hits, list):
        combined.extend(gnews_hits)

    # 3. Also check local LiveNewsCache for keyword matches
    if db is not None:
        words = [w for w in re.findall(r"[a-zA-Z]{4,}", query)][:3]
        for w in words:
            combined.extend(get_cached_news_db(db, search=w, limit=5))

    return _deduplicate_and_normalize(combined, fallback_category="SEARCH")[:max_results]


async def fetch_live_news(
    db: Optional[Session],
    category: Optional[str] = None,
    search: Optional[str] = None,
    country: str = "us",
    language: str = "en",
    limit: int = 100,
    page: int = 1
) -> Dict[str, Any]:
    """Fetch latest news with memory cache -> RSS + GNews -> DB cache fallback."""
    global _LAST_SUCCESSFUL_UPDATE
    cache_key = f"{category or 'all'}:{search or ''}:{country}:{language}:{limit}"
    now = time.time()

    if cache_key in _MEMORY_CACHE:
        entry = _MEMORY_CACHE[cache_key]
        if now - entry["timestamp"] < CACHE_TTL_SECONDS:
            arts = entry["articles"][:limit]
            return {
                "status": "ok",
                "total_results": len(arts),
                "articles": arts,
                "category": category,
                "search": search,
                "is_cached": True,
                "source": "memory_cache",
                "last_updated": get_last_updated_timestamp(db),
                "message": None,
            }

    raw_articles: List[Dict[str, Any]] = []
    source_label = "rss_live"

    if search and search.strip():
        raw_articles = await search_google_news_rss(search.strip(), max_items=min(limit, 20))
        source_label = "google_news_rss"
    else:
        cats = [category.lower()] if category and category.lower() not in ("all", "general", "") else None
        raw_articles = await fetch_rss_categories(categories=cats, max_per_feed=8 if cats is None else 12)

    # Supplement with GNews if RSS returned few or if key is present
    api_key = settings.NEWS_API_KEY.strip() if settings.NEWS_API_KEY else ""
    if len(raw_articles) < 5 and api_key and api_key != "your_news_api_key_here":
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                if search and search.strip():
                    r = await client.get(f"{GNEWS_BASE_URL}/search", params={"apikey": api_key, "q": search.strip(), "lang": language, "max": 10})
                    if r.status_code == 200:
                        raw_articles.extend(r.json().get("articles", []))
                        source_label = "rss+gnews"
                else:
                    cat_q = category.lower() if category and category.lower() in VALID_CATEGORIES and category.lower() != "all" else "general"
                    g_arts = await fetch_single_gnews_category(client, api_key, cat_q, lang=language, country=country, max_items=10)
                    if g_arts:
                        raw_articles.extend(g_arts)
                        source_label = "rss+gnews"
        except Exception as e:
            logger.debug(f"GNews fallback error: {e}")

    normalized = _deduplicate_and_normalize(raw_articles, fallback_category=category)
    if normalized:
        _LAST_SUCCESSFUL_UPDATE = datetime.utcnow().isoformat()
        _MEMORY_CACHE[cache_key] = {"timestamp": now, "articles": normalized}
        if db is not None:
            inserted, skipped = save_articles_to_cache_db(db, normalized, category or "general")
            _record_ingestion_log(db, source=source_label, status="success", fetched=len(normalized), inserted=inserted, skipped=skipped)

        return {
            "status": "ok",
            "total_results": len(normalized[:limit]),
            "articles": normalized[:limit],
            "category": category,
            "search": search,
            "is_cached": False,
            "source": source_label,
            "last_updated": _LAST_SUCCESSFUL_UPDATE,
            "message": None,
        }

    # DB cache fallback
    db_arts = get_cached_news_db(db, category=category, search=search, limit=limit)
    return {
        "status": "ok" if db_arts else "unavailable",
        "total_results": len(db_arts),
        "articles": db_arts,
        "category": category,
        "search": search,
        "is_cached": True,
        "source": "db_cache_fallback",
        "last_updated": get_last_updated_timestamp(db),
        "message": "Displaying cached headlines." if db_arts else "Live headlines temporarily unavailable.",
    }
