# Benchmark: synthetic inventories

- Date: 2026-12-12
- Python: 3.10.11
- OS: Windows-10-10.0.26300-SP0
- CPU: Intel64 Family 6 Model 151 Stepping 2, GenuineIntel

Accounts make up most of each inventory. Hosts, shares and controls stay
fixed (250 each, 8 accounts behind every host/share pair), so these runs
measure the parser, the graph and path enumeration, not a growing solver
instance. Every run uses `max_paths=2000`, `max_depth=12` and
`time_limit=10`. Time is wall clock around `solve_feed`; memory is the
`tracemalloc` peak of the same call.

| Nodes | Controls | Paths | Time (s) | Peak memory (MB) | Status | Cost | Scope complete |
|---:|---:|---:|---:|---:|:---:|---:|:---|
| 1,000 | 25 | 200 | 0.03 | 0.6 | optimal | 25 | yes |
| 10,000 | 250 | 2,000 | 1.67 | 6.1 | optimal | 250 | no |
| 50,000 | 250 | 2,000 | 1.74 | 8.8 | optimal | 250 | no |

Between 10k and 50k nodes the time and the memory barely change: the
2000-path cap, the depth limit and the fixed number of controls set the
work, not the node count. To stress the solver, add controls and
paths, not nodes.
