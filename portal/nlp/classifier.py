"""Resume field classifier: TF-IDF features + logistic regression (scikit-learn).

The trained model is a file under nlp/models/. If it is missing, damaged, or scikit-learn is not
installed, `get_classifier()` returns None and the rest of the portal keeps working.
"""
import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

MODEL_DIR = Path(__file__).resolve().parent / "models"
MODEL_PATH = MODEL_DIR / "resume_classifier.joblib"
METRICS_PATH = MODEL_DIR / "metrics.json"

_cache = {"loaded": False, "model": None}


def build_pipeline():
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline

    return Pipeline([
        ("tfidf", TfidfVectorizer(
            lowercase=True, ngram_range=(1, 2), sublinear_tf=True, stop_words="english",
            min_df=2, max_features=30000, token_pattern=r"(?u)\b[a-zA-Z][a-zA-Z0-9+#./]*\b",
        )),
        ("clf", LogisticRegression(max_iter=2000, C=5.0, class_weight="balanced")),
    ])


def train(texts, labels, test_size=0.2, seed=42):
    """Fit a pipeline, evaluate it on held-out data, then refit on everything.

    Returns (model, metrics). Metrics come from the held-out split only.
    """
    import sklearn
    from sklearn.metrics import accuracy_score, classification_report, f1_score
    from sklearn.model_selection import train_test_split

    train_x, test_x, train_y, test_y = train_test_split(
        texts, labels, test_size=test_size, random_state=seed, stratify=labels)
    model = build_pipeline().fit(train_x, train_y)
    predicted = model.predict(test_x)
    metrics = {
        "accuracy": round(float(accuracy_score(test_y, predicted)), 4),
        "macro_f1": round(float(f1_score(test_y, predicted, average="macro")), 4),
        "train_size": len(train_x),
        "test_size": len(test_x),
        "classes": sorted(set(labels)),
        "sklearn_version": sklearn.__version__,
        "report": classification_report(test_y, predicted, output_dict=True, zero_division=0),
    }
    final = build_pipeline().fit(texts, labels)
    return final, metrics


def save(model, metrics):
    import joblib

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, MODEL_PATH)
    METRICS_PATH.write_text(json.dumps(metrics, indent=2), encoding="utf-8")


def get_classifier():
    """Load the saved model once. Returns None if it is unavailable."""
    if _cache["loaded"]:
        return _cache["model"]
    _cache["loaded"] = True
    if not MODEL_PATH.exists():
        return None
    try:
        import joblib

        _cache["model"] = joblib.load(MODEL_PATH)  # only ever load the file this project trained
    except Exception as error:  # missing scikit-learn, or a file from another version
        logger.warning("Resume model not loaded (retrain with 'manage.py train_resume_model'): %s", error)
    return _cache["model"]


def reset_cache():
    _cache.update(loaded=False, model=None)


def predict_field(text, top=3, model=None):
    """[(field, probability), ...] best first, or [] when no model or no text."""
    model = model or get_classifier()
    if model is None or not text.strip():
        return []
    try:
        probabilities = model.predict_proba([text])[0]
        ranked = sorted(zip(model.classes_, probabilities), key=lambda pair: pair[1], reverse=True)
        return [(str(label), round(float(p), 3)) for label, p in ranked[:top]]
    except Exception as error:
        logger.warning("Resume field prediction failed: %s", error)
        return []
