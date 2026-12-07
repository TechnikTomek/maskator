"""Ustawienia aplikacji (niejawne – bez danych wrażliwych) zapisywane w katalogu danych."""

from __future__ import annotations

import json
import os

from .core.categories import CATEGORIES, DEFAULT_MODES

DEFAULTS = {
    "language": "pl",
    "theme": "system",
    "visible_id": True,
    "default_modes": dict(DEFAULT_MODES),
    "enabled_categories": {c: on for c, (_, _, _, on) in CATEGORIES.items()},
    "auto_delete_days": 0,
    "output_suffix": "_anon",
    "custom_terms": [],
    "custom_regex": [],
    "ai_guard": True,  # pytanie przy uruchomieniu ChatGPT/Claude (Maskator czeka w tle)
}


class Settings:
    def __init__(self, data_dir: str):
        self.path = os.path.join(data_dir, "settings.json")
        self.data = json.loads(json.dumps(DEFAULTS))
        if os.path.exists(self.path):
            try:
                with open(self.path, encoding="utf-8") as fh:
                    stored = json.load(fh)
                for k, v in stored.items():
                    if isinstance(v, dict) and isinstance(self.data.get(k), dict):
                        self.data[k].update(v)
                    else:
                        self.data[k] = v
            except (OSError, json.JSONDecodeError):
                pass

    def update(self, patch: dict) -> dict:
        for k, v in patch.items():
            if k not in DEFAULTS:
                continue
            if isinstance(v, dict) and isinstance(self.data.get(k), dict):
                self.data[k].update(v)
            else:
                self.data[k] = v
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(self.data, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, self.path)
        return self.data
