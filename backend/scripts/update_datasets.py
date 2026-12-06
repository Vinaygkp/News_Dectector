import os
import re
import sys
import json
import html
import shutil
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import httpx
import pandas as pd

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO_ROOT = os.path.dirname(BACKEND_DIR)
sys.path.insert(0, BACKEND_DIR)
os.chdir(BACKEND_DIR)

from app.database.session import SessionLocal
from app.database.connection import Base, engine
from app.models.news_dataset import NewsDataset
from app.models.system_tracking import DatasetVersion

VERIFIED_REAL_FEEDS = [
    ("Politics", "BBC Politics", "https://feeds.bbci.co.uk/news/politics/rss.xml"),
    ("Politics", "NPR Politics", "https://feeds.npr.org/1014/rss.xml"),
    ("Technology", "BBC Technology", "https://feeds.bbci.co.uk/news/technology/rss.xml"),
    ("Technology", "Ars Technica", "https://feeds.arstechnica.com/arstechnica/index"),
    ("Business", "BBC Business", "https://feeds.bbci.co.uk/news/business/rss.xml"),
    ("Economy", "CNBC Economy", "https://www.cnbc.com/id/20910258/device/rss/rss.html"),
    ("Sports", "BBC Sport", "https://feeds.bbci.co.uk/sport/rss.xml"),
    ("Sports", "ESPN", "https://www.espn.com/espn/rss/news"),
    ("Science", "BBC Science", "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml"),
    ("Science", "ScienceDaily", "https://www.sciencedaily.com/rss/all.xml"),
    ("Health", "BBC Health", "https://feeds.bbci.co.uk/news/health/rss.xml"),
    ("Health", "NPR Health", "https://feeds.npr.org/1128/rss.xml"),
    ("Education", "BBC Education", "https://feeds.bbci.co.uk/news/education/rss.xml"),
    ("Education", "NPR Education", "https://feeds.npr.org/1013/rss.xml"),
    ("International Affairs", "BBC World", "https://feeds.bbci.co.uk/news/world/rss.xml"),
    ("International Affairs", "NPR World", "https://feeds.npr.org/1004/rss.xml"),
    ("Entertainment", "BBC Entertainment", "https://feeds.bbci.co.uk/news/entertainment_and_arts/rss.xml"),
]

FACTCHECK_FEEDS = [
    ("PolitiFact", "https://www.politifact.com/rss/factchecks/"),
    ("FactCheck.org", "https://www.factcheck.org/feed/"),
    ("Snopes", "https://www.snopes.com/feed/"),
]

EXPLICIT_FALSE_CUES = [
    "pants on fire", "false claim", "falsely", "no evidence", "debunked",
    "fabricated", "hoax", "incorrectly claims", "aren't from", "not from",
    "fake", "made up", "baseless", "not true"
]


def norm_text(s: str) -> str:
    return re.sub(r"[^a-z0-9\s]", "", (s or "").lower()).strip()


