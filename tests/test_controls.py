from __future__ import annotations

from cutproof.controls import build_control_index, expand_control
from cutproof.graph import build_graph
from cutproof.models import Control


def _index(example_feed):
    graph = build_graph(example_feed)
    controls = tuple(control for control in example_feed.controls if control.enabled)
    return graph, controls, build_control_index(graph, controls)


def test_laps_removes_admin_paths(example_feed):
    graph, controls, index = _index(example_feed)
    laps = next(control for control in controls if control.id == "c-laps-file01")
    removes = set(expand_control(laps, graph))
    assert "local_admin_on:u-juan->h-file01" in removes
    assert "local_admin_on:u-maria->h-file01" in removes
    assert "admin_access_share:u-juan->s-finance" in removes
    assert "admin_access_share:u-maria->s-backups" in removes
    assert "admin_access_share:u-juan->s-finance" in index.by_control[laps.id]
    assert laps.id in index.by_edge["admin_access_share:u-juan->s-finance"]


def test_segment_host_blocks_reach_and_local_admin(example_feed):
    graph, controls, _ = _index(example_feed)
    segment = next(control for control in controls if control.id == "c-segment-file01")
    removes = expand_control(segment, graph)
    assert len(removes) == 11
    assert "can_reach_host:u-svc-backup->h-file01" in removes
    assert "local_admin_on:u-juan->h-file01" in removes
    assert "admin_access_share:u-maria->s-finance" in removes


def test_disable_account_removes_all_outgoing(example_feed):
    _graph, _, index = _index(example_feed)
    removes = index.by_control["c-disable-maria"]
    assert len(removes) == 10
    assert "member_of:u-maria->g-server-admins" in removes
    assert "can_access_share:u-maria->s-finance" in removes
    assert "admin_access_share:u-maria->s-projects" in removes


def test_share_acl_control_is_one_edge(example_feed):
    _graph, _, index = _index(example_feed)
    assert index.by_control["c-remove-share-maria-finance"] == (
        "can_access_share:u-maria->s-finance",
    )


def test_nested_group_control(example_feed):
    _graph, _, index = _index(example_feed)
    assert index.by_control["c-remove-helpdesk-nesting"] == ("nested_group:g-helpdesk->g-users",)


def test_control_with_no_matching_edge(example_feed):
    graph = build_graph(example_feed)
    control = Control(
        id="no-effect",
        type="remove_reach",
        cost=1,
        params={"account": "u-juan", "host": "h-dc01"},
    )
    assert expand_control(control, graph) == ()


def test_disabled_control_removes_nothing(example_feed):
    graph = build_graph(example_feed)
    control = Control(
        id="off",
        type="rotate_local_admin",
        cost=1,
        params={"host": "h-file01"},
        enabled=False,
    )
    assert expand_control(control, graph) == ()


def test_invalid_control_unknown_node(example_feed):
    from cutproof.controls import invalid_controls
    from cutproof.graph import build_graph
    from cutproof.models import Control

    graph = build_graph(example_feed)
    control = Control(
        id="bad-node",
        type="remove_reach",
        cost=1,
        params={"account": "u-juan", "host": "h-does-not-exist"},
    )
    assert invalid_controls(graph, (control,)) == ["bad-node"]


def test_invalid_control_negative_cost(example_feed):
    from cutproof.controls import invalid_controls
    from cutproof.graph import build_graph
    from cutproof.models import Control

    graph = build_graph(example_feed)
    control = Control(
        id="neg",
        type="remove_reach",
        cost=-1,
        params={"account": "u-juan", "host": "h-file01"},
    )
    assert invalid_controls(graph, (control,)) == ["neg"]


def test_invalid_controls_empty_inventory(example_feed):
    from cutproof.controls import invalid_controls
    from cutproof.graph import build_graph

    graph = build_graph(example_feed)
    assert invalid_controls(graph, ()) == []


def test_invalid_control_node_without_edges(example_feed):
    from cutproof.controls import invalid_controls
    from cutproof.graph import build_graph
    from cutproof.models import Control

    graph = build_graph(example_feed)
    # a valid node but no matching edge -> not invalid (only useless)
    control = Control(
        id="noedge",
        type="remove_reach",
        cost=1,
        params={"account": "u-juan", "host": "h-dc01"},
    )
    assert invalid_controls(graph, (control,)) == []
