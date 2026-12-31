"""Text cleaning shared by training and prediction, so both see text the same way."""
import re
import unicodedata


def normalise_text(text):
    """"Domino's PIZZA, order #4521" -> "dominos pizza order".

    Digits and symbols are removed: amounts and order numbers say nothing
    about the category. Only English letters are kept.
    """
    text = unicodedata.normalize("NFKC", text).lower()
    text = text.replace("'", "").replace("’", "")
    return " ".join(re.sub(r"[^a-z]+", " ", text).split())
