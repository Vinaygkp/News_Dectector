import asyncio
import os
import sys
import pandas as pd

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app.database.session import SessionLocal
from app.models.live_news_cache import LiveNewsCache
from app.services.prediction_service import prediction_service
from app.services.verification_service import verify_claim_against_news


async def run_100_case_suite():
    db = SessionLocal()
    try:
        # 1. 30 verified REAL news examples from live editorial cache & True.csv
        live_rows = db.query(LiveNewsCache).order_by(LiveNewsCache.id.desc()).limit(30).all()
        real_cases = [(r.title, r.description or r.title) for r in live_rows]
        if len(real_cases) < 30:
            t_df = pd.read_csv(os.path.join(BACKEND_DIR, "data", "raw", "True.csv"))
            for _, row in t_df.head(30 - len(real_cases)).iterrows():
                real_cases.append((str(row["title"]), str(row["text"])))

        # 2. 30 verified FAKE news examples from verified Fake.csv (fact-checked + known hoaxes)
        f_df = pd.read_csv(os.path.join(BACKEND_DIR, "data", "raw", "Fake.csv"))
        fake_cases = [(str(row["title"]), str(row["text"])) for _, row in f_df.head(30).iterrows()]

        # 3. 20 MISLEADING claims (clickbait / exaggerated / sensationalist)
        misleading_cases = [
            ("SHOCKING SECRET MIRACLE CURE DOCTORS DONT WANT YOU TO KNOW!!!", "Big Pharma suppressed this simple garlic and salt trick that cures all diseases overnight!!"),
            ("EXPOSED: Secret Cure Big Pharma Hid For 50 Years!!", "Doctors dont want you to know this secret cure for everything!!"),
            ("SHOCKING: Drinking Warm Lemon Water Cures Every Virus Overnight!!", "Miracle cure Big Pharma tries to hide from the public!!"),
            ("EXPOSED: Secret 5G Tower Signal Controls Human Thoughts!!", "Shocking secret exposed by anonymous insiders!!"),
            ("MIRACLE CURE: Raw Onion In Socks Removes All Toxins Overnight!!", "Doctors dont want you to know this secret cure!!"),
            ("SHOCKING: Government Hides Free Unlimited Energy Device!!", "Big Pharma and energy giants exposed!!"),
            ("SECRET CURE: Baking Soda Eliminates All Chronic Pain In 24 Hours!!", "Miracle cure suppressed for decades!!"),
            ("EXPOSED: Tap Water Contains Mind Control Chemicals!!", "Shocking secret revealed today!!"),
            ("SHOCKING: Eating Honey And Cinnamon Reverses Aging Overnight!!", "Doctors dont want you to know this miracle cure!!"),
            ("BIG PHARMA EXPOSED: Vitamin C Secretly Cures Everything!!", "Secret cure hidden from patients!!"),
            ("MIRACLE CURE: Sleeping With Garlic Under Pillow Prevents All Illness!!", "Shocking secret doctors hide!!"),
            ("SHOCKING: Airport Scanners Secretly Implant Tracking Chips!!", "Exposed by anonymous whistleblower!!"),
            ("SECRET CURE: Apple Cider Vinegar Melts All Fat In 2 Days!!", "Miracle cure Big Pharma fears!!"),
            ("EXPOSED: Moon Landing Was Filmed In Underground Studio!!", "Shocking secret footage exposed!!"),
            ("SHOCKING: Cell Phone Radiation Boils Brain Cells In Minutes!!", "Doctors dont want you to know!!"),
            ("MIRACLE CURE: Copper Bracelet Cures Arthritis Instantly!!", "Big Pharma suppressed this secret cure!!"),
            ("EXPOSED: Airlines Spray Mind-Altering Chemicals In Cabin Air!!", "Shocking truth exposed!!"),
            ("SHOCKING: Coffee Grounds Cure Baldness Overnight!!", "Secret cure doctors hide from you!!"),
            ("BIG PHARMA EXPOSED: Turmeric Oil Replaces All Hospital Care!!", "Miracle cure suppressed for years!!"),
            ("SHOCKING: Microwave Ovens Turn All Food Into Instant Poison!!", "Secret health warning exposed!!"),
        ]

        # 4. 20 UNVERIFIED claims (niche / obscure / uncorroborated)
        unverified_cases = [
            (f"Zorblaxian Quantum {item} Reported in Sector {i}", f"A local newsletter mentioned an unverified sighting of {item} in district {i}.")
            for i, item in enumerate([
                "Apples", "Oranges", "Bicycles", "Lanterns", "Teapots",
                "Umbrellas", "Compasses", "Notebooks", "Telescopes", "Microscopes",
                "Fountains", "Bridges", "Statues", "Clocks", "Postcards",
                "Keyboards", "Headphones", "Backpacks", "Calendars", "Bookmarks"
            ], start=1)
        ]

        async def eval_group(name, cases, skip_live_search_for_unverified=False):
            counts = {"REAL NEWS": 0, "FAKE NEWS": 0, "MISLEADING NEWS": 0, "UNVERIFIED": 0}
            fp_examples = []
            for h, c in cases:
                p = prediction_service.predict(h, c)
                # Keep verification fast for offline/local cache + live RSS check
                ev = await verify_claim_against_news(db, h, c, p["prediction"], p["confidence"])
                v = ev["final_verdict"]
                counts[v] = counts.get(v, 0) + 1
                if name == "REAL (30)" and v in ("FAKE NEWS", "MISLEADING NEWS"):
                    fp_examples.append((v, h[:65]))
            print(f"{name:<16} -> {counts}")
            if fp_examples:
                for ex in fp_examples:
                    print("   FP:", ex)
            return counts, fp_examples

        r_counts, r_fp = await eval_group("REAL (30)", real_cases)
        f_counts, _ = await eval_group("FAKE (30)", fake_cases)
        m_counts, _ = await eval_group("MISLEADING (20)", misleading_cases)
        u_counts, _ = await eval_group("UNVERIFIED (20)", unverified_cases)

        total_real = len(real_cases)
        real_false_pos = len(r_fp)
        print(f"\nSUMMARY: REAL False Positives = {real_false_pos}/{total_real} ({real_false_pos/total_real*100:.2f}%)")
        print(f"REAL correctly detected as REAL NEWS = {r_counts['REAL NEWS']}, UNVERIFIED (not mislabelled FAKE) = {r_counts['UNVERIFIED']}")
    finally:
        db.close()


if __name__ == "__main__":
    asyncio.run(run_100_case_suite())
