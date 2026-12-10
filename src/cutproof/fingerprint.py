"""Stable fingerprints for cut instances and plans.

A plan is only a certificate for the graph, control catalog and scope it was
built from. The fingerprint covers everything that can change the optimum:
edges, control costs, dependencies, risk inputs, scope and caps.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from .controls import ControlIndex
from .feed import RiskModel
from .graph import Graph
from .models import Control

_SCOPE_KEYS = (
    "starts",
    "targets",
    "max_paths",
    "max_depth",
    "exclude",
    "require",
    "metric",
)


def instance_fingerprint(
    graph: Graph,
    index: ControlIndex,
    controls: tuple[Control, ...],
    settings: dict,
    *,
    risk: RiskModel | None = None,
    metric: str = "cost",
) -> str:
    scope = {key: settings.get(key) for key in _SCOPE_KEYS}
    payload: dict[str, Any] = {
        "edges": sorted(graph.edges),
        "controls": {
            control.id: {
                "cost": control.cost,
                "removes": list(index.by_control.get(control.id, ())),
                "requires": list(control.requires),
            }
            for control in sorted(controls, key=lambda item: item.id)
        },
        "scope": scope,
        "metric": metric,
    }
    if metric == "risk" and risk is not None:
        payload["risk"] = {
            "start_probability": {
                key: str(value) for key, value in sorted(risk.start_probability.items())
            },
            "edge_probability": {
                key: str(value) for key, value in sorted(risk.edge_probability.items())
            },
            "impact": {key: str(value) for key, value in sorted(risk.impact.items())},
        }
    return document_hash(payload)


def document_hash(data: dict[str, Any], *, exclude: str | None = None) -> str:
    """SHA-256 of a canonical JSON object, optionally skipping one key."""
    payload = {key: value for key, value in data.items() if key != exclude}
    encoded = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
