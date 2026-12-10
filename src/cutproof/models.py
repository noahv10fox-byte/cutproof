"""Core data types for cutproof."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Edge:
    """One directed relationship asserted by the posture feed."""

    id: str
    type: str
    src: str
    dst: str
    detail: dict[str, Any] = field(default_factory=dict)
    provenance: frozenset[str] = frozenset()

    @property
    def label(self) -> str:
        return self.id


@dataclass(frozen=True)
class Path:
    """A simple path: no repeated nodes, at least one edge."""

    nodes: tuple[str, ...]
    edges: tuple[str, ...]

    @property
    def length(self) -> int:
        return len(self.edges)


@dataclass
class Control:
    """A remediation unit. Selecting it removes the edges it expands to."""

    id: str
    type: str
    cost: int
    params: dict[str, str]
    note: str = ""
    enabled: bool = True
