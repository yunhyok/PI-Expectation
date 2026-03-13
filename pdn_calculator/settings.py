"""JSON settings load/save, material folder management."""

import json
from pathlib import Path

from PySide6.QtCore import QStandardPaths

_DEFAULTS = {
    "material_folder": "",
    "last_project_files": [],
    "default_mlo_via": {
        "pad": 0.15, "antipad": 0.25, "hole": 0.08,
        "clearance": 0.05, "shield_top": True, "shield_bottom": False,
    },
    "default_pcb_via": {
        "pad": 0.40, "antipad": 0.65, "hole": 0.20,
        "clearance": 0.10, "shield_top": True, "shield_bottom": True,
    },
    "default_mlo_substrate": {"shape": "circle", "diameter": 35.0},
    "default_pcb_substrate": {"shape": "circle", "diameter": 45.0},
    "default_freq": {"start_hz": 1e6, "stop_hz": 1e9, "n_points": 201},
    "cap_model_folder": "",
    "window_geometry": [100, 100, 1400, 900],
}


def _settings_path() -> Path:
    app_data = QStandardPaths.writableLocation(QStandardPaths.AppDataLocation)
    p = Path(app_data) / "PDNCalculator"
    p.mkdir(parents=True, exist_ok=True)
    return p / "settings.json"


def load_settings() -> dict:
    path = _settings_path()
    settings = dict(_DEFAULTS)
    if path.exists():
        try:
            with open(path, 'r') as f:
                saved = json.load(f)
            _deep_update(settings, saved)
        except Exception:
            pass
    return settings


def save_settings(settings: dict) -> None:
    path = _settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'w') as f:
        json.dump(settings, f, indent=2)


def _deep_update(base: dict, override: dict) -> None:
    for k, v in override.items():
        if k in base and isinstance(base[k], dict) and isinstance(v, dict):
            _deep_update(base[k], v)
        else:
            base[k] = v
