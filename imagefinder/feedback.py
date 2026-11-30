from __future__ import annotations

"""Retour utilisateur (👍/👎) sur les images et ajustement du poids des sources.

Les deltas sont enregistres dans un petit fichier JSON a cote du programme.
Le score de pertinence ajoute ce delta au poids de base de chaque fournisseur :
les sources dont les images sont souvent gardees remontent, celles qui sont
souvent rejetees descendent.
"""

import json
import os
import threading
from pathlib import Path

from .service import TOOL_ROOT
from .textutil import PROVIDER_WEIGHTS

FILENAME = "provider_weights.json"
MIN_DELTA = -0.30
MAX_DELTA = 0.30
STEP = 0.05
_lock = threading.Lock()


def _path() -> Path:
    base = os.environ.get("IMAGE_FINDER_HOME")
    root = Path(base).expanduser() if base else TOOL_ROOT
    return root / FILENAME


def _read() -> dict[str, float]:
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    deltas: dict[str, float] = {}
    for name, value in data.items():
        try:
            deltas[str(name)] = max(MIN_DELTA, min(MAX_DELTA, float(value)))
        except (TypeError, ValueError):
            continue
    return deltas


def deltas() -> dict[str, float]:
    with _lock:
        return _read()


def weights() -> dict[str, float]:
    """Poids effectifs par fournisseur (base + delta utilisateur)."""
    effective = dict(PROVIDER_WEIGHTS)
    for name, delta in deltas().items():
        base = effective.get(name, 0.5)
        effective[name] = max(0.05, min(1.0, base + delta))
    return effective


def record(provider: str, verdict: str) -> dict:
    """Enregistre un avis et renvoie les poids mis a jour."""
    name = str(provider or "").strip()
    if not name:
        raise ValueError("fournisseur manquant")
    action = str(verdict or "").strip().lower()
    if action not in {"up", "down"}:
        raise ValueError("verdict invalide (up ou down)")
    with _lock:
        current = _read()
        delta = current.get(name, 0.0)
        delta = delta + STEP if action == "up" else delta - STEP
        current[name] = round(max(MIN_DELTA, min(MAX_DELTA, delta)), 3)
        path = _path()
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                json.dumps(current, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        except OSError:
            pass
        effective = dict(PROVIDER_WEIGHTS)
        for key, value in current.items():
            base = effective.get(key, 0.5)
            effective[key] = max(0.05, min(1.0, base + value))
        return {"provider": name, "delta": current[name], "weights": effective}


def reset() -> dict:
    with _lock:
        path = _path()
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass
    return {"weights": dict(PROVIDER_WEIGHTS)}
