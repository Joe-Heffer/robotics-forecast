# Causal model (draft)

This is a design for discussion. None of it is implemented.

```mermaid
flowchart LR
    A[AI progress: compute, algorithms] --> C[Capability: interventions per hour]
    D[Deployment data] --> C
    C --> E[Cost per useful hour]
    P[Production cost] --> E
    W[Wages, shifts, supervision] --> E
    E --> M[Demand]
    M --> O[Units produced]
    S[Supply: factories, components] --> O
    K[Capital] --> S
    K --> A
    R[Policy: trade, safety] --> M
    R --> S
    O --> D
    O --> P
    O --> K
```

Units produced each year are the lower of demand and supply, by region.

## Definitions

| Variable | Definition | Unit | Evidence today |
|---|---|---|---|
| Capability | Human interventions per robot hour, by task type | per hour | Poor; rarely published |
| Cost per useful hour | (Weekly robot cost + supervision + integration) / (hours used × relative speed × uptime) | US$ per human-equivalent hour | One published estimate for a rented robot |
| Demand | Tasks where the robot pays back within the buyer's limit, reduced by adoption delay | robots per year | Needs task and wage data |
| Supply | Lowest of factory capacity and each component ceiling | robots per year | Epoch AI estimates |
| Production cost | Falls with cumulative output (Wright's law), as a distribution | US$ per robot | Short history |

## Feedback loops

1. **Data:** more robots deployed gives more data, which improves capability and raises demand.
2. **Cost:** more output lowers cost, which raises demand.
3. **Capital:** growth attracts funding, which expands supply. This can reverse in a slump.

## Rival models

* The trend-line baseline in `src/robotics_forecast/baseline.py`.
* The causal model without the data loop.
* The full causal model.

If the causal model cannot beat the trend line in backtests, use the trend line.

## Open questions

* Can capability be estimated from published success rates, given the differences between tests?
* How should specialised robots compete with general ones for the same tasks?
* Which regional figures exist for China, the US and Europe on a common definition?

## Roadmap

1. Agree this diagram and the definitions.
2. Source the dataset, including component supply, regional figures and wages.
3. Implement unit economics, then supply, demand and capability.
4. Backtest on industrial robots, solar, batteries and drones. Run sensitivity analysis.
5. Write scenarios and ask for outside criticism.
