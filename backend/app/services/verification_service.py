import asyncio
import re
from datetime import datetime
from typing import Dict, Any, List, Optional, Tuple
from urllib.parse import quote
import httpx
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
    "report", "reports", "breaking", "news", "update", "year", "years", "month",
    "months", "day", "days", "ago", "passed", "away", "died", "dead", "killed"
}

CONTRADICTION_PHRASES = [
    "fact check", "fact-check", "debunk", "debunked", "hoax", "false claim",
    "misleading", "not true", "no evidence", "refuted", "denied", "fabricated",
    "fake news", "unverified", "disputed", "baseless", "rumor", "satire", "alive"
]

DEATH_CLAIM_RE = re.compile(
    r"\b(died|dead|passed\s+away|passed\s+on|was\s+killed|been\s+killed|assassinated|is\s+no\s+more|demise)\b",
    re.IGNORECASE,
)

TIMEFRAME_PAST_RE = re.compile(
    r"\b(?:before\s+(\d+)\s+years?|(\d+)\s+years?\s+ago|last\s+year|in\s+(19\d{2}|20[0-2]\d))\b",
    re.IGNORECASE,
)

OBITUARY_CUES = {
    "died", "dead", "death", "obituary", "passed away", "funeral", "mourns",
    "tribute", "memorial", "assassinated", "killed in", "demise", "rest in peace"
}

LIVING_ACTIVITY_CUES = {
    "says", "said", "speaks", "spoke", "addressed", "addresses", "meets", "met",
    "visits", "visited", "announces", "announced", "launches", "launched",
    "attends", "attended", "chairs", "chaired", "signs", "signed", "holds",
    "held", "calls", "urges", "warns", "leads", "unveils", "posts", "writes",
    "inaugurates", "welcomes", "travels", "arrives", "inspects", "reviews"
}

TITLE_TOKENS = {"pm", "president", "minister", "prime", "dr", "sir", "king", "queen", "ceo", "cm", "mp"}


def _extract_keywords(text: str) -> List[str]:
    tokens = re.findall(r"[a-zA-Z0-9]{2,}", (text or "").lower())
    keywords = [t for t in tokens if t not in STOPWORDS]
    return list(dict.fromkeys(keywords))


def _extract_subject_for_claim(headline: str, content: str) -> str:
    """Extract the most likely public figure / subject name from a claim without hardcoding names."""
    combined = f"{headline or ''} {(content or '')[:200]}".strip()
    # Remove death verbs & timeframe phrases so entity tokens remain
    cleaned = DEATH_CLAIM_RE.sub(" ", combined)
    cleaned = TIMEFRAME_PAST_RE.sub(" ", cleaned)
    cleaned = re.sub(r"\b(had|been|was|were|is|are|has|have|before|ago|year|years)\b", " ", cleaned, flags=re.IGNORECASE)

    # Prefer capitalized multi-word phrases (e.g., "PM Modi", "Elon Musk", "Queen Elizabeth II")
    cap_matches = re.findall(r"\b(?:[A-Z][A-Za-z0-9'.-]{1,}\s+){0,3}[A-Z][A-Za-z0-9'.-]{1,}\b", cleaned)
    candidates = []
    for m in cap_matches:
        tokens = [t for t in m.strip().split() if t.lower() not in STOPWORDS]
        if tokens:
            candidates.append(" ".join(tokens))

    if candidates:
        # Pick longest/most specific capitalized entity phrase, deduplicating repeated tokens
        best = max(candidates, key=lambda c: (len(c.split()), len(c)))
        return best[:80]

    # Fallback: non-stopword tokens
    kws = _extract_keywords(cleaned)
    return " ".join(kws[:4])


def _extract_claimed_death_year(text: str) -> Optional[int]:
    m = TIMEFRAME_PAST_RE.search(text or "")
    if not m:
        return None
    current_year = datetime.utcnow().year
    if m.group(1):
        return current_year - int(m.group(1))
    if m.group(2):
        return current_year - int(m.group(2))
    if m.group(3):
        return int(m.group(3))
    if "last year" in m.group(0).lower():
        return current_year - 1
    return None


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


