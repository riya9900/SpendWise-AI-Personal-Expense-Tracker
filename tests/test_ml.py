"""Phase 5: the dataset, training, saved model, predictions and API."""
import difflib
import itertools

import pytest

from ml.data_preparation import CATEGORIES, load_dataset, statistics
from ml.predict import ModelUnavailable, load_model, predict_category
from ml.text import normalise_text
from ml.train import choose_threshold, train


@pytest.fixture(scope="module")
def trained(tmp_path_factory):
    """Train once, into a temporary folder: your own model is not touched."""
    path = tmp_path_factory.mktemp("model") / "model.joblib"
    return path, train(model_path=path)


@pytest.fixture
def ml_client(app, client, trained):
    app.config["ML_MODEL_PATH"] = str(trained[0])
    return client


def ask(client, body):
    return client.post("/api/ml/predict-category", json=body)


# --- Dataset ---------------------------------------------------------------

def test_dataset_is_clean_and_covers_every_category():
    data = load_dataset()
    stats = statistics(data)
    assert set(stats["per_category"]) == set(CATEGORIES)
    assert min(stats["per_category"].values()) >= 40
    assert data["text"].is_unique


def test_categories_match_the_application():
    from app.db import DEFAULT_CATEGORIES
    assert set(CATEGORIES) == {n for n, t in DEFAULT_CATEGORIES if t == "expense"}


def test_no_near_identical_phrases_in_different_groups():
    """Such a pair could land on both sides of the train/test split."""
    data = load_dataset()
    pairs = [(a, b) for (a, g), (b, h) in itertools.combinations(
        zip(data["text"], data["group"]), 2)
        if g != h and difflib.SequenceMatcher(None, a, b).ratio() > 0.92]
    assert pairs == []


def test_cleaning_handles_missing_and_duplicates(tmp_path):
    path = tmp_path / "d.csv"
    path.write_text("description,category,group\nPizza!,Food,1\npizza 2,Food,1\n"
                    ",Food,2\nBus,,3\n123,Food,4\n", encoding="utf-8")
    assert list(load_dataset(path)["text"]) == ["pizza"]


@pytest.mark.parametrize("rows", ["x,Fodo,1", "x,Food,1\nX!,Rent,2"])
def test_bad_labels_are_refused(tmp_path, rows):
    path = tmp_path / "d.csv"
    path.write_text(f"description,category,group\n{rows}\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_dataset(path)


def test_normalise_text():
    assert normalise_text("Domino's PIZZA, order #4521") == "dominos pizza order"


# --- Training --------------------------------------------------------------

def test_training_saves_model_and_honest_metrics(trained):
    path, metrics = trained
    assert path.exists() and path.with_name("metrics.json").exists()
    assert metrics["train_examples"] + metrics["test_examples"] == metrics["dataset"]["examples"]
    # Far above guessing (10%); exact values differ a little between computers.
    assert metrics["test"]["accuracy"] > 0.5
    assert sum(map(sum, metrics["test"]["confusion_matrix"])) == metrics["test_examples"]


def test_training_refuses_a_tiny_dataset(tmp_path):
    path = tmp_path / "d.csv"
    path.write_text("description,category,group\npizza,Food,1\nbus,Transport,2\n",
                    encoding="utf-8")
    with pytest.raises(ValueError, match="Too little data"):
        train(data_path=path, model_path=tmp_path / "m.joblib")
    assert not (tmp_path / "m.joblib").exists()


def test_threshold_rule():
    import numpy as np
    confidence = np.array([0.31, 0.41, 0.9, 0.95])
    assert choose_threshold(confidence, np.array([False, True, True, True])) == 0.35


def test_split_keeps_groups_apart():
    from sklearn.model_selection import StratifiedGroupKFold
    data = load_dataset()
    splitter = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=42)
    a, b = next(splitter.split(data["text"], data["category"], data["group"]))
    assert not set(data["group"].iloc[a]) & set(data["group"].iloc[b])


# --- Loading and predicting --------------------------------------------------

def test_load_model(trained):
    bundle = load_model(trained[0])
    assert sorted(bundle["pipeline"].classes_) == sorted(CATEGORIES)


@pytest.mark.parametrize("text, category", [
    ("Domino's Pizza", "Food"), ("Uber Ride", "Transport"),
    ("Electricity Bill", "Bills and Utilities"), ("Movie Ticket", "Entertainment"),
])
def test_familiar_phrases(trained, text, category):
    # These are in the training data, so this checks wiring, not accuracy.
    result = predict_category(text, trained[0])
    assert result["category"] == category
    assert result["threshold"] <= result["confidence"] <= 1


@pytest.mark.parametrize("text", ["12345 !!", "ज़ोमैटो", "qqqq"])
def test_unreadable_text_is_uncertain(trained, text):
    result = predict_category(text, trained[0])
    assert result["category"] is None and result["suggestion_available"] is False


def test_low_confidence_gives_no_category(trained, tmp_path):
    import joblib
    bundle = dict(joblib.load(trained[0]), threshold=1.01)
    path = tmp_path / "strict.joblib"
    joblib.dump(bundle, path)
    result = predict_category("Uber Ride", path)
    assert result["reason"] == "low_confidence"
    assert result["category"] is None and result["top_guesses"]


@pytest.mark.parametrize("text", ["", "   ", None, 5])
def test_empty_description(trained, text):
    with pytest.raises(ValueError):
        predict_category(text, trained[0])


@pytest.mark.parametrize("content", [None, b"not a model"])
def test_missing_or_damaged_model(tmp_path, content):
    path = tmp_path / "m.joblib"
    if content:
        path.write_bytes(content)
    with pytest.raises(ModelUnavailable):
        predict_category("pizza", path)


# --- API ---------------------------------------------------------------------

def test_endpoint(ml_client):
    body = ask(ml_client, {"description": "Dominos pizza order"}).get_json()
    assert body["category"] == "Food" and body["suggestion_available"] is True
    names = {c["id"]: c["name"] for c in
             ml_client.get("/api/categories").get_json()["categories"]}
    assert names[body["category_id"]] == "Food"


@pytest.mark.parametrize("body", [
    {}, {"description": ""}, {"description": 7}, {"description": "x" * 201},
    {"description": "pizza", "extra": 1}, [1],
])
def test_endpoint_invalid_input(ml_client, body):
    response = ask(ml_client, body)
    assert response.status_code == 400 and response.get_json()["details"]


def test_endpoint_needs_json(ml_client):
    assert ml_client.post("/api/ml/predict-category", data="x").status_code == 415


def test_app_works_without_a_model(app, client, tmp_path):
    app.config["ML_MODEL_PATH"] = str(tmp_path / "none.joblib")
    response = ask(client, {"description": "pizza"})
    assert response.status_code == 503
    assert "python -m ml.train" in response.get_json()["error"]
    assert client.get("/").status_code == 200
    assert add(client).status_code == 201


# --- Existing behaviour ------------------------------------------------------

def add(client):
    food = next(c["id"] for c in client.get("/api/categories").get_json()["categories"]
                if c["name"] == "Food")
    return client.post("/api/transactions", json={
        "type": "expense", "amount": 10, "category_id": food, "date": "2026-12-01"})
