import sys
import os
import json
import shutil
import joblib
import pandas as pd
from datetime import datetime
from sklearn.model_selection import train_test_split
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.naive_bayes import MultinomialNB
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, confusion_matrix

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND_DIR)
os.chdir(BACKEND_DIR)

from app.database.session import SessionLocal
from app.database.connection import Base, engine
from app.models.news_dataset import NewsDataset
from app.models.model_metrics import ModelMetrics
from app.models.model_version import ModelVersion
from app.models.system_tracking import DatasetVersion
from app.core.config import settings
from app.services.nlp_service import preprocess_text, combine_text


def resolve_path(relative_path: str) -> str:
    if os.path.isabs(relative_path):
        return relative_path
    return os.path.join(BACKEND_DIR, relative_path)


def backup_existing_artifacts(artifacts_dir: str):
    """Preserve previous working model artifacts for rollback."""
    rollback_dir = os.path.join(artifacts_dir, "rollback")
    os.makedirs(rollback_dir, exist_ok=True)
    for fname in ["model.pkl", "vectorizer.pkl", "all_models.pkl", "metrics.json", "model_metadata.json"]:
        src = os.path.join(artifacts_dir, fname)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(rollback_dir, fname))


def train():
    print("=" * 65)
    print("TruthLens ML Training Pipeline (Deduplicated Train/Val/Test)")
    print("=" * 65)

    model_path = resolve_path(settings.MODEL_PATH)
    vectorizer_path = resolve_path(settings.VECTORIZER_PATH)
    metrics_path = resolve_path(settings.METRICS_PATH)
    artifacts_dir = os.path.dirname(model_path)
    os.makedirs(artifacts_dir, exist_ok=True)

    db = SessionLocal()
    try:
        Base.metadata.create_all(bind=engine)
    except Exception:
        pass
    records = []
    source_summary = {}
    try:
        rows = db.query(NewsDataset.title, NewsDataset.text, NewsDataset.label, NewsDataset.source_dataset).all()
        if rows:
            records = [(r[0], r[1], r[2]) for r in rows]
            for r in rows:
                src = r[3] or "Unknown"
                source_summary[src] = source_summary.get(src, 0) + 1
    except Exception as e:
        print(f"DB load warning: {e}")

    if not records:
        true_csv = os.path.join(BACKEND_DIR, "data", "raw", "True.csv")
        fake_csv = os.path.join(BACKEND_DIR, "data", "raw", "Fake.csv")
        if os.path.exists(true_csv) and os.path.exists(fake_csv):
            t_df = pd.read_csv(true_csv)
            f_df = pd.read_csv(fake_csv)
            t_df["label"] = 0
            f_df["label"] = 1
            raw_df = pd.concat([t_df[["title", "text", "label"]], f_df[["title", "text", "label"]]], ignore_index=True)
            records = list(raw_df.itertuples(index=False, name=None))
            source_summary = {"True.csv": len(t_df), "Fake.csv": len(f_df)}

    if not records:
        print("ERROR: No verified training records available.")
        db.close()
        return

    df = pd.DataFrame(records, columns=["title", "text", "label"])
    raw_count = len(df)
    print(f"[1/6] Loaded {raw_count} raw records (Real: {(df['label']==0).sum()}, Fake: {(df['label']==1).sum()})")

    df["combined"] = df.apply(
        lambda row: combine_text(str(row["title"]) if row["title"] else "", str(row["text"]) if row["text"] else ""),
        axis=1,
    )
    df["processed"] = df["combined"].apply(preprocess_text)
    df = df[df["processed"].str.len() > 0].copy()

    # Deduplicate to prevent train/val/test data leakage
    before_dedup = len(df)
    df = df.drop_duplicates(subset=["processed"], keep="first").reset_index(drop=True)
    unique_count = len(df)
    print(f"[2/6] Deduplicated: {before_dedup} -> {unique_count} unique samples (Real: {(df['label']==0).sum()}, Fake: {(df['label']==1).sum()})")

    X = df["processed"]
    y = df["label"]

    # Stratified 70 / 15 / 15 split
    X_train, X_temp, y_train, y_temp = train_test_split(X, y, test_size=0.30, random_state=42, stratify=y)
    X_val, X_test, y_val, y_test = train_test_split(X_temp, y_temp, test_size=0.50, random_state=42, stratify=y_temp)
    print(f"[3/6] Split sizes -> Train: {len(X_train)}, Val: {len(X_val)}, Test: {len(X_test)}")

    vectorizer = TfidfVectorizer(max_features=5000, ngram_range=(1, 2), stop_words="english", sublinear_tf=True)
    X_train_vec = vectorizer.fit_transform(X_train)
    X_val_vec = vectorizer.transform(X_val)
    X_test_vec = vectorizer.transform(X_test)
    print(f"[4/6] TF-IDF Vocabulary size: {len(vectorizer.vocabulary_)}")

    models = {
        "Logistic Regression": LogisticRegression(max_iter=1000, C=2.0, class_weight="balanced", random_state=42),
        "Multinomial Naive Bayes": MultinomialNB(alpha=0.5),
        "Decision Tree": DecisionTreeClassifier(max_depth=12, class_weight="balanced", random_state=42),
        "Gradient Boosting": GradientBoostingClassifier(n_estimators=100, random_state=42),
        "Random Forest": RandomForestClassifier(n_estimators=150, class_weight="balanced", random_state=42),
    }

    results = {}
    trained_models = {}
    print("[5/6] Training and evaluating models...")
    for name, model in models.items():
        model.fit(X_train_vec, y_train)
        val_pred = model.predict(X_val_vec)
        test_pred = model.predict(X_test_vec)

        val_f1 = float(f1_score(y_val, val_pred, zero_division=0))
        acc = float(accuracy_score(y_test, test_pred))
        prec = float(precision_score(y_test, test_pred, zero_division=0))
        rec = float(recall_score(y_test, test_pred, zero_division=0))
        f1 = float(f1_score(y_test, test_pred, zero_division=0))
        cm = confusion_matrix(y_test, test_pred, labels=[0, 1]).tolist()
        tn, fp, fn, tp = cm[0][0], cm[0][1], cm[1][0], cm[1][1]
        fpr = float(fp / (fp + tn)) if (fp + tn) > 0 else 0.0
        fnr = float(fn / (fn + tp)) if (fn + tp) > 0 else 0.0

        results[name] = {
            "accuracy": round(acc, 4),
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "f1": round(f1, 4),
            "val_f1": round(val_f1, 4),
            "fpr": round(fpr, 4),
            "fnr": round(fnr, 4),
            "confusion_matrix": cm,
        }
        trained_models[name] = model
        print(f"   {name:<26} Test Acc={acc:.4f} F1={f1:.4f} FPR={fpr:.4f} FNR={fnr:.4f} CM={cm}")

        try:
            db.add(ModelMetrics(
                model_name=name,
                accuracy=acc,
                precision_score=prec,
                recall_score=rec,
                f1_score=f1,
                training_samples=len(X_train),
                test_samples=len(X_test),
            ))
        except Exception:
            pass

    # Backup previous working artifacts for rollback before saving new ones
    backup_existing_artifacts(artifacts_dir)

    production_model_name = settings.MODEL_NAME
    if production_model_name not in trained_models:
        production_model_name = "Logistic Regression"
    production_model = trained_models[production_model_name]

    joblib.dump(production_model, model_path)
    joblib.dump(vectorizer, vectorizer_path)
    all_models_path = os.path.join(artifacts_dir, "all_models.pkl")
    joblib.dump(trained_models, all_models_path)

    with open(metrics_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=4)

    # Determine next version
    next_version = "2.0"
    try:
        prev_v = db.query(ModelVersion).order_by(ModelVersion.id.desc()).first()
        if prev_v and prev_v.version:
            major, minor = prev_v.version.split(".")
            next_version = f"{major}.{int(minor) + 1}"
    except Exception:
        pass

    metadata = {
        "model_name": production_model_name,
        "version": next_version,
        "training_date": datetime.utcnow().isoformat(),
        "raw_dataset_size": raw_count,
        "dataset_size": unique_count,
        "training_samples": len(X_train),
        "validation_samples": len(X_val),
        "test_samples": len(X_test),
        "features": len(vectorizer.vocabulary_),
        "random_state": 42,
        "vectorizer": "TfidfVectorizer",
        "vectorizer_config": {"max_features": 5000, "ngram_range": [1, 2]},
        "rollback_available": True,
    }
    metadata_path = os.path.join(artifacts_dir, "model_metadata.json")
    with open(metadata_path, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=4)

    try:
        db.add(ModelVersion(
            model_name=production_model_name,
            version=next_version,
            vectorizer_name="TfidfVectorizer",
            training_date=datetime.utcnow(),
            dataset_size=unique_count,
            model_path=model_path,
            vectorizer_path=vectorizer_path,
        ))
        db.add(DatasetVersion(
            version=next_version,
            total_samples=raw_count,
            unique_samples=unique_count,
            real_count=int((df["label"] == 0).sum()),
            fake_count=int((df["label"] == 1).sum()),
            sources_summary=json.dumps(source_summary),
            notes="Deduplicated stratified train/val/test evaluation",
        ))
        db.commit()
    except Exception as e:
        db.rollback()
        print(f"DB metadata save warning: {e}")
    finally:
        db.close()

    print(f"\n[6/6] Saved artifacts v{next_version} and rollback snapshot successfully.")


if __name__ == "__main__":
    train()
