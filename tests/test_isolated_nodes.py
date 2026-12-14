from cutproof.graph import build_graph, isolated_nodes
from cutproof.models import Control


def test_empty_inventory() -> None:
    from cutproof.feed import Feed

    feed = Feed(path="<memory>", data={})
    feed.node_kinds = {}
    graph = build_graph(feed)
    assert isolated_nodes(graph) == []


def test_node_without_edges(example_feed) -> None:
    # Build a graph from the example feed and add an isolated node kind manually.
    graph = build_graph(example_feed)
    graph.feed.node_kinds["orphan-node"] = "host"
    assert "orphan-node" in isolated_nodes(graph)


def test_control_on_missing_node_still_invalid(example_feed) -> None:
    from cutproof.controls import invalid_controls

    graph = build_graph(example_feed)
    control = Control(
        id="bad-node",
        type="remove_reach",
        cost=1,
        params={"account": "u-juan", "host": "h-does-not-exist"},
    )
    assert invalid_controls(graph, (control,)) == ["bad-node"]
    assert "u-juan" not in isolated_nodes(graph)


def test_negative_cost_still_invalid(example_feed) -> None:
    from cutproof.controls import invalid_controls

    graph = build_graph(example_feed)
    control = Control(
        id="neg",
        type="remove_reach",
        cost=-1,
        params={"account": "u-juan", "host": "h-file01"},
    )
    assert invalid_controls(graph, (control,)) == ["neg"]


def test_analyze_payload_includes_isolated_nodes(tmp_path, capsys) -> None:
    import json

    from cutproof.cli import main

    feed = {
        "accounts": [{"id": "a1"}],
        "hosts": [{"id": "h1"}, {"id": "orphan"}],
        "shares": [{"id": "s1", "path": "//h1/s1", "host": "h1", "sensitive": True}],
        "controls": [],
    }
    path = tmp_path / "feed.json"
    path.write_text(json.dumps(feed), encoding="utf-8")
    code = main(["analyze", str(path), "--json"])
    out = capsys.readouterr().out
    assert code == 0
    payload = json.loads(out)
    assert "orphan" in payload["isolated_nodes"]
    assert payload["isolated_nodes"] == payload["orphan_nodes"] == payload["unused_nodes"]
