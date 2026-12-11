"""Load, validate and normalise a cutproof feed."""

from __future__ import annotations

import hashlib
import json
import math
import os
import stat
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path as FilePath
from typing import Any

from .controls import CONTROL_TYPES
from .models import Control, Path

MAX_FEED_BYTES = 16 * 1024 * 1024
MAX_ENTITIES = 250_000
MAX_CONTROLS = 500

SECTIONS = {
    "accounts": "account",
    "hosts": "host",
    "groups": "group",
    "shares": "share",
}
ALL_KINDS = ("account", "host", "group", "share")
EDGE_TYPES = (
    "member_of",
    "nested_group",
    "can_reach_host",
    "local_admin_on",
    "can_access_share",
    "admin_access_share",
)


class FeedError(ValueError):
    """The feed cannot be used as written."""


@dataclass(frozen=True)
class RiskModel:
    """Exact rational inputs for expected path risk.

    ``path_risk(p) = start_probability[p.nodes[0]] * product(edge_probability)
    * impact[p.nodes[-1]]``. A missing edge-type probability means 1.0.
    """

    start_probability: dict[str, Fraction]
    edge_probability: dict[str, Fraction]
    impact: dict[str, Fraction]

    def path_risk(self, path: Path) -> Fraction:
        try:
            probability = self.start_probability[path.nodes[0]]
        except KeyError as exc:  # pragma: no cover
            raise ValueError(f"[RISK_PATH] no start_probability for {path.nodes[0]!r}") from exc
        for edge_id in path.edges:
            edge_type = edge_id.split(":", 1)[0]
            probability *= self.edge_probability.get(edge_type, Fraction(1))
        try:
            impact = self.impact[path.nodes[-1]]
        except KeyError as exc:  # pragma: no cover
            raise ValueError(f"[RISK_PATH] no impact for target {path.nodes[-1]!r}") from exc
        return probability * impact


@dataclass
class Feed:
    path: str
    data: dict[str, Any]
    node_kinds: dict[str, str] = field(default_factory=dict)
    accounts: list[dict[str, Any]] = field(default_factory=list)
    hosts: list[dict[str, Any]] = field(default_factory=list)
    groups: list[dict[str, Any]] = field(default_factory=list)
    shares: list[dict[str, Any]] = field(default_factory=list)
    controls: list[Control] = field(default_factory=list)
    starts: list[str] = field(default_factory=list)
    targets: list[str] = field(default_factory=list)
    risk: RiskModel | None = None
    source_hash: str = ""