async def _fetch_wikipedia_bio(subject: str) -> Optional[Dict[str, Any]]:
    """Query public Wikipedia REST summary API for biographical verification of public figures."""
    if not subject or len(subject.strip()) < 3:
        return None
    # Strip honorific prefixes like "PM " for Wikipedia page lookup
    clean_subj = re.sub(r"^(?:pm|president|dr|mr|mrs|ms|sir)\s+", "", subject.strip(), flags=re.IGNORECASE).strip()
    if not clean_subj:
        return None
    url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{quote(clean_subj.replace(' ', '_'))}"
    headers = {"User-Agent": "TruthLens-VerificationEngine/1.0"}
    try:
        async with httpx.AsyncClient(timeout=4.0, follow_redirects=True, headers=headers) as client:
            r = await client.get(url)
            if r.status_code == 200:
                data = r.json()
                extract = data.get("extract") or ""
                if extract and data.get("type") != "disambiguation":
                    return {
                        "title": data.get("title") or clean_subj,
                        "extract": extract,
                        "url": data.get("content_urls", {}).get("desktop", {}).get("page") or "",
                        "description": data.get("description") or "",
                    }
    except Exception as e:
        logger.debug(f"Wikipedia summary lookup skipped for '{clean_subj}': {e}")
    return None


def _assess_wikipedia_mortality(wiki: Dict[str, Any], claimed_year: Optional[int]) -> Tuple[str, str]:
    """Return ('alive'|'deceased'|'unknown', detail_reason)."""
    extract = wiki.get("extract") or ""
    lower = extract.lower()
    # Look for explicit death markers in biographical lead
    # e.g. "(born ... – died ...)" or "(1926–2022)" or "was a ... who died"
    life_span = re.search(r"\((?:1\d{3}|20[0-2]\d)\s*[–-]\s*(1\d{3}|20[0-2]\d)\)", extract)
    died_match = re.search(r"\b(?:died|passed away)\b.*?\b(1\d{3}|20[0-2]\d)\b", lower)
    is_present = re.search(r"\b(?:is an?|is the)\b", lower[:220])
    was_past = re.search(r"\b(?:was an?|was the)\b", lower[:220])

    if life_span:
        death_yr = int(life_span.group(1))
        if claimed_year and abs(death_yr - claimed_year) > 1:
            return ("contradicted_date", f"Wikipedia records {wiki['title']}'s death in {death_yr}, contradicting the claimed year (~{claimed_year}).")
        return ("deceased", f"Wikipedia biographical record confirms {wiki['title']} died in {death_yr}.")
    if died_match:
        death_yr = int(died_match.group(1))
        if claimed_year and abs(death_yr - claimed_year) > 1:
            return ("contradicted_date", f"Wikipedia records {wiki['title']}'s death in {death_yr}, contradicting the claimed year (~{claimed_year}).")
        return ("deceased", f"Wikipedia biographical record confirms {wiki['title']} died in {death_yr}.")
    if is_present and not was_past:
        return ("alive", f"Wikipedia biographical record describes {wiki['title']} in the present tense as living ({wiki['title']}: {wiki.get('description', 'public figure')}).")
    return ("unknown", "")


def _annotate_syndication(sources: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], int, int]:
    """
    Distinguish independent reports from syndicated copies of the same wire article.
    Returns (annotated_list, independent_count, syndicated_count).
    """
    annotated: List[Dict[str, Any]] = []
    seen_title_sets: List[Tuple[str, set]] = []
    independent_count = 0
    syndicated_count = 0

    for src in sources:
        tokens = set(_extract_keywords(src.get("title") or ""))
        syndicated_from = None
        for prev_source, prev_tokens in seen_title_sets:
            if tokens and prev_tokens:
                jaccard = len(tokens & prev_tokens) / max(1, len(tokens | prev_tokens))
                if jaccard >= 0.72:
                    syndicated_from = prev_source
                    break

        is_syndicated = syndicated_from is not None
        if is_syndicated:
            syndicated_count += 1
        else:
            independent_count += 1
            seen_title_sets.append((src.get("source_name") or "Wire Source", tokens))

        annotated.append({
            **src,
            "is_syndicated": is_syndicated,
            "syndicated_from": syndicated_from,
        })

    return annotated, independent_count, syndicated_count


