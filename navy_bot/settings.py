"""Impostazioni caricate da settings.json, condivise tra bot e dashboard."""

from __future__ import annotations

import copy
import json
import logging
from pathlib import Path
from typing import Any

LOG = logging.getLogger("navy.settings")
SETTINGS_PATH = Path(__file__).resolve().parents[2] / "settings.json"
ROLES_CACHE_PATH = Path(__file__).resolve().parents[2] / "data" / "roles.json"

DEFAULT_SETTINGS: dict[str, Any] = {
    "channels": {
        "welcome": 1584595177165819934,
        "verify": 1584602868248485908,
        "boost": 1584601586582163627,
        "levels": 1584595939790688288,
        "applications_panel": 1584628677583577190,
        "applications_review": 1584628785699880980,
    },
    "roles": {
        "verified": 1584244912503787721,
        "tag": 1584261273439445012,
    },
    "welcome": {
        "message": "Benvenuto, {user}!",
        "emoji": "⚓",
        "image": True,
    },
    "verify": {
        "title": "⚓ Verifica il tuo account",
        "message": "Reagisci con ⚓ per verificarti e sbloccare il resto di Navy.",
        "emoji": "⚓",
    },
    "boost": {
        "message": "⚓ Grazie per il boost, {user}! 💙",
        "emoji": "❤️",
    },
    "levels": {
        "xp_per_message": 25,
        "cooldown": 20,
        "bonus_multiplier": 10,
        "max_xp": 100000,
        "growth": 1.05,
    },
    "tickets": {
        "channel_name": "🎫・tickets",
        "category_name": "Tickets",
        "log_channel_name": "🎫・ticket-logs",
        "panel_title": "⚓ Assistenza Navy",
        "panel_message": "Hai bisogno di aiuto? Apri un ticket con il pulsante qui sotto: lo staff ti risponderà appena possibile.",
        "button_label": "Apri ticket",
        "close_label": "Chiudi ticket",
        "color": "#172C53",
        "support_role_ids": [
            1584243538630279309, 1584243798228209754, 1584243915962322984,
            1584243978268581909, 1584244209127399465, 1584244262332268615,
            1584244307047612537, 1584244356083093645, 1584244398701412514,
            1584244429798113371,
        ],
    },
    "applications": {
        "questions": [
            "Ti piace il colore navy? (Sì, lo adoro / Va bene / Non proprio — e perché?)",
            "Perché vuoi diventare membro dello staff di Navy?",
            "Da quanto tempo sei nel server e cosa ti ha fatto restare?",
            "Hai esperienza come moderatore o nello staff, se sì quale?",
            "Un membro continua a infrangere le regole dopo diversi avvisi. Cosa fai?",
            "Due membri iniziano una discussione accesa in un canale pubblico. Qual è il tuo primo passo?",
            "Come resti imparziale quando a sbagliare è un tuo amico?",
            "Cosa significa «rispetto» per te in una community online?",
            "Come gestiresti spam, un raid o l'abuso dei ruoli ping?",
            "Vedi un altro membro dello staff commettere un errore in pubblico. Cosa fai?",
            "Quanto tempo puoi dedicare realisticamente al server ogni settimana?",
            "Ti senti a tuo agio nell'usare ticket, log e comandi del bot per gestire le segnalazioni?",
            "Qual è una cosa che miglioreresti di Navy?",
            "Ti impegni a mantenere riservate le conversazioni e i log dello staff?",
        ],
    },
    "commands": {
        "sondaggio": {"enabled": True, "admin_only": False, "role_ids": [
            1584243538630279309, 1584243798228209754, 1584243915962322984,
            1584243978268581909, 1584244209127399465, 1584244262332268615,
            1584244307047612537, 1584244356083093645, 1584244398701412514,
        ]},
        "giveaway": {"enabled": True, "admin_only": False, "role_ids": [
            1584243538630279309, 1584243798228209754, 1584243915962322984,
            1584243978268581909, 1584244209127399465, 1584244262332268615,
            1584244307047612537, 1584244356083093645, 1584244398701412514,
        ]},
        "gara-livelli": {"enabled": True, "admin_only": False, "role_ids": [
            1584243538630279309, 1584243798228209754, 1584243915962322984,
            1584243978268581909, 1584244209127399465, 1584244262332268615,
            1584244307047612537, 1584244356083093645, 1584244398701412514,
        ]},
        "pulisci": {"enabled": True, "admin_only": True, "role_ids": []},
        "classifica": {"enabled": True, "admin_only": False, "role_ids": []},
        "livello": {"enabled": True, "admin_only": False, "role_ids": []},
        "ticket": {"enabled": True, "admin_only": False, "role_ids": []},
    },
}

_cache: dict[str, Any] = copy.deepcopy(DEFAULT_SETTINGS)
_mtime: float = 0.0
_version: int = 0


def _merge(base: dict, override: dict) -> dict:
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def load() -> dict[str, Any]:
    """Ricarica le impostazioni se il file è cambiato."""
    global _cache, _mtime
    try:
        mtime = SETTINGS_PATH.stat().st_mtime
        if mtime == _mtime:
            return _cache
        data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            _cache = _merge(DEFAULT_SETTINGS, data)
            _mtime = mtime
            _version += 1
            LOG.info("[IMPOSTAZIONI] Ricaricate %s (v%s)", SETTINGS_PATH.name, _version)
        return _cache
    except FileNotFoundError:
        return _cache
    except (OSError, ValueError):
        LOG.exception("[IMPOSTAZIONI] Impossibile leggere settings.json; mantengo i valori in cache")
        return _cache


def save(data: dict[str, Any]) -> dict[str, Any]:
    """Valida e salva le impostazioni dalla dashboard."""
    global _cache, _mtime
    merged = _merge(DEFAULT_SETTINGS, data)
    SETTINGS_PATH.write_text(
        json.dumps(merged, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    _cache = merged
    _mtime = SETTINGS_PATH.stat().st_mtime
    _version += 1
    LOG.info("[IMPOSTAZIONI] Salvate %s (v%s)", SETTINGS_PATH.name, _version)
    return merged


def version() -> int:
    return _version


def get(path: str, default: Any = None) -> Any:
    """Dotted-path lookup in the current settings."""
    node: Any = load()
    for part in path.split("."):
        if not isinstance(node, dict) or part not in node:
            return default
        node = node[part]
    return node


def save_roles_cache(roles: list[dict]) -> None:
    """Salva nome/id/colore dei ruoli per il selettore della dashboard."""
    try:
        ROLES_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        ROLES_CACHE_PATH.write_text(
            json.dumps(roles, indent=2, ensure_ascii=False), encoding="utf-8"
        )
    except OSError:
        LOG.exception("[IMPOSTAZIONI] Impossibile salvare la cache dei ruoli")


# Initialize on import
load()
