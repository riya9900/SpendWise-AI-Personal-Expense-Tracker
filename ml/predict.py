"""Use the saved model to suggest a category.

Heavy libraries are imported only when needed, so the app still starts and
works if the model, or scikit-learn itself, is missing.
"""
from pathlib import Path

from .text import normalise_text

DEFAULT_MODEL_PATH = Path(__file__).parent / "models" / "category_model.joblib"

_loaded = {}  # path -> (file time, model), so we read the file only once


class ModelUnavailable(Exception):
    """There is no usable model."""


def load_model(path=DEFAULT_MODEL_PATH):
    """Load the model saved by ml.train. Only load files you created yourself:
    opening a joblib file from someone else can run their code."""
    path = str(path)
    try:
        stamp = Path(path).stat().st_mtime_ns
    except OSError:
        raise ModelUnavailable("No trained model yet. Run: python -m ml.train") from None
    if path in _loaded and _loaded[path][0] == stamp:  # reloads after retraining
        return _loaded[path][1]
    try:
        import joblib

        bundle = joblib.load(path)
        bundle["pipeline"], bundle["threshold"]  # both must exist
    except Exception as error:  # damaged file, missing library, old version...
        raise ModelUnavailable(
            "The model could not be loaded. Run: python -m ml.train") from error
    _loaded[path] = (stamp, bundle)
    return bundle


def _uncertain(reason, confidence, threshold, guesses=()):
    return {"category": None, "confidence": confidence, "suggestion_available": False,
            "reason": reason, "threshold": threshold, "top_guesses": list(guesses)}


def predict_category(description, model_path=DEFAULT_MODEL_PATH):
    if not isinstance(description, str) or not description.strip():
        raise ValueError("Description cannot be empty.")
    bundle = load_model(model_path)
    pipeline, threshold = bundle["pipeline"], bundle["threshold"]

    if not normalise_text(description):  # only numbers or non-English letters
        return _uncertain("unknown_words", 0.0, threshold)
    try:
        # If no word or letter piece was seen in training, any guess is noise.
        if pipeline[:-1].transform([description]).nnz == 0:
            return _uncertain("unknown_words", 0.0, threshold)
        probabilities = pipeline.predict_proba([description])[0]
    except Exception as error:
        raise ModelUnavailable(
            "The model could not be used. Run: python -m ml.train") from error

    ranked = sorted(zip(pipeline.classes_, probabilities), key=lambda p: -p[1])
    guesses = [{"category": str(name), "confidence": round(float(p), 3)}
               for name, p in ranked[:3]]
    best, confidence = str(ranked[0][0]), float(ranked[0][1])
    if confidence < threshold:
        return _uncertain("low_confidence", round(confidence, 3), threshold, guesses)
    return {"category": best, "confidence": round(confidence, 3),
            "suggestion_available": True, "reason": "ok", "threshold": threshold,
            "top_guesses": guesses}