def _map_assessment_to_verdict(assessment: str) -> str:
    mapping = {
        "Contradicted by Available Evidence": "FAKE NEWS",
        "Likely Credible": "REAL NEWS",
        "Potentially Misleading": "MISLEADING NEWS",
        "Insufficient Evidence": "UNVERIFIED",
    }
    return mapping.get(assessment, "UNVERIFIED")


def _build_human_explanation(
    assessment: str,
    subject: str,
    is_death_claim: bool,
    ml_prediction: str,
    ml_confidence: float,
    matching_sources: List[Dict[str, Any]],
    conflicting_sources: List[Dict[str, Any]],
    ind_support_count: int,
    ind_conflict_count: int,
) -> Dict[str, str]:
    """Generate clear, conversational, evidence-based explanations in simple English."""
    conf_rounded = round(ml_confidence)
    conflict_names = list(dict.fromkeys(s["source_name"] for s in conflicting_sources if s.get("source_name") and not s.get("is_syndicated")))
    support_names = list(dict.fromkeys(s["source_name"] for s in matching_sources if s.get("source_name") and not s.get("is_syndicated")))

    if ml_prediction == "REAL":
        ai_analysis = (
            f"The language of this text looks similar to genuine news articles, which is why our writing-style model "
            f"gave it a REAL style score ({conf_rounded}%). However, writing style alone cannot confirm whether information is true or false."
        )
    else:
        ai_analysis = (
            f"The wording and tone of this text look similar to sensational or unverified stories, which is why our "
            f"writing-style model gave it a FAKE style score ({conf_rounded}%). However, writing style alone does not prove a claim is false."
        )

    if assessment == "Contradicted by Available Evidence":
        top_conflicts = ", ".join(conflict_names[:3]) if conflict_names else "reliable news sources"
        first_reason = conflicting_sources[0].get("evidence_summary") or conflicting_sources[0].get("reason") or ""
        if is_death_claim and subject:
            summary = (
                f"This claim is false. There is no credible evidence that {subject} died as claimed. "
                f"Reliable news outlets and public records show recent living activity, contradicting this statement."
            )
            what_we_found = (
                f"We checked recent news reports and public reference records for {subject}. "
                f"Instead of any verified obituary or death notice, we found {ind_conflict_count} independent source(s) "
                f"({top_conflicts}) reporting recent events or living status."
            )
            why_suspicious = (
                f"Death hoaxes often use alarming or poorly worded claims about well-known figures to get clicks. "
                f"No reputable news organization has reported this death, and current records directly contradict it."
            )
        else:
            summary = (
                f"This claim is false or contradicted by reliable evidence. Independent sources ({top_conflicts}) "
                f"dispute or refute what is being claimed."
            )
            what_we_found = (
                f"We searched current news coverage and fact-checking reports and found {ind_conflict_count} independent "
                f"source(s) ({top_conflicts}) that contradict this claim."
            )
            why_suspicious = (
                first_reason or "Fact-checking or news reports indicate key details in this claim are inaccurate or misleading."
            )

        if matching_sources and support_names:
            what_sources_say = (
                f"Sources disagree on parts of this topic: {top_conflicts} contradict the claim, while "
                f"{', '.join(support_names[:2])} mention related keywords. Overall, the contradicting evidence refutes the core claim."
            )
        else:
            sample_titles = "; ".join(f'"{s["title"]}" ({s["source_name"]})' for s in conflicting_sources[:2])
            what_sources_say = f"Retrieved reports from {top_conflicts} directly contradict the claim, including: {sample_titles}."

        our_conclusion = (
            "This claim appears to be false information. We recommend not sharing it as genuine news."
        )

    elif assessment == "Likely Credible":
        top_supports = ", ".join(support_names[:3]) if support_names else "multiple news outlets"
        summary = (
            f"This story appears to be genuine. We found matching reports from {ind_support_count} independent "
            f"news sources ({top_supports}) that support the main details."
        )
        what_we_found = (
            f"Our check found {len(matching_sources)} matching report(s) across {ind_support_count} independent "
            f"sources ({top_supports}), with no credible contradictions."
        )
        why_suspicious = (
            "No major inconsistencies or fact-check warnings were found in the sources we reviewed."
        )
        sample_titles = "; ".join(f'"{s["title"]}" ({s["source_name"]})' for s in matching_sources[:2])
        what_sources_say = f"Independent outlets including {top_supports} report consistent details: {sample_titles}."
        our_conclusion = (
            "Based on current independent reporting, this news looks credible. Still, always check the full original articles for complete context."
        )

    elif assessment == "Potentially Misleading":
        summary = (
            "This claim looks suspicious and could not be backed up by reliable news sources. "
            "Its tone and wording resemble misleading or clickbait claims."
        )
        what_we_found = (
            "We searched recent news and fact-checking feeds for this claim, but found no independent credible "
            "reports confirming it."
        )
        why_suspicious = (
            "The headline or text uses exaggerated, urgent, or unverified claims, and no independent news organization is reporting it."
        )
        what_sources_say = (
            "No reliable independent sources were found to confirm this story."
        )
        our_conclusion = (
            "Treat this story with caution. Do not share it unless you can verify it with trusted news outlets."
        )

    else:  # Insufficient Evidence -> UNVERIFIED
        if ind_support_count == 1 and support_names:
            summary = (
                f"We could not fully verify this claim. Only 1 source ({support_names[0]}) matched it, "
                f"which is not enough to confirm it as true or false."
            )
            what_we_found = (
                f"We found only a single matching report from {support_names[0]}. "
                f"To be sure, we look for confirmation from at least two independent sources."
            )
            why_suspicious = (
                "There is not enough independent coverage yet, so we cannot rule out an error, rumor, or local-only report."
            )
            what_sources_say = f"{support_names[0]} published a related report, but no second independent source confirmed it."
        else:
            summary = (
                "We could not verify this claim because no matching reports were found in reliable news sources. "
                "That does not automatically mean it is fake—it may be breaking, local, or niche."
            )
            what_we_found = (
                "We searched current news feeds and public records, but found no articles confirming or contradicting this specific claim."
            )
            why_suspicious = (
                "There are no verified sources available to check these details against right now."
            )
            what_sources_say = (
                "No reliable reports were found either supporting or contradicting this claim."
            )
        our_conclusion = (
            "This claim is currently unverified. Wait for confirmation from trusted news organizations before treating it as fact."
        )

    return {
        "summary": summary,
        "what_we_found": what_we_found,
        "why_suspicious": why_suspicious,
        "what_sources_say": what_sources_say,
        "our_conclusion": our_conclusion,
        "ai_analysis": ai_analysis,
    }


