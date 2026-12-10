# Risk calibration guide

`cutproof --metric risk` treats every attack path as an expected loss:

```
risk(path) = probability(path) * impact(target)
```

The solver then chooses between paying a control and accepting the expected loss.
The result is only as good as the numbers you feed it.

## Where the numbers come from

- **start_probability**: how likely it is that an attacker reaches the start node.
  - Use authentication logs, phishing click rates, or incident reports.
  - If you do not have data, use 0.1 for internet-facing accounts and 0.01 for internal ones.
- **edge_probabilities**: how likely each edge is to be traversed.
  - Use access logs, ticket data, or a rough estimate per edge type.
  - Default is 1.0 (certain). That is almost always too high.
- **impact**: cost of the target being reached.
  - Use business impact, data value, or regulatory fines.

## Sensitivity

A 10% error in probabilities can change the chosen cut by up to 25%.
A 25% error can flip the decision between "buy the control" and "accept the risk".
Run `cutproof solve --metric risk` with `start_probability` scaled by 0.9 and 1.1
and compare the total cost. If the answer changes, your data is not good enough.

## Warning

When the result depends on numbers you estimated, the report says so.
Do not treat a risk-mode result as a hard number unless the inputs are calibrated.
