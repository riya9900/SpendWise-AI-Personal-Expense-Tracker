"""Load and clean the labelled examples with Pandas.

Feature = the description (what the model reads).
Label   = the category (what the model learns to answer).
Group   = spelling variants of one phrase share a number, so they are never
          split between training and testing.
"""
from pathlib import Path

import pandas as pd

from .text import normalise_text

DATA_PATH = Path(__file__).parent / "data" / "expense_descriptions.csv"

# The expense categories the application already has.
CATEGORIES = (
    "Food", "Groceries", "Transport", "Shopping", "Bills and Utilities",
    "Rent", "Health", "Education", "Entertainment", "Other",
)
COLUMNS = ["description", "category", "group"]


def load_dataset(path=DATA_PATH):
    """Return a clean table with the columns description, category, group, text."""
    data = pd.read_csv(path, encoding="utf-8")
    missing = [name for name in COLUMNS if name not in data.columns]
    if missing:
        raise ValueError(f"The dataset has no column: {', '.join(missing)}")

    # 1. Missing values: a row without all three parts cannot teach anything.
    data = data.dropna(subset=COLUMNS).copy()
    data["category"] = data["category"].str.strip()

    # 2. Category validation: a typing mistake would create a fake category.
    unknown = sorted(set(data["category"]) - set(CATEGORIES))
    if unknown:
        raise ValueError(f"Unknown categories in the dataset: {', '.join(unknown)}")

    # 3. Text normalisation.
    data["text"] = data["description"].astype(str).map(normalise_text)
    data = data[data["text"] != ""]

    # 4. Duplicates. The same text with two different labels is a contradiction.
    labels_per_text = data.groupby("text")["category"].nunique()
    conflicts = sorted(labels_per_text[labels_per_text > 1].index)
    if conflicts:
        raise ValueError(f"Same description, different categories: {conflicts}")
    return data.drop_duplicates(subset="text").reset_index(drop=True)


def statistics(data):
    words = data["text"].str.split().str.len()
    return {
        "examples": int(len(data)),
        "groups": int(data["group"].nunique()),
        "per_category": {k: int(v) for k, v in data["category"].value_counts().items()},
        "average_words": round(float(words.mean()), 2),
    }