def clean_html(raw: str) -> str:
    t = html.unescape(raw or "")
    t = re.sub(r"<[^>]+>", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def format_date(raw: str) -> str:
    if not raw:
        return datetime.now(timezone.utc).strftime("%B %d, %Y")
    try:
        dt = parsedate_to_datetime(raw.strip())
        return dt.strftime("%B %d, %Y")
    except Exception:
        return raw.strip()[:40]


def parse_items_regex(xml_text: str):
    items = re.findall(r"<item>(.*?)</item>", xml_text, re.DOTALL)
    out = []
    for it in items:
        t = re.search(r"<title>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</title>", it, re.DOTALL)
        d = re.search(r"<description>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</description>", it, re.DOTALL)
        l = re.search(r"<link>(.*?)</link>", it, re.DOTALL)
        p = re.search(r"<pubDate>(.*?)</pubDate>", it, re.DOTALL)
        title = clean_html(t.group(1)) if t else ""
        desc = clean_html(d.group(1)) if d else ""
        link = l.group(1).strip() if l else ""
        pub = format_date(p.group(1)) if p else datetime.now(timezone.utc).strftime("%B %d, %Y")
        if title and len(title) >= 15:
            out.append({"title": title, "text": desc or title, "url": link, "date": pub})
    return out


def backup_originals():
    for base in [os.path.join(BACKEND_DIR, "data"), os.path.join(REPO_ROOT, "data")]:
        raw_dir = os.path.join(base, "raw")
        bkp_dir = os.path.join(base, "backups", "v1.0")
        os.makedirs(bkp_dir, exist_ok=True)
        for fname in ["True.csv", "Fake.csv"]:
            src = os.path.join(raw_dir, fname)
            dst = os.path.join(bkp_dir, fname)
            if os.path.exists(src) and not os.path.exists(dst):
                shutil.copy2(src, dst)


def run():
    print("=" * 65)
    print("TruthLens Dataset Inspection, Cleaning & Real-Time Expansion")
    print("=" * 65)

    backup_originals()
    true_csv = os.path.join(BACKEND_DIR, "data", "raw", "True.csv")
    fake_csv = os.path.join(BACKEND_DIR, "data", "raw", "Fake.csv")

    orig_true = pd.read_csv(true_csv)
    orig_fake = pd.read_csv(fake_csv)
    orig_true_count = len(orig_true)
    orig_fake_count = len(orig_fake)
    print(f"Original counts -> True.csv: {orig_true_count}, Fake.csv: {orig_fake_count}")

    # Clean & deduplicate existing datasets
    seen_titles = set()
    real_rows = []
    fake_rows = []
    provenance_rows = []
    duplicates_removed = 0
    rejected_count = 0

    for _, r in orig_true.iterrows():
        title = str(r.get("title") or "").strip()
        text = str(r.get("text") or "").strip()
        nt = norm_text(title)
        if not title or not text or len(nt) < 10:
            rejected_count += 1
            continue
        if nt in seen_titles:
            duplicates_removed += 1
            continue
        seen_titles.add(nt)
        real_rows.append({"title": title, "text": text, "subject": str(r.get("subject") or "General"), "date": str(r.get("date") or "")})
        provenance_rows.append({"title": title, "label": "REAL", "source": "Original True.csv", "url": "", "date": str(r.get("date") or ""), "reason": "Original verified dataset"})

    for _, r in orig_fake.iterrows():
        title = str(r.get("title") or "").strip()
        text = str(r.get("text") or "").strip()
        nt = norm_text(title)
        if not title or not text or len(nt) < 10:
            rejected_count += 1
            continue
        if nt in seen_titles:
            duplicates_removed += 1
            continue
        seen_titles.add(nt)
        fake_rows.append({"title": title, "text": text, "subject": str(r.get("subject") or "News"), "date": str(r.get("date") or "")})
        provenance_rows.append({"title": title, "label": "FAKE", "source": "Original Fake.csv", "url": "", "date": str(r.get("date") or ""), "reason": "Original dataset"})

    print(f"After deduplication -> Unique REAL: {len(real_rows)}, Unique FAKE: {len(fake_rows)}, Duplicates removed: {duplicates_removed}")

    # Fetch real editorial news across 10 categories
    headers = {"User-Agent": "TruthLens-DatasetBuilder/1.0"}
    new_real_added = 0
    new_fake_added = 0
    uncertain_rows = []
    sources_used = set()

    with httpx.Client(timeout=10.0, follow_redirects=True, headers=headers) as client:
        for category, source_name, url in VERIFIED_REAL_FEEDS:
            try:
                resp = client.get(url)
                if resp.status_code != 200:
                    continue
                items = parse_items_regex(resp.text)
                sources_used.add(source_name)
                for it in items[:10]:
                    nt = norm_text(it["title"])
                    if nt in seen_titles:
                        duplicates_removed += 1
                        continue
                    if len(it["text"]) < 30:
                        rejected_count += 1
                        continue
                    seen_titles.add(nt)
                    real_rows.append({"title": it["title"], "text": it["text"], "subject": category, "date": it["date"]})
                    provenance_rows.append({"title": it["title"], "label": "REAL", "source": source_name, "url": it["url"], "date": it["date"], "reason": f"Editorial RSS from {source_name}"})
                    new_real_added += 1
            except Exception as e:
                print(f"Feed skipped ({source_name}): {e}")

        for source_name, url in FACTCHECK_FEEDS:
            try:
                resp = client.get(url)
                if resp.status_code != 200:
                    continue
                items = parse_items_regex(resp.text)
                sources_used.add(source_name)
                for it in items:
                    nt = norm_text(it["title"])
                    if nt in seen_titles:
                        duplicates_removed += 1
                        continue
                    combined_lower = f"{it['title']} {it['text']}".lower()
                    matched_cue = next((c for c in EXPLICIT_FALSE_CUES if c in combined_lower), None)
                    if matched_cue and len(it["text"]) >= 25:
                        seen_titles.add(nt)
                        fake_rows.append({"title": it["title"], "text": it["text"], "subject": "FactCheck-False", "date": it["date"]})
                        provenance_rows.append({"title": it["title"], "label": "FAKE", "source": source_name, "url": it["url"], "date": it["date"], "reason": f"Fact-check debunk cue '{matched_cue}' from {source_name}"})
                        new_fake_added += 1
                    else:
                        uncertain_rows.append({"title": it["title"], "text": it["text"], "source": source_name, "url": it["url"], "date": it["date"], "reason": "No explicit false rating cue in RSS summary; held for manual review"})
            except Exception as e:
                print(f"Fact-check feed skipped ({source_name}): {e}")

    true_df_out = pd.DataFrame(real_rows, columns=["title", "text", "subject", "date"])
    fake_df_out = pd.DataFrame(fake_rows, columns=["title", "text", "subject", "date"])
    uncertain_df_out = pd.DataFrame(uncertain_rows)
    prov_df_out = pd.DataFrame(provenance_rows)

    # Save updated datasets to both backend/data/raw and data/raw
    for raw_dir in [os.path.join(BACKEND_DIR, "data", "raw"), os.path.join(REPO_ROOT, "data", "raw")]:
        os.makedirs(raw_dir, exist_ok=True)
        true_df_out.to_csv(os.path.join(raw_dir, "True.csv"), index=False)
        fake_df_out.to_csv(os.path.join(raw_dir, "Fake.csv"), index=False)

    data_dir = os.path.join(BACKEND_DIR, "data")
    uncertain_df_out.to_csv(os.path.join(data_dir, "review_uncertain.csv"), index=False)
    prov_df_out.to_csv(os.path.join(data_dir, "dataset_provenance.csv"), index=False)

    version_info = {
        "version": "2.0",
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "original_counts": {"True.csv": orig_true_count, "Fake.csv": orig_fake_count},
        "final_counts": {"True.csv": len(true_df_out), "Fake.csv": len(fake_df_out)},
        "new_records_added": {"REAL": new_real_added, "FAKE": new_fake_added, "total": new_real_added + new_fake_added},
        "duplicates_removed": duplicates_removed,
        "rejected_records": rejected_count,
        "uncertain_separated": len(uncertain_df_out),
        "sources_used": sorted(sources_used),
    }
    with open(os.path.join(data_dir, "dataset_version.json"), "w", encoding="utf-8") as f:
        json.dump(version_info, f, indent=4)

    # Sync verified dataset into PostgreSQL news_dataset table
    db = SessionLocal()
    try:
        Base.metadata.create_all(bind=engine)
        db.query(NewsDataset).delete()
        batch = []
        for r in real_rows:
            batch.append(NewsDataset(title=r["title"], text=r["text"], subject=r["subject"], date=r["date"], label=0, source_dataset="True.csv v2.0"))
        for r in fake_rows:
            batch.append(NewsDataset(title=r["title"], text=r["text"], subject=r["subject"], date=r["date"], label=1, source_dataset="Fake.csv v2.0"))
        db.add_all(batch)
        db.add(DatasetVersion(
            version="2.0",
            total_samples=len(true_df_out) + len(fake_df_out),
            unique_samples=len(true_df_out) + len(fake_df_out),
            real_count=len(true_df_out),
            fake_count=len(fake_df_out),
            sources_summary=json.dumps(sorted(sources_used)),
            notes=f"Added {new_real_added} REAL + {new_fake_added} FAKE; separated {len(uncertain_df_out)} uncertain",
        ))
        db.commit()
    except Exception as e:
        db.rollback()
        print(f"DB sync warning: {e}")
    finally:
        db.close()

    print("\nDATASET UPDATE SUMMARY:")
    print(json.dumps(version_info, indent=2))


if __name__ == "__main__":
    run()