def canonical_hash(data: Any) -> str:
    """Stable SHA-256 of a JSON value, used for feed and plan hashes."""
    encoded = json.dumps(
        data,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _no_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise FeedError(f"[FEED_JSON_DUPLICATE] duplicate key {key!r}")
        result[key] = value
    return result


def _reject_constant(value: str) -> Any:
    raise FeedError(f"[FEED_JSON_CONSTANT] {value} is not valid JSON")


def loads_feed(text: str, source: str) -> Any:
    """Parse JSON while rejecting duplicate keys and NaN/Infinity."""
    try:
        return json.loads(
            text,
            object_pairs_hook=_no_duplicate_keys,
            parse_constant=_reject_constant,
        )
    except json.JSONDecodeError as exc:
        raise FeedError(f"[FEED_JSON] {source}: {exc}") from exc


def load_feed(path: str | FilePath) -> Feed:
    p = FilePath(path)
    try:
        st = os.lstat(p)
    except OSError as exc:
        raise FeedError(f"[FEED_IO] cannot read {p}: {exc}") from exc
    if not stat.S_ISREG(st.st_mode):
        raise FeedError(f"[FEED_FILE] {p} is not a regular file (symlinks are rejected)")
    if st.st_size > MAX_FEED_BYTES:
        raise FeedError(f"[FEED_SIZE] {p} is {st.st_size} bytes; the limit is {MAX_FEED_BYTES}")
    try:
        text = p.read_text(encoding="utf-8")
    except OSError as exc:  # pragma: no cover - lstat already succeeded
        raise FeedError(f"[FEED_IO] cannot read {p}: {exc}") from exc
    return parse_feed(loads_feed(text, str(p)), str(p))


def parse_feed(data: Any, path: str = "<memory>") -> Feed:
    if not isinstance(data, dict):
        raise FeedError("[FEED_ROOT] the top-level JSON value must be an object")
    _reject_non_finite(data, "feed")

    feed = Feed(path=path, data=data, source_hash=canonical_hash(data))
    total = 0
    for section in SECTIONS:
        items = data.get(section, [])
        if not isinstance(items, list):
            raise FeedError(f"[FEED_SHAPE] {section} must be a list")
        setattr(feed, section, items)
        total += len(items)
    if total > MAX_ENTITIES:
        raise FeedError(f"[FEED_SIZE] {total} entities; the limit is {MAX_ENTITIES}")

    kinds = feed.node_kinds
    for section, kind in SECTIONS.items():
        for index, item in enumerate(getattr(feed, section)):
            if not isinstance(item, dict):
                raise FeedError(f"[FEED_SHAPE] {section}[{index}] must be an object")
            entity_id = item.get("id")
            if not isinstance(entity_id, str) or not entity_id:
                raise FeedError(f"[FEED_ID] {section}[{index}].id must be a non-empty string")
            if entity_id in kinds:
                raise FeedError(f"[FEED_DUPLICATE] id {entity_id!r} is declared more than once")
            kinds[entity_id] = kind

    for index, group in enumerate(feed.groups):
        members = _string_list(group, "members", f"groups[{index}]")
        for member in members:
            _require_kind(kinds, member, ("account", "group"), f"groups[{index}].members")

    for index, host in enumerate(feed.hosts):
        for field_name in ("reachable_accounts", "local_admin_accounts"):
            values = _string_list(host, field_name, f"hosts[{index}]")
            for account in values:
                _require_kind(kinds, account, ("account",), f"hosts[{index}].{field_name}")

    for index, share in enumerate(feed.shares):
        host_id = share.get("host")
        if not isinstance(host_id, str):
            raise FeedError(f"[FEED_SHAPE] shares[{index}].host must be a node id")
        _require_kind(kinds, host_id, ("host",), f"shares[{index}].host")
        for field_name, allowed in (
            ("allowed_accounts", ("account",)),
            ("allowed_groups", ("group",)),
        ):
            values = _string_list(share, field_name, f"shares[{index}]")
            for principal in values:
                _require_kind(kinds, principal, allowed, f"shares[{index}].{field_name}")

    raw_controls = data.get("controls", [])
    if not isinstance(raw_controls, list):
        raise FeedError("[FEED_SHAPE] controls must be a list")
    if len(raw_controls) > MAX_CONTROLS:
        raise FeedError(f"[FEED_SIZE] {len(raw_controls)} controls; the limit is {MAX_CONTROLS}")

    control_ids: set[str] = set()
    for index, raw in enumerate(raw_controls):
        control = _parse_control(raw, index, kinds)
        if control.id in control_ids:
            raise FeedError(f"[FEED_DUPLICATE] control id {control.id!r} is repeated")
        if control.id in kinds:
            raise FeedError(f"[FEED_DUPLICATE] control id {control.id!r} collides with a node id")
        control_ids.add(control.id)
        feed.controls.append(control)

    for control in feed.controls:
        for dependency in control.requires:
            if dependency not in control_ids:
                raise FeedError(
                    f"[FEED_REQUIRES] control {control.id!r} requires unknown "
                    f"control {dependency!r}"
                )
            if dependency == control.id:
                raise FeedError(f"[FEED_REQUIRES] control {control.id!r} requires itself")

    for key, attr in (("starts", "starts"), ("targets", "targets")):
        values = data.get(key, [])
        if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
            raise FeedError(f"[FEED_SHAPE] {key} must be a list of node ids")
        for value in values:
            _require_kind(kinds, value, ALL_KINDS, key)
        setattr(feed, attr, list(dict.fromkeys(values)))

    feed.risk = _parse_risk(data.get("risk"), kinds)
    return feed


def _reject_non_finite(value: Any, where: str) -> None:
    if isinstance(value, float) and not math.isfinite(value):
        raise FeedError(f"[FEED_JSON_CONSTANT] {where} contains NaN or Infinity")
    if isinstance(value, dict):
        for key, item in value.items():
            _reject_non_finite(item, f"{where}.{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            _reject_non_finite(item, f"{where}[{index}]")


def _fraction(value: Any, where: str, *, maximum: Fraction | None = None) -> Fraction:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise FeedError(f"[FEED_RISK] {where} must be a number")
    if isinstance(value, float) and not math.isfinite(value):
        raise FeedError(f"[FEED_RISK] {where} must be finite")
    if isinstance(value, str) and not value.strip():
        raise FeedError(f"[FEED_RISK] {where} must not be empty")
    try:
        result = Fraction(str(value))
    except (ValueError, ZeroDivisionError) as exc:
        raise FeedError(f"[FEED_RISK] {where} is not a rational number") from exc
    if result < 0:
        raise FeedError(f"[FEED_RISK] {where} must be >= 0")
    if maximum is not None and result > maximum:
        raise FeedError(f"[FEED_RISK] {where} must be <= {maximum}")
    return result


def _risk_map(
    model: dict[str, Any],
    key: str,
    kinds: dict[str, str] | None = None,
    *,
    probability: bool = False,
) -> dict[str, Fraction]:
    raw = model.get(key, {})
    if not isinstance(raw, dict):
        raise FeedError(f"[FEED_RISK] risk.{key} must be an object")
    result: dict[str, Fraction] = {}
    for node, value in raw.items():
        if not isinstance(node, str) or not node:
            raise FeedError(f"[FEED_RISK] risk.{key} keys must be node ids")
        if kinds is not None and node not in kinds:
            raise FeedError(f"[FEED_RISK] risk.{key}: unknown id {node!r}")
        result[node] = _fraction(
            value,
            f"risk.{key}[{node!r}]",
            maximum=Fraction(1) if probability else None,
        )
    return result


def _parse_risk(raw: Any, kinds: dict[str, str]) -> RiskModel | None:
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise FeedError("[FEED_RISK] risk must be an object")
    unknown = set(raw) - {"start_probability", "edge_probability", "impact"}
    if unknown:
        raise FeedError(f"[FEED_RISK] unknown risk key(s): {', '.join(sorted(unknown))}")
    edge_raw = raw.get("edge_probability", {})
    if not isinstance(edge_raw, dict):
        raise FeedError("[FEED_RISK] risk.edge_probability must be an object")
    edge: dict[str, Fraction] = {}
    for edge_type, value in edge_raw.items():
        if edge_type not in EDGE_TYPES:
            raise FeedError(f"[FEED_RISK] unknown edge type {edge_type!r}")
        edge[edge_type] = _fraction(
            value, f"risk.edge_probability[{edge_type!r}]", maximum=Fraction(1)
        )
    return RiskModel(
        start_probability=_risk_map(raw, "start_probability", kinds, probability=True),
        edge_probability=edge,
        impact=_risk_map(raw, "impact", kinds),
    )


def _string_list(obj: dict[str, Any], field_name: str, where: str) -> list[str]:
    values = obj.get(field_name, [])
    if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
        raise FeedError(f"[FEED_SHAPE] {where}.{field_name} must be a list of node ids")
    return values


def _require_kind(kinds: dict[str, str], value: Any, allowed: tuple[str, ...], where: str) -> None:
    if not isinstance(value, str) or value not in kinds:
        raise FeedError(f"[FEED_DANGLING] {where}: unknown id {value!r}")
    if kinds[value] not in allowed:
        wanted = " or ".join(allowed)
        raise FeedError(f"[FEED_KIND] {where}: {value!r} is a {kinds[value]}, expected {wanted}")


def _parse_control(raw: Any, index: int, kinds: dict[str, str]) -> Control:
    where = f"controls[{index}]"
    if not isinstance(raw, dict):
        raise FeedError(f"[FEED_SHAPE] {where} must be an object")
    control_id = raw.get("id")
    if not isinstance(control_id, str) or not control_id:
        raise FeedError(f"[FEED_ID] {where}.id must be a non-empty string")
    control_type = raw.get("type")
    if control_type not in CONTROL_TYPES:
        raise FeedError(f"[FEED_CONTROL] {where}.type: unknown control type {control_type!r}")
    cost = raw.get("cost", 1)
    if isinstance(cost, bool) or not isinstance(cost, int) or cost < 0:
        raise FeedError(f"[FEED_CONTROL] {where}.cost must be a non-negative integer")
    enabled = raw.get("enabled", True)
    if not isinstance(enabled, bool):
        raise FeedError(f"[FEED_CONTROL] {where}.enabled must be true or false")
    note = raw.get("note", "")
    if not isinstance(note, str):
        raise FeedError(f"[FEED_CONTROL] {where}.note must be a string")

    requires_raw = raw.get("requires", [])
    if not isinstance(requires_raw, list) or not all(
        isinstance(value, str) and value for value in requires_raw
    ):
        raise FeedError(f"[FEED_CONTROL] {where}.requires must be a list of control ids")
    requires = tuple(dict.fromkeys(requires_raw))

    params: dict[str, str] = {}
    for name, allowed in CONTROL_TYPES[control_type]:
        value = raw.get(name)
        if not isinstance(value, str) or not value:
            raise FeedError(f"[FEED_CONTROL] {where}.{name} is required for type {control_type}")
        _require_kind(kinds, value, allowed, f"{where}.{name}")
        params[name] = value

    return Control(
        id=control_id,
        type=control_type,
        cost=cost,
        params=params,
        note=note,
        enabled=enabled,
        requires=requires,
    )


def default_starts(feed: Feed) -> list[str]:
    return [account["id"] for account in feed.accounts]


def default_targets(feed: Feed) -> list[str]:
    found: list[str] = []
    for group in feed.groups:
        if group.get("is_high_privilege") or group.get("crown_jewel"):
            found.append(group["id"])
    for share in feed.shares:
        if share.get("sensitive") or share.get("crown_jewel"):
            found.append(share["id"])
    for host in feed.hosts:
        if host.get("crown_jewel"):
            found.append(host["id"])
    return list(dict.fromkeys(found))
