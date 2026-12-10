from __future__ import annotations

from cutproof.graph import build_graph


def test_example_graph_shape(example_feed):
    graph = build_graph(example_feed)
    assert len(graph.edges) == 26
    assert "member_of:u-admin->g-domain-admins" in graph.edges
    assert "nested_group:g-helpdesk->g-users" in graph.edges
    assert "can_reach_host:u-maria->h-admin01" in graph.edges
    assert "local_admin_on:u-juan->h-file01" in graph.edges
    assert "can_access_share:g-users->s-projects" in graph.edges
    assert "admin_access_share:u-maria->s-backups" in graph.edges


def test_derived_share_edge_keeps_provenance(example_feed):
    graph = build_graph(example_feed)
    edge = graph.edges["admin_access_share:u-maria->s-finance"]
    assert edge.provenance == frozenset({"local_admin_on:u-maria->h-file01"})
    assert edge.detail["via"] == "local_admin"


def test_adjacency_is_sorted(example_feed):
    graph = build_graph(example_feed)
    for edge_ids in graph.out_adj.values():
        keys = [
            (graph.edges[edge_id].type, graph.edges[edge_id].dst, edge_id)
            for edge_id in edge_ids
        ]
        assert keys == sorted(keys)


def test_paths_from_helper(example_feed):
    graph = build_graph(example_feed)
    paths = graph.paths_from("u-juan", {"s-finance", "s-backups"}, max_depth=6)
    assert len(paths) == 2
    assert all(path.nodes[0] == "u-juan" for path in paths)
