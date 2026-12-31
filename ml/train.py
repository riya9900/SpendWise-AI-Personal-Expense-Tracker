"""Train and evaluate the category model.    Run:  python -m ml.train

text -> TF-IDF (numbers) -> Logistic Regression -> probability of each category
"""
import json
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import sklearn
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
from sklearn.model_selection import StratifiedGroupKFold, cross_val_predict, cross_val_score
from sklearn.pipeline import FeatureUnion, Pipeline

from .data_preparation import DATA_PATH, load_dataset, statistics
from .predict import DEFAULT_MODEL_PATH
from .text import normalise_text

RANDOM_STATE = 42  # same number -> same split -> same results every time
TARGET_PRECISION = 0.85  # how often a shown suggestion should be right


def build_pipeline(features, c):
    """A Pipeline keeps the vectoriser and classifier together as one object."""
    # Whole words and word pairs: "pizza", "electricity bill".
    words = TfidfVectorizer(preprocessor=normalise_text, ngram_range=(1, 2),
                            sublinear_tf=True)
    if features == "words":
        vectoriser = words
    else:
        # Pieces of 3 to 5 letters, so "dominoz" still looks like "dominos".
        characters = TfidfVectorizer(preprocessor=normalise_text, analyzer="char_wb",
                                     ngram_range=(3, 5), sublinear_tf=True)
        vectoriser = FeatureUnion([("words", words), ("characters", characters)])
    classifier = LogisticRegression(C=c, max_iter=2000, class_weight="balanced",
                                    random_state=RANDOM_STATE)
    return Pipeline([("tfidf", vectoriser), ("classifier", classifier)])


def choose_threshold(confidence, correct):
    """Lowest confidence at which the suggestions are right often enough."""
    for threshold in np.arange(0.30, 0.81, 0.05):
        shown = confidence >= threshold
        if shown.any() and correct[shown].mean() >= TARGET_PRECISION:
            return round(float(threshold), 2)
    return 0.8


def train(data_path=DATA_PATH, model_path=DEFAULT_MODEL_PATH):
    data = load_dataset(data_path)
    smallest = data.groupby("category")["group"].nunique().min()
    if data["category"].nunique() < 2 or smallest < 10:
        raise ValueError("Too little data for a meaningful evaluation: "
                         "each category needs at least 10 different phrases.")

    # Split: one fifth is locked away for the final test. "Stratified" keeps the
    # category mix similar; "Group" keeps spelling variants on one side.
    splitter = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=RANDOM_STATE)
    train_rows, test_rows = next(splitter.split(data["text"], data["category"], data["group"]))
    training, testing = data.iloc[train_rows], data.iloc[test_rows]
    x, y, groups = training["description"], training["category"], training["group"]

    # Compare settings using ONLY the training part (cross-validation).
    comparison = []
    for features in ("words", "words+characters"):
        for c in (3, 10, 30):
            scores = cross_val_score(build_pipeline(features, c), x, y, groups=groups,
                                     cv=splitter, scoring="f1_macro")
            comparison.append({"features": features, "C": c,
                               "cv_macro_f1": round(float(scores.mean()), 3),
                               "cv_std": round(float(scores.std()), 3)})
    best = max(comparison, key=lambda row: row["cv_macro_f1"])
    model = build_pipeline(best["features"], best["C"])

    # Choose the confidence threshold, again from training data only.
    probabilities = cross_val_predict(model, x, y, groups=groups, cv=splitter,
                                      method="predict_proba")
    guesses = np.array(sorted(y.unique()))[probabilities.argmax(axis=1)]
    threshold = choose_threshold(probabilities.max(axis=1), guesses == y.to_numpy())

    # Final test on examples the model has never seen.
    model.fit(x, y)
    truth = testing["category"].to_numpy()
    probabilities = model.predict_proba(testing["description"])
    predicted = model.classes_[probabilities.argmax(axis=1)]
    shown = probabilities.max(axis=1) >= threshold
    labels = list(model.classes_)

    metrics = {
        "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sklearn_version": sklearn.__version__,
        "dataset": statistics(data),
        "train_examples": int(len(training)),
        "test_examples": int(len(testing)),
        "comparison": comparison,
        "chosen": best,
        "threshold": threshold,
        "test": {
            "accuracy": round(float(accuracy_score(truth, predicted)), 3),
            "report": classification_report(truth, predicted, labels=labels,
                                            output_dict=True, zero_division=0),
            "labels": labels,
            "confusion_matrix": confusion_matrix(truth, predicted, labels=labels).tolist(),
            "share_given_a_suggestion": round(float(shown.mean()), 3),
            "accuracy_of_suggestions": (round(float((predicted == truth)[shown].mean()), 3)
                                        if shown.any() else None),
        },
    }

    # The test is finished, so the saved model may now learn from every example.
    final = build_pipeline(best["features"], best["C"])
    final.fit(data["description"], data["category"])

    model_path = Path(model_path)
    model_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"pipeline": final, "threshold": threshold,
                 "sklearn_version": sklearn.__version__}, model_path)
    model_path.with_name("metrics.json").write_text(json.dumps(metrics, indent=2),
                                                    encoding="utf-8")
    return metrics


def print_report(metrics):
    data, test = metrics["dataset"], metrics["test"]
    print(f"\nExamples: {data['examples']} "
          f"(train {metrics['train_examples']}, test {metrics['test_examples']})")
    for name, count in data["per_category"].items():
        print(f"  {name:<20} {count}")
    print("\nSettings compared on the training part (cross-validation, macro F1):")
    for row in metrics["comparison"]:
        mark = "  <- chosen" if row == metrics["chosen"] else ""
        print(f"  {row['features']:<17} C={row['C']:<3} {row['cv_macro_f1']:.3f} "
              f"(+/- {row['cv_std']:.3f}){mark}")
    print(f"\nTest accuracy: {test['accuracy']:.1%}")
    print(f"\n  {'Category':<20} precision  recall  f1-score  examples")
    for name in test["labels"] + ["macro avg", "weighted avg"]:
        row = test["report"][name]
        print(f"  {name:<20} {row['precision']:9.2f} {row['recall']:7.2f} "
              f"{row['f1-score']:9.2f} {int(row['support']):9d}")
    print("\nConfusion matrix (row = true category, column = predicted, same order):")
    for name, row in zip(test["labels"], test["confusion_matrix"]):
        print(f"  {name:<20} " + " ".join(f"{n:3d}" for n in row))
    print(f"\nConfidence threshold: {metrics['threshold']:.0%}")
    print(f"  Test examples that got a suggestion: {test['share_given_a_suggestion']:.1%}")
    if test["accuracy_of_suggestions"] is not None:
        print(f"  Of those, correct: {test['accuracy_of_suggestions']:.1%}")


if __name__ == "__main__":
    print_report(train())
    print(f"\nModel saved to {DEFAULT_MODEL_PATH}")
