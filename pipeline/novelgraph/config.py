"""Pipeline configuration (config.yaml) with simple dotted overrides."""

from __future__ import annotations

import copy
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

CONFIG_YAML = Path(__file__).with_name("config.yaml")


@lru_cache(maxsize=1)
def _base() -> dict[str, Any]:
    return yaml.safe_load(CONFIG_YAML.read_text(encoding="utf-8"))


def load(overrides: dict[str, Any] | None = None) -> dict[str, Any]:
    """Return the config; ``overrides`` maps dotted keys (``"coref.backend"``) to values."""
    cfg = copy.deepcopy(_base())
    for key, value in (overrides or {}).items():
        node = cfg
        *parents, leaf = key.split(".")
        for p in parents:
            node = node.setdefault(p, {})
        node[leaf] = value
    return cfg
