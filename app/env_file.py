"""Read settings from a small text file, without an extra package.

Only names starting with AI_ or SPENDWISE_ are read. Order of priority (highest first):
  1. real environment variables
  2. .spendwise.env in your user folder (recommended: outside OneDrive)
  3. .env in the project folder
"""
import os
from pathlib import Path

PROJECT_FILE = Path(__file__).resolve().parent.parent / ".env"
PREFIXES = ("AI_", "SPENDWISE_")


def read_file(path):
    try:
        text = Path(path).read_text(encoding="utf-8-sig")  # Notepad may add a BOM
    except (OSError, UnicodeError):
        return {}
    values = {}
    for line in text.splitlines():
        name, separator, value = line.strip().partition("=")
        if separator and name.strip().startswith(PREFIXES):
            values[name.strip()] = value.strip().strip("\"'")
    return values


def load_settings():
    values = read_file(PROJECT_FILE)
    values.update(read_file(Path.home() / ".spendwise.env"))
    values.update({k: v for k, v in os.environ.items() if k.startswith(PREFIXES)})
    return values
