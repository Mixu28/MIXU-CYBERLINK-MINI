import logging
import json
import os
import locale
from pathlib import Path

from core.paths import APP_ROOT as BASE
LOCALES = BASE / "locales"

from core.paths import SETTINGS_FILE as CONFIG

SUPPORTED = ("de", "en", "pl")


class LanguageEngine:

    def __init__(self):

        self.catalogs = {}
        self.callbacks = []

        for code in SUPPORTED:
            path = LOCALES / f"{code}.json"

            self.catalogs[code] = json.loads(
                path.read_text(encoding="utf-8")
            )

        self.current = self.load_language()

    def load_language(self):

        try:
            settings = json.loads(
                CONFIG.read_text(encoding="utf-8")
            )

            code = settings.get("language")

            if code in SUPPORTED:
                return code

        except (OSError, ValueError, AttributeError):
            pass

        system = locale.getlocale()[0] or ""

        code = system.split("_")[0].lower()

        return code if code in SUPPORTED else "en"

    def save_language(self, code):

        CONFIG.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        settings = {}

        if CONFIG.exists():
            settings = json.loads(
                CONFIG.read_text(encoding="utf-8")
            )

            if not isinstance(settings, dict):
                raise ValueError("Invalid settings format")

        settings["language"] = code

        temporary = CONFIG.with_suffix(".tmp")

        temporary.write_text(
            json.dumps(settings, indent=4) + "\n",
            encoding="utf-8"
        )

        temporary.replace(CONFIG)

    def set_language(self, code, persist=True):

        if code not in SUPPORTED:
            raise ValueError("Unsupported language")

        if persist:
            self.save_language(code)

        self.current = code

        for callback in tuple(self.callbacks):

            try:
                callback()

            except Exception:
                logging.getLogger(__name__).exception(
                    "Language callback failed"
                )

    def translate(self, key, **values):

        text = self.catalogs[self.current].get(
            key,
            self.catalogs["en"].get(key, key)
        )

        return text.format(**values) if values else text

    def subscribe(self, callback):

        if callback not in self.callbacks:
            self.callbacks.append(callback)

    def unsubscribe(self, callback):

        if callback in self.callbacks:
            self.callbacks.remove(callback)


language = LanguageEngine()


def tr(key, **values):
    return language.translate(key, **values)
