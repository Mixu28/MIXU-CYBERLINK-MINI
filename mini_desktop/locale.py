"""Shared, UI-independent translation catalog."""

import json
from pathlib import Path

SUPPORTED = ("de", "en", "pl")
REGIONS = {"de": "de_DE", "en": "en_GB", "pl": "pl_PL"}


def load_catalog(path):
    with path.open(encoding="utf-8") as file:
        catalog = json.load(file)
    if not isinstance(catalog, dict) or not catalog:
        raise ValueError(f"Empty or invalid translation catalog: {path}")
    for key, translations in catalog.items():
        if (not isinstance(translations, dict) or set(translations) != set(SUPPORTED)
                or any(not isinstance(value, str) or not value.strip() for value in translations.values())):
            raise ValueError(f"Missing or invalid translation: {key}")
    return catalog


CATALOG = load_catalog(Path(__file__).with_name("translations.json"))


def language_code(value):
    return value if value in SUPPORTED else "de"


def tr(language, key):
    return CATALOG[key][language]


def status_text(language, value):
    """Translate known status codes and preserve raw technical values."""
    if value is None:
        return tr(language, "unknown")
    key = str(value).lower()
    return tr(language, key) if key in CATALOG else str(value)
