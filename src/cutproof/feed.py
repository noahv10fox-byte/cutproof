"""Load, validate and normalise a cutproof feed."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .controls import CONTROL_TYPES
from .models import Control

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


class FeedError(ValueError):
    """The feed cannot be used as written."""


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


def load_feed(path: str | Path) -> Feed:
    p = Path(path)
    try:
        size = p.stat().st_size
    except OSError as exc:
        raise FeedError(f"[FEED_IO] cannot read {p}: {exc}") from exc
    if size > MAX_FEED_BYTES:
        raise FeedError(f"[FEED_SIZE] {p} is {size} bytes; the limit is {MAX_FEED_BYTES}")
    try:
        text = p.read_text(encoding="utf-8")
    except OSError as exc:  # pragma: no cover - stat already succeeded
        raise FeedError(f"[FEED_IO] cannot read {p}: {exc}") from exc
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise FeedError(f"[FEED_JSON] {p}: {exc}") from exc
    return parse_feed(data, str(p))


def parse_feed(data: Any, path: str = "<memory>") -> Feed:
    if not isinstance(data, dict):
        raise FeedError("[FEED_ROOT] the top-level JSON value must be an object")

    feed = Feed(path=path, data=data)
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
                raise FeedError(
                    f"[FEED_DUPLICATE] id {entity_id!r} is declared more than once"
                )
            kinds[entity_id] = kind

    for index, group in enumerate(feed.groups):
        members = _string_list(group, "members", f"groups[{index}]")
        for member in members:
            _require_kind(kinds, member, ("account", "group"), f"groups[{index}].members")

    for index, host in enumerate(feed.hosts):
        for field_name in ("reachable_accounts", "local_admin_accounts"):
            values = _string_list(host, field_name, f"hosts[{index}]")
            for account in values:
                _require_kind(
                    kinds, account, ("account",), f"hosts[{index}].{field_name}"
                )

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
                _require_kind(
                    kinds, principal, allowed, f"shares[{index}].{field_name}"
                )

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
            raise FeedError(
                f"[FEED_DUPLICATE] control id {control.id!r} collides with a node id"
            )
        control_ids.add(control.id)
        feed.controls.append(control)

    for key, attr in (("starts", "starts"), ("targets", "targets")):
        values = data.get(key, [])
        if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
            raise FeedError(f"[FEED_SHAPE] {key} must be a list of node ids")
        for value in values:
            _require_kind(kinds, value, ALL_KINDS, key)
        setattr(feed, attr, list(dict.fromkeys(values)))

    return feed


def _string_list(obj: dict[str, Any], field_name: str, where: str) -> list[str]:
    values = obj.get(field_name, [])
    if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
        raise FeedError(f"[FEED_SHAPE] {where}.{field_name} must be a list of node ids")
    return values


def _require_kind(
    kinds: dict[str, str], value: Any, allowed: tuple[str, ...], where: str
) -> None:
    if not isinstance(value, str) or value not in kinds:
        raise FeedError(f"[FEED_DANGLING] {where}: unknown id {value!r}")
    if kinds[value] not in allowed:
        wanted = " or ".join(allowed)
        raise FeedError(
            f"[FEED_KIND] {where}: {value!r} is a {kinds[value]}, expected {wanted}"
        )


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

    params: dict[str, str] = {}
    for name, allowed in CONTROL_TYPES[control_type]:
        value = raw.get(name)
        if not isinstance(value, str) or not value:
            raise FeedError(
                f"[FEED_CONTROL] {where}.{name} is required for type {control_type}"
            )
        _require_kind(kinds, value, allowed, f"{where}.{name}")
        params[name] = value

    return Control(
        id=control_id,
        type=control_type,
        cost=cost,
        params=params,
        note=note,
        enabled=enabled,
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