async def verify_claim_against_news(
    db: Optional[Session],
    headline: str,
    content: str,
    ml_prediction: str,
    ml_confidence: float,
) -> Dict[str, Any]:
    """
    Search recent live news, cached articles, and biographical references;
    detect death hoaxes, misleading timeframes, and contradictions;
    and return a transparent evidence-based assessment.
    """
    full_claim = f"{headline or ''} {content or ''}".strip()
    is_death_claim = bool(DEATH_CLAIM_RE.search(full_claim))
    claimed_year = _extract_claimed_death_year(full_claim)
    subject = _extract_subject_for_claim(headline, content) if is_death_claim else ""

    query = _build_search_query(headline, content)
    claim_kws = _extract_keywords(f"{headline or ''} {(content or '')[:300]}")

    # Run news searches (+ subject search & Wikipedia lookup for mortality claims)
    tasks = [search_related_news(db, query, max_results=10) if query else asyncio.sleep(0, result=[])]
    if is_death_claim and subject:
        tasks.append(search_related_news(db, subject, max_results=10))
        tasks.append(_fetch_wikipedia_bio(subject))
    else:
        tasks.append(asyncio.sleep(0, result=[]))
        tasks.append(asyncio.sleep(0, result=None))

    results = await asyncio.gather(*tasks, return_exceptions=True)
    primary_articles = results[0] if isinstance(results[0], list) else []
    subject_articles = results[1] if isinstance(results[1], list) else []
    wiki_bio = results[2] if isinstance(results[2], dict) else None

    # Merge unique articles preserving order
    articles: List[Dict[str, Any]] = []
    seen_art_urls = set()
    for art in primary_articles + subject_articles:
        u = art.get("url") or art.get("title")
        if u and u not in seen_art_urls:
            seen_art_urls.add(u)
            articles.append(art)

    matching_sources: List[Dict[str, Any]] = []
    conflicting_sources: List[Dict[str, Any]] = []
    related_news: List[Dict[str, Any]] = []

    subject_tokens = [t for t in _extract_keywords(subject) if t not in TITLE_TOKENS] if subject else []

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

        if is_death_claim and subject_tokens:
            mentions_subject = any(tok in lower_art for tok in subject_tokens)
            has_obit = any(cue in lower_art for cue in OBITUARY_CUES)
            has_living_act = any(cue in lower_art for cue in LIVING_ACTIVITY_CUES)

            if mentions_subject:
                if matched_cue:
                    conflicting_sources.append({
                        **entry,
                        "stance": "Contradicting",
                        "evidence_summary": f"Source flags hoax or fact-check dispute ('{matched_cue}') regarding this claim.",
                        "reason": f"Source flags hoax/fact-check signal ('{matched_cue}')",
                    })
                    continue
                if has_living_act and not has_obit:
                    conflicting_sources.append({
                        **entry,
                        "stance": "Contradicting",
                        "evidence_summary": f"Reports recent living activity for {subject}, directly contradicting the claim of death.",
                        "reason": f"Recent news reports active living events for {subject}, contradicting the death claim.",
                    })
                    continue
                if has_obit:
                    matching_sources.append({
                        **entry,
                        "stance": "Supporting",
                        "evidence_summary": f"Reports obituary or death-related coverage matching {subject}.",
                    })
                    continue

        if matched_cue and overlap >= 0.20:
            conflicting_sources.append({
                **entry,
                "stance": "Contradicting",
                "evidence_summary": f"Contains dispute/fact-check indicator ('{matched_cue}') with {int(overlap * 100)}% keyword overlap.",
                "reason": f"Source contains dispute/fact-check signal ('{matched_cue}')",
            })
        elif overlap >= (0.55 if ml_prediction == "FAKE" else 0.45):
            matching_sources.append({
                **entry,
                "stance": "Supporting",
                "evidence_summary": f"Corroborates key claim terms ({int(overlap * 100)}% keyword overlap) with no contradiction cues.",
            })
        elif overlap >= 0.15 or len(related_news) < 5:
            related_news.append(entry)

    # Check Wikipedia biographical evidence for death claims
    if is_death_claim and wiki_bio:
        wiki_status, wiki_reason = _assess_wikipedia_mortality(wiki_bio, claimed_year)
        if wiki_status in ("alive", "contradicted_date"):
            conflicting_sources.append({
                "title": f"Wikipedia Biographical Record: {wiki_bio['title']}",
                "source_name": "Wikipedia",
                "url": wiki_bio.get("url") or "https://en.wikipedia.org",
                "published_at": datetime.utcnow().isoformat(),
                "category": "REFERENCE",
                "relevance_score": 1.0,
                "stance": "Contradicting",
                "evidence_summary": wiki_reason,
                "reason": wiki_reason,
            })
        elif wiki_status == "deceased":
            matching_sources.append({
                "title": f"Wikipedia Biographical Record: {wiki_bio['title']}",
                "source_name": "Wikipedia",
                "url": wiki_bio.get("url") or "https://en.wikipedia.org",
                "published_at": datetime.utcnow().isoformat(),
                "category": "REFERENCE",
                "relevance_score": 1.0,
                "stance": "Supporting",
                "evidence_summary": wiki_reason,
            })

    matching_annotated, ind_support_count, syn_support_count = _annotate_syndication(matching_sources)
    conflicting_annotated, ind_conflict_count, syn_conflict_count = _annotate_syndication(conflicting_sources)
    total_syndicated = syn_support_count + syn_conflict_count

    seen_urls = {s["url"] for s in matching_annotated + conflicting_annotated if s.get("url")}
    filtered_related = [r for r in related_news if not r.get("url") or r["url"] not in seen_urls][:6]

    independent_names = {s["source_name"] for s in matching_annotated if s.get("source_name") and not s.get("is_syndicated")}
    ind_count = max(ind_support_count, len(independent_names)) if matching_annotated else 0
    conflict_names = {s["source_name"] for s in conflicting_annotated if s.get("source_name") and not s.get("is_syndicated")}

    total_independent_evidence = ind_support_count + ind_conflict_count
    if total_independent_evidence >= 3:
        cov_level, cov_score = "High", min(100, 60 + total_independent_evidence * 10)
    elif total_independent_evidence == 2:
        cov_level, cov_score = "Moderate", 55
    elif total_independent_evidence == 1:
        cov_level, cov_score = "Low", 25
    else:
        cov_level, cov_score = "None", 0

    avg_support_rel = (
        sum(s.get("relevance_score", 0.0) for s in matching_annotated if not s.get("is_syndicated"))
        / max(1, ind_support_count)
    ) if ind_support_count else 0.0

    if conflicting_annotated:
        assessment = "Contradicted by Available Evidence"
        explanation = (
            f"Contradicted by {ind_conflict_count} independent source(s) ({', '.join(list(conflict_names)[:4])})"
            + (f" and {syn_conflict_count} syndicated copy/copies" if syn_conflict_count else "")
            + f". Note: ML writing-style analysis alone rated the text as {ml_prediction} ({ml_confidence}% style confidence), "
            f"which reflects linguistic patterns—not factual accuracy. External evidence directly refutes this claim."
        )
    elif ind_count >= 2 and not (ml_prediction == "FAKE" and avg_support_rel < 0.65):
        assessment = "Likely Credible"
        explanation = (
            f"Corroborated by {ind_count} independent reporting source(s)"
            + (f" ({syn_support_count} syndicated copy/copies excluded from independent count)" if syn_support_count else "")
            + f". ML writing-style classification: {ml_prediction} ({ml_confidence}% style confidence)."
        )
    elif ml_prediction == "FAKE":
        assessment = "Potentially Misleading"
        explanation = (
            f"No independent news corroboration was found, and ML writing-style analysis flagged patterns associated "
            f"with misleading or sensationalized claims ({ml_confidence}% style confidence). "
            f"Absence of matching reports alone does not prove a claim is false; treat with caution."
        )
    else:
        assessment = "Insufficient Evidence"
        if ind_count == 1:
            explanation = (
                f"Only 1 independent source ({next(iter(independent_names), '1 source')}) was found, which is insufficient for multi-source "
                f"corroboration. ML writing-style score is {ml_prediction} ({ml_confidence}% style confidence), which does not "
                f"verify factual truth."
            )
        else:
            explanation = (
                f"No independent corroborating or refuting reports were found in available sources. "
                f"Even though ML writing-style analysis scored the phrasing as {ml_prediction} ({ml_confidence}% style confidence), "
                f"TruthLens does not classify a claim as factually REAL without supporting evidence."
            )

    human_explanation = _build_human_explanation(
        assessment=assessment,
        subject=subject,
        is_death_claim=is_death_claim,
        ml_prediction=ml_prediction,
        ml_confidence=ml_confidence,
        matching_sources=matching_annotated,
        conflicting_sources=conflicting_annotated,
        ind_support_count=ind_count,
        ind_conflict_count=ind_conflict_count,
    )

    return {
        "assessment": assessment,
        "final_verdict": _map_assessment_to_verdict(assessment),
        "explanation": human_explanation["summary"],
        "human_explanation": human_explanation,
        "query_used": subject if (is_death_claim and subject) else query,
        "sources_checked_count": len(articles) + (1 if wiki_bio else 0),
        "independent_sources_count": ind_count,
        "evidence_coverage": {
            "level": cov_level,
            "score": cov_score,
            "independent_supporting_count": ind_support_count,
            "independent_conflicting_count": ind_conflict_count,
            "syndicated_copies_count": total_syndicated,
        },
        "matching_sources": matching_annotated[:8],
        "conflicting_sources": conflicting_annotated[:8],
        "related_news": filtered_related,
        "verified_at": datetime.utcnow().isoformat(),
    }
