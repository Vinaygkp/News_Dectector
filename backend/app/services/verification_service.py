import re
from datetime import datetime
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.services.news_service import search_related_news

logger = get_logger("truthlens.verification_service")

STOPWORDS = {
    "the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for", "of",
    "with", "by", "from", "is", "are", "was", "were", "be", "been", "being",
    "have", "has", "had", "do", "does", "did", "will", "would", "could", "should",
    "this", "that", "these", "those", "it", "its", "as", "into", "about", "after",
    "before", "over", "under", "between", "new", "says", "said", "claim", "claims",
    "report", "reports", "breaking", "news", "update"
}

CONTRADICTION_PHRASES = [
    "fact check", "fact-check", "debunk", "debunked", "hoax", "false claim",
    "misleading", "not true", "no evidence", "refuted", "denied", "fabricated",
    "fake news", "unverified", "disputed", "baseless", "rumor", "satire"
]


def _extract_keywords(text: str) -> List[str]:
    tokens = re.findall(r"[a-zA-Z0-9]{3,}", (text or "").lower())
    keywords = [t for t in tokens if t not in STOPWORDS]
    # Deduplicate preserving order
    return list(dict.fromkeys(keywords))


def _build_search_query(headline: str, content: str) -> str:
    base = headline.strip() if headline and headline.strip() else (content or "").strip()[:160]
    kws = _extract_keywords(base)
    if not kws:
        return base[:80]
    return " ".join(kws[:7])


def _compute_overlap(claim_kws: List[str], article_text: str) -> float:
    if not claim_kws or not article_text:
        return 0.0
    art_tokens = set(_extract_keywords(article_text))
    if not art_tokens:
        return 0.0
    claim_set = set(claim_kws)
    intersection = claim_set & art_tokens
    return round(len(intersection) / max(1, min(len(claim_set), 6)), 2)


async def verify_claim_against_news(
    db: Optional[Session],
    headline: str,
    content: str,
    ml_prediction: str,
    ml_confidence: float,
) -> Dict[str, Any]:
    """
    Search recent live news & cached articles, compare claims across independent sources,
    identify contradictions, and return a transparent evidence-based assessment.
    """
    query = _build_search_query(headline, content)
    claim_kws = _extract_keywords(f"{headline or ''} {(content or '')[:300]}")

    articles: List[Dict[str, Any]] = []
    if query:
        try:
            articles = await search_related_news(db, query, max_results=10)
        except Exception as e:
            logger.warning(f"Real-time news search failed during verification: {e}")
            articles = []

    matching_sources: List[Dict[str, Any]] = []
    conflicting_sources: List[Dict[str, Any]] = []
    related_news: List[Dict[str, Any]] = []

    for art in articles:
        art_title = art.get("title") or ""
        art_desc = art.get("description") or ""
        combined_art = f"{art_title} {art_desc}"
        overlap = _compute_overlap(claim_kws, combined_art)
        lower_art = combined_art.lower()

        matched_cue = next((cue for cue in CONTRADICTION_PHRASES if cue in lower_art), None)

        entry = {
            "title": art_title,
            "source_name": art.get("source_name") or "News Source",
            "url": art.get("url") or "",
            "published_at": art.get("published_at"),
            "category": art.get("category") or "NEWS",
            "relevance_score": overlap,
        }

        if matched_cue and overlap >= 0.20:
            conflicting_sources.append({**entry, "reason": f"Source contains dispute/fact-check signal ('{matched_cue}')"})
        elif overlap >= 0.40:
            matching_sources.append(entry)
        elif overlap >= 0.15 or len(related_news) < 5:
            related_news.append(entry)

    # Combine related_news cleanly without duplicating matching/conflicting
    seen_urls = {s["url"] for s in matching_sources + conflicting_sources if s.get("url")}
    filtered_related = [r for r in related_news if not r.get("url") or r["url"] not in seen_urls][:6]

    independent_names = {s["source_name"] for s in matching_sources if s.get("source_name")}
    ind_count = len(independent_names)

    # Differentiated 4-label evidence assessment
    if conflicting_sources:
        assessment = "Contradicted by Available Evidence"
        explanation = (
            f"Found {len(conflicting_sources)} recent source(s) containing fact-check or contradiction signals "
            f"related to this claim. Note: ML linguistic pattern analysis classified the text as {ml_prediction} "
            f"({ml_confidence}% pattern confidence), while external sources indicate the claim is disputed or refuted."
        )
    elif ind_count >= 2:
        assessment = "Likely Credible"
        explanation = (
            f"Corroborated by {len(matching_sources)} matching report(s) across {ind_count} independent news sources. "
            f"ML linguistic pattern analysis classified the writing style as {ml_prediction} ({ml_confidence}% pattern confidence)."
        )
    elif ml_prediction == "FAKE" and ind_count == 0:
        assessment = "Potentially Misleading"
        explanation = (
            f"No independent news corroboration was found in recent feeds, and ML linguistic analysis flagged "
            f"patterns consistent with misleading or sensationalized reporting ({ml_confidence}% pattern confidence). "
            f"Absence of matching articles alone does not prove a claim is false; treat with caution."
        )
    else:
        assessment = "Insufficient Evidence"
        if ind_count == 1:
            explanation = (
                f"Only 1 matching source ({next(iter(independent_names))}) was found in recent news feeds, which is not enough "
                f"for multi-source corroboration. ML style analysis classified the text as {ml_prediction} ({ml_confidence}% pattern confidence). "
                f"Not finding multiple reports does not automatically mean a claim is fake."
            )
        else:
            explanation = (
                f"No directly matching or contradicting reports were retrieved from current news feeds for this query. "
                f"ML style analysis classified the text as {ml_prediction} ({ml_confidence}% pattern confidence). "
                f"Lack of search matches does not automatically mean the news is fake—it may be older, local, or niche."
            )

    return {
        "assessment": assessment,
        "explanation": explanation,
        "query_used": query,
        "sources_checked_count": len(articles),
        "independent_sources_count": ind_count,
        "matching_sources": matching_sources[:6],
        "conflicting_sources": conflicting_sources[:6],
        "related_news": filtered_related,
        "verified_at": datetime.utcnow().isoformat(),
    }
