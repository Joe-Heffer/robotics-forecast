"""Sort causal-model runs into scenarios, and update them as signposts resolve.

The rules place every run in exactly one scenario, so the probabilities add up to
100%. They are conditional on the causal model and its guessed inputs.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np

from . import analysis, causal, scoring
from .causal import LIMITS, MOBILE, REGIONS, YEARS

Row = dict[str, Any]

RULE_YEAR = 2030
SHIFT_HOURS = 8  # MTBI below this means at least one stop in a shift, on average
PAID_HOURS = 100  # million a year, roughly 25,000 robots at 4,000 hours each
PATH_YEARS = analysis.KEY_YEARS
SIGNPOST_YEAR = 2027
SIGNPOST_FILE = "scenarios/signposts.csv"
RESOLUTION_CONFIDENCE = 0.95  # for signposts settled by the forecast log


@dataclass(frozen=True)
class Scenario:
    slug: str
    name: str
    rule: str
    summary: str
    policymakers: str
    operators: str
    investors: str


SCENARIOS = (
    Scenario(
        "reliability-shortfall",
        "Reliability shortfall",
        f"In {RULE_YEAR}, a humanoid handling totes averages less than {SHIFT_HOURS} "
        "operating hours between interventions.",
        "Robots still need help at least once a shift, so people must watch them. "
        "That supervision cancels much of the labour saving. Shipments keep growing, "
        "because research, entertainment and other uses do not depend on payback. "
        "Shipment totals therefore hide the shortfall.",
        "Do not read shipment totals as evidence of jobs displaced. Fund shared tests "
        "that report interventions and hours, since the shortfall is hard to see "
        "without them.",
        "Keep trials small and record every intervention. Do not plan staffing around "
        "unattended shifts.",
        "Revenue depends on buyers outside factories and warehouses. Ask makers for "
        "paid hours and intervention logs, not units shipped.",
    ),
    Scenario(
        "slow-adoption",
        "Slow adoption",
        "Not the scenario above, and mobile robots do under "
        f"{PAID_HOURS} million paid autonomous hours in {RULE_YEAR}.",
        "Robots work through a shift, but few buyers have taken them up by "
        f"{RULE_YEAR}, even where they would pay back. These runs start with few early "
        "buyers, costly integration, robots that need more watching, or less work "
        "that suits them. Late safety certification is not what sets them apart.",
        "Shared standards for integration and public trials address the causes more "
        "directly than support for robot makers.",
        "Sites that run several shifts have the strongest case, because fixed costs "
        "spread over more hours. Repeatable integration is worth more than a cheaper "
        "robot.",
        "Look at integrators and at evidence of repeat orders. Technical progress "
        "alone does not bring revenue forward here.",
    ),
    Scenario(
        "supply-squeeze",
        "Supply squeeze",
        "Neither of the scenarios above, and a supply limit holds back worldwide "
        f"humanoid output in {RULE_YEAR}.",
        "Robots are reliable enough and buyers want them, but factories or parts "
        "makers cannot keep up. Humanoids for other uses compete for the same "
        "reducers, screws and hands.",
        "Component capacity and trade in parts decide who gets robots. Plants take "
        "years to build, so support given after shortages appear arrives late.",
        "Order early and expect long lead times. Qualify more than one supplier, and "
        "consider mobile manipulators, which need fewer scarce parts.",
        "Whoever owns the scarce step gains pricing power, whether that is assembly or "
        "a part. Check whether a robot maker has contracted its parts.",
    ),
    Scenario(
        "factory-led-growth",
        "Factory-led growth",
        "None of the scenarios above. Paid work passes the threshold and demand, not "
        "supply, sets output.",
        "Robots are reliable, buyers adopt them, and supply keeps pace. Demand from "
        "other uses is weaker than in the supply squeeze, which leaves parts for "
        "factories and warehouses. Total shipments can look modest while paid work "
        "grows quickly.",
        "Effects on work arrive sooner than shipment totals suggest. Track paid hours "
        "by task and prepare retraining for material handling first.",
        "Robots are available, so the limit is how fast sites can be converted. Build "
        "in-house skill in integration.",
        "Value moves towards deployment, service and software, since supply is not "
        "scarce. Low shipment totals are a poor reason to discount the sector.",
    ),
)


def _index(year: int) -> int:
    return YEARS.index(year)


def paid_hours(result: causal.Result) -> np.ndarray:
    """Million hours a year by mobile robots in the three regions."""
    return result.paid_hours[..., : len(MOBILE)].sum(axis=(2, 3))


def classify(result: causal.Result) -> np.ndarray:
    """Index into SCENARIOS for every run. The first rule that fits wins."""
    y = _index(RULE_YEAR)
    rules = [
        result.mtbi[:, y, 0, 0] < SHIFT_HOURS,
        paid_hours(result)[:, y] < PAID_HOURS,
        result.binding_world[:, y] != LIMITS.index("demand"),
    ]
    return np.select(rules, [0, 1, 2], default=3)


def probabilities(groups: np.ndarray, weights: np.ndarray | None = None) -> np.ndarray:
    counts = np.bincount(groups, weights=weights, minlength=len(SCENARIOS))
    return counts / counts.sum()


# --- Signposts ---


@dataclass(frozen=True)
class Signpost:
    id: str
    name: str
    event: str
    source: str
    happens: Callable[[causal.Result], np.ndarray]
    question: str = ""  # the forecast that settles it, if one asks the same thing


_Y, _US = _index(SIGNPOST_YEAR), REGIONS.index("us")

SIGNPOSTS = (
    Signpost(
        "S01",
        "Humanoid shipments",
        "More than 100,000 humanoids shipped worldwide in 2027",
        "Counterpoint",
        lambda r: r.humanoid_shipments[:, _Y] > 100,
        "F11",
    ),
    Signpost(
        "S02",
        "Verified reliability",
        "Typical `MTBI` of 8 hours or more for humanoids handling totes in 2027 "
        "(`H95` of about 25 minutes)",
        "Customer logs or independent tests",
        lambda r: r.mtbi[:, _Y, 0, 0] >= 8,
    ),
    Signpost(
        "S03",
        "Paid work",
        "At least 30 million paid autonomous hours by mobile robots in 2027",
        "Estimate from paid fleets and hours",
        lambda r: paid_hours(r)[:, _Y] >= 30,
    ),
    Signpost(
        "S04",
        "Supervision",
        "At most 15 human minutes per operating hour, for humanoids handling totes "
        "in 2027",
        "Customer reports of robots per supervisor",
        lambda r: r.supervision[:, _Y, 0, 0] <= 15,
    ),
    Signpost(
        "S05",
        "US payback",
        "A humanoid handling totes in the US pays back within 24 months in 2027",
        "Customer accounts or audited case studies",
        lambda r: r.payback[:, _Y, _US, 0, 0] <= 24,
    ),
    Signpost(
        "S06",
        "Production cost",
        "Average humanoid production cost below US$30,000 in 2027",
        "Teardowns and makers’ accounts",
        lambda r: r.production_cost[:, _Y, 0] < 30_000,
    ),
    Signpost(
        "S07",
        "Share of factory and warehouse use",
        "Factories and warehouses in China, the US and Europe take at least 15% of "
        "humanoids shipped in 2027",
        "Counterpoint shipments by use",
        lambda r: (
            r.v1_units[:, _Y, :, 0].sum(axis=1) >= 0.15 * r.humanoid_shipments[:, _Y]
        ),
    ),
    Signpost(
        "S08",
        "Supply limits",
        "Factories or parts hold back worldwide humanoid output in 2027",
        "Lead times for reducers, screws and hands, and order backlogs",
        lambda r: r.binding_world[:, _Y] != LIMITS.index("demand"),
    ),
    Signpost(
        "S09",
        "US tariff",
        "A new Section 232 tariff applies to robots by the end of 2027",
        "US Commerce Department notices",
        lambda r: np.broadcast_to(
            r.inputs["section_232_year"] <= SIGNPOST_YEAR, len(r.mtbi)
        ),
        "F06",
    ),
    Signpost(
        "S10",
        "Funding slump",
        "Funding for robotics falls sharply in 2027",
        "Venture funding totals",
        lambda r: r.funding[:, _Y] < 1,
    ),
)

# Worth watching, but nothing in the model responds to them, so they cannot move
# the probabilities.
UNMODELLED = (
    ("Hidden teleoperation", "Makers disclose what share of paid hours is remote"),
    ("Serious injury", "A regulator halts a type of robot after an accident"),
    ("Magnets, motors and chips", "Export limits on parts the model leaves out"),
    ("New makers", "Japan or South Korea becomes a large producer of humanoids"),
    ("Unseen tasks", "An independent test of one model on new tasks (F17 and F18)"),
)


def masks(result: causal.Result) -> dict[str, np.ndarray]:
    """Whether each signpost happens, for every run."""
    return {s.id: s.happens(result) for s in SIGNPOSTS}


def signpost_table(groups: np.ndarray, found: dict[str, np.ndarray]) -> list[Row]:
    """How far each signpost, on its own, would move the probabilities."""
    base = probabilities(groups)
    rows = []
    for post in SIGNPOSTS:
        yes = found[post.id]
        row: Row = {"id": post.id, "signpost": post, "chance": float(yes.mean())}
        for key, mask in (("yes", yes), ("no", ~yes)):
            row[key] = probabilities(groups[mask]).tolist() if mask.any() else None
        shifts = [
            np.abs(np.subtract(row[k], base)).max() for k in ("yes", "no") if row[k]
        ]
        row["largest"] = float(max(shifts))
        rows.append(row)
    return rows


def load_records(root: Path | str = ".") -> dict[str, Row]:
    """The latest evidence on each signpost.

    Signposts tied to a forecast take their answer from the resolution log unless
    the signpost file has a row for them.
    """
    root = Path(root)
    records: dict[str, Row] = {}
    known = {s.id for s in SIGNPOSTS}
    path = root / "forecasts/resolutions.csv"
    if path.exists():
        # A correction is a later row for the same question. Void answers count for
        # nothing.
        rows = sorted(scoring.read_csv(path), key=lambda r: r["recorded_on"])
        answers = {r["id"]: r for r in rows}
        for post in SIGNPOSTS:
            row = answers.get(post.question)
            if row and row["outcome"] in ("0", "1"):
                records[post.id] = {
                    "date": row["known_on"],
                    "outcome": int(row["outcome"]),
                    "confidence": RESOLUTION_CONFIDENCE,
                    "evidence": row["evidence"],
                }
    path = root / SIGNPOST_FILE
    dates: dict[str, date] = {}
    for line, row in enumerate(scoring.read_csv(path) if path.exists() else [], 2):
        where = f"{SIGNPOST_FILE}:{line}"
        name = row["signpost"]
        if name not in known:
            raise ValueError(f"{where}: unknown signpost {name!r}")
        if row["outcome"] not in ("0", "1"):
            raise ValueError(f"{where}: outcome must be 0 or 1")
        try:
            day, sure = date.fromisoformat(row["date"]), float(row["confidence"])
        except ValueError as error:
            raise ValueError(f"{where}: {error}") from error
        if not 0.5 <= sure < 1:
            raise ValueError(f"{where}: confidence must be from 0.5 to below 1")
        if not (row["evidence"] or "").startswith(("http://", "https://")):
            raise ValueError(f"{where}: evidence must be a link")
        if name in dates and day < dates[name]:
            raise ValueError(f"{where}: rows for {name} must be in date order")
        dates[name] = day
        records[name] = {
            "date": row["date"],
            "outcome": int(row["outcome"]),
            "confidence": sure,
            "evidence": row["evidence"],
        }
    return records


def reweight(found: dict[str, np.ndarray], records: dict[str, Row]) -> np.ndarray:
    """Weight of each run given the evidence so far, averaging 1.

    A run counts by the chance of seeing the evidence if that run were true.
    `confidence` is the chance that a source gets the yes or no right. Errors in
    different sources are treated as independent. Links between the signposts
    themselves are kept, because the weights apply to whole runs.
    """
    weight = np.ones(len(next(iter(found.values()))))
    for name, record in records.items():
        agrees = found[name] == bool(record["outcome"])
        weight *= np.where(agrees, record["confidence"], 1 - record["confidence"])
    return weight / weight.mean()


def effective_runs(weight: np.ndarray) -> float:
    return float(weight.sum() ** 2 / (weight**2).sum())


# --- Paths ---

METRICS = (
    # key, label, how to read it from a result
    ("shipments", "Humanoid shipments, all uses", lambda r: r.humanoid_shipments),
    ("paid_hours", "Paid autonomous hours, millions", paid_hours),
    ("mtbi", "`MTBI`, hours", lambda r: r.mtbi[:, :, 0, 0]),
    ("h95", "`H95`, hours", lambda r: r.mtbi[:, :, 0, 0] * causal.H95_FACTOR),
    (
        "supervision",
        "Supervision, minutes per operating hour",
        lambda r: r.supervision[:, :, 0, 0],
    ),
    ("us_cost", "US cost per useful hour, US$", lambda r: r.cost[:, :, _US, 0, 0]),
    (
        "production_cost",
        "Humanoid production cost, US$",
        lambda r: r.production_cost[:, :, 0],
    ),
)


def describe(result: causal.Result, groups: np.ndarray) -> list[Row]:
    """Figures for each scenario, then for all runs together."""
    samples = {key: read(result) for key, _, read in METRICS}
    units = result.v1_units[..., : len(MOBILE)].sum(axis=(1, 3))
    paid_back = (
        result.payback[:, : _index(RULE_YEAR) + 1, :, 0, 0] <= analysis.PARITY_MONTHS
    ).any(axis=1)
    rows = []
    for i in (*range(len(SCENARIOS)), None):
        keep = np.ones(len(groups), bool) if i is None else groups == i
        row: Row = {"scenario": None if i is None else SCENARIOS[i]}
        row["probability"] = float(keep.mean())
        rows.append(row)
        if not keep.any():
            continue
        row["paths"] = {
            key: {
                year: analysis.quantiles(sample[keep, _index(year)]).tolist()
                for year in PATH_YEARS
            }
            for key, sample in samples.items()
        }
        limits = analysis.binding_shares(result.binding_world[keep])
        row["limits"] = {year: limits[_index(year)].tolist() for year in PATH_YEARS}
        totals = units[keep].sum(axis=1, keepdims=True)
        share = np.divide(
            units[keep], totals, out=np.zeros_like(units[keep]), where=totals > 0
        )
        row["regions"] = {
            region: {
                "units": float(np.median(units[keep, r])),
                "share": float(np.median(share[:, r])),
                "paid_back": float(paid_back[keep, r].mean()),
            }
            for r, region in enumerate(REGIONS)
        }
    return rows


def summarise(result: causal.Result, records: dict[str, Row]) -> Row:
    """Everything the scenario pages need."""
    groups, found = classify(result), masks(result)
    weight = reweight(found, records)
    runs = effective_runs(weight)
    if not math.isfinite(runs) or (records and runs < 0.01 * len(groups)):
        raise ValueError(
            "the signpost evidence contradicts nearly every run, so the model "
            "needs revising before its scenarios are updated"
        )
    return {
        "scenarios": describe(result, groups),
        "signposts": signpost_table(groups, found),
        "prior": probabilities(groups).tolist(),
        "current": probabilities(groups, weight).tolist(),
        "effective_runs": runs,
        "runs": len(groups),
        "records": records,
    }
