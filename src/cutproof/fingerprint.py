"""Stable fingerprint of the exact cut instance.

A plan is only a certificate for the graph, control catalog and scope it was
built from. The fingerprint covers everything that can change the optimum:
edges, control costs and removals, scope, and path caps.
"""

from __future__ import annotations

import hashlib
import json

from .controls import ControlIndex
from .graph import Graph
from .models import Control

_SCOPE_KEYS = ("starts", "targets", "max_paths", "max_depth", "exclude", "require")


def instance_fingerprint(
    graph: Graph,
    index: ControlIndex,
    controls: tuple[Control, ...],
    settings: dict,
) -> str:
    scope = {key: settings.get(key) for key in _SCOPE_KEYS}
    payload = {
        "edges": sorted(graph.edges),
        "controls": {
            control.id: {
                "cost": control.cost,
                "removes": list(index.by_control.get(control.id, ())),
            }
            for control in sorted(controls, key=lambda item: item.id)
        },
        "scope": scope,
    }
    encoded = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
