"""Which model supplies each published output. docs/decision-record.md gives reasons.

Change a model here only together with that record.
"""

from dataclasses import dataclass

from . import rivals
from .rivals import FULL, NO_CHANGE, SUPPLY, TREND

HUMANOIDS, INDUSTRIAL = "humanoid shipments", "industrial installations"
ROBOT_COST, OPERATIONS = "humanoid production cost", "capability, cost of use and V1"

# What the decision rule picks at each horizon, on past series of the same type.
# A test compares this with the backtests, so the record cannot go stale unseen.
RULE = {
    "volume": {1: SUPPLY, 3: SUPPLY, 5: NO_CHANGE, 8: SUPPLY},
    "cost": {1: TREND, 3: TREND, 5: SUPPLY, 8: SUPPLY},
}
# No past series resembles the last output, so the rule says nothing about it.
SERIES_TYPE = {HUMANOIDS: "volume", INDUSTRIAL: "volume", ROBOT_COST: "cost"}

DEFAULT = {
    HUMANOIDS: SUPPLY,
    INDUSTRIAL: TREND,
    ROBOT_COST: SUPPLY,
    OPERATIONS: FULL,
}
REASONS = {
    HUMANOIDS: "Follows the rule, except at 5 years. One model covers every year, so "
    "that the path does not jump",
    INDUSTRIAL: "Cost and supply copies the trend line here, so the "
    "simpler model stays",
    ROBOT_COST: "No trend line exists for this output",
    OPERATIONS: "Only the full model produces these. Untested, so for illustration",
}


@dataclass(frozen=True)
class Choice:
    output: str
    horizon: int
    rule: str | None
    model: str

    @property
    def follows_rule(self) -> bool | None:
        return None if self.rule is None else self.rule == self.model


def record() -> list[Choice]:
    """The default for every output and horizon, beside what the rule picks."""
    return [
        Choice(
            output,
            horizon,
            RULE[SERIES_TYPE[output]][horizon] if output in SERIES_TYPE else None,
            model,
        )
        for output, model in DEFAULT.items()
        for horizon in rivals.HORIZONS
    ]
