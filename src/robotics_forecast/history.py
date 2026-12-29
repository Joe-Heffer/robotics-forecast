"""Historical series and dated published forecasts, for backtests."""

from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .assumptions import SOURCE_TYPES
from .scoring import read_csv

HISTORY = "history.csv"
FORECASTS = "forecasts.csv"


@dataclass(frozen=True)
class Kind:
    """How a series is used. `stock` marks running totals and fleets."""

    output: str  # "volume" or "cost"
    stock: bool = False
    volume: str | None = None  # the cumulative series that drives a cost
    proxy: bool = False  # used as a driver only, never scored


KINDS: dict[tuple[str, str], Kind] = {
    ("industrial_robots", "installations"): Kind("volume"),
    ("solar_pv", "cumulative_capacity"): Kind("volume", stock=True),
    ("solar_pv", "module_cost"): Kind("cost", volume="cumulative_capacity"),
    ("solar_thermal", "cumulative_capacity"): Kind("volume", stock=True),
    ("fuel_cell_cars", "california_fleet"): Kind("volume", stock=True),
    ("commercial_drones", "us_registrations"): Kind("volume", stock=True),
    ("batteries", "pack_price"): Kind("cost", volume="cumulative_electric_cars"),
    ("batteries", "cumulative_electric_cars"): Kind("volume", stock=True, proxy=True),
    ("sequencing", "cost_per_genome"): Kind("cost"),
}


@dataclass
class Series:
    """One series, with every published version of each year's figure."""

    domain: str
    name: str
    kind: Kind
    unit: str
    versions: dict[int, list[tuple[int, float]]]  # year: (published, value), sorted

    def actual(self) -> dict[int, float]:
        """The latest published figure for each year."""
        return {y: v[-1][1] for y, v in sorted(self.versions.items())}

    def known(self, cutoff: int) -> tuple[dict[int, float], bool]:
        """Figures to `cutoff` as published by the end of the next year.

        Where none was published that early, the earliest later figure stands in,
        and the second result is True to show that hindsight may have leaked in.
        """
        out, revised = {}, False
        for year, versions in sorted(self.versions.items()):
            if year > cutoff:
                continue
            early = [value for published, value in versions if published <= cutoff + 1]
            revised |= not early
            out[year] = early[-1] if early else versions[0][1]
        return out, revised


def _check_row(row: dict[str, str], label: str, dates: tuple[str, ...]) -> None:
    for key in ("domain", "series", "unit", "source"):
        if not row[key]:
            raise ValueError(f"{label}: {key} is empty")
    if (row["domain"], row["series"]) not in KINDS:
        raise ValueError(f"{label}: unknown series {row['domain']}/{row['series']}")
    if row["source_type"] not in SOURCE_TYPES:
        raise ValueError(f"{label}: source_type must be primary or secondary")
    if not row["source"].startswith("https://"):
        raise ValueError(f"{label}: source must be an https URL")
    date.fromisoformat(row["retrieved_on"])
    for key in dates:
        if not 1900 < int(row[key]) < 2100:
            raise ValueError(f"{label}: {key} is not a year")


def load(folder: Path | str = "backtests") -> dict[tuple[str, str], Series]:
    """Read and check the historical series."""
    out: dict[tuple[str, str], Series] = {}
    seen = set()
    for number, row in enumerate(read_csv(Path(folder) / HISTORY), start=2):
        label = f"{HISTORY} line {number}"
        _check_row(row, label, ("year", "published"))
        key = row["domain"], row["series"]
        year, published, value = (
            int(row["year"]),
            int(row["published"]),
            float(row["value"]),
        )
        if not 0 < value < float("inf"):
            raise ValueError(f"{label}: value must be positive and finite")
        if published < year:
            raise ValueError(f"{label}: published before the year it describes")
        if row["status"] not in {"measured", "estimated"}:
            raise ValueError(f"{label}: status must be measured or estimated")
        if (key, year, published) in seen:
            raise ValueError(f"{label}: duplicate year and publication")
        seen.add((key, year, published))
        series = out.setdefault(key, Series(*key, KINDS[key], row["unit"], {}))
        if row["unit"] != series.unit:
            raise ValueError(f"{label}: unit differs from the rest of the series")
        series.versions.setdefault(year, []).append((published, value))
    for series in out.values():
        for versions in series.versions.values():
            versions.sort()
    return out


def load_forecasts(
    series: dict[tuple[str, str], Series], folder: Path | str = "backtests"
) -> list[dict]:
    """Read and check the published forecasts, and attach what happened."""
    out, seen = [], set()
    for number, row in enumerate(read_csv(Path(folder) / FORECASTS), start=2):
        label = f"{FORECASTS} line {number}"
        _check_row(row, label, ("year", "made_in", "last_known_year"))
        key = row["domain"], row["series"]
        year, made = int(row["year"]), int(row["made_in"])
        actual = series[key].actual().get(year) if key in series else None
        if actual is None:
            raise ValueError(f"{label}: no outcome for {year} in {HISTORY}")
        if row["unit"] != series[key].unit:
            raise ValueError(f"{label}: unit differs from {HISTORY}")
        if not int(row["last_known_year"]) < made <= year:
            raise ValueError(f"{label}: need last_known_year < made_in <= year")
        forecast, last_known = float(row["forecast"]), float(row["last_known"])
        if not (0 < forecast < float("inf") and 0 < last_known < float("inf")):
            raise ValueError(f"{label}: figures must be positive and finite")
        identity = key, row["forecaster"], made, year
        if identity in seen:
            raise ValueError(f"{label}: duplicate forecast")
        seen.add(identity)
        out.append(
            {
                "domain": key[0],
                "series": key[1],
                "forecaster": row["forecaster"],
                "made_in": made,
                "year": year,
                "last_known_year": int(row["last_known_year"]),
                "forecast": forecast,
                "last_known": last_known,
                "actual": actual,
            }
        )
    return out
