"""Check the forecast log, and report which questions need attention."""

import csv
import io
import subprocess
from collections.abc import Callable
from datetime import UTC, date, datetime
from pathlib import Path

import numpy as np

from .baseline import Paths
from .scoring import OUTCOMES, latest_resolutions, read_csv

COLUMNS = {
    "predictions.csv": (
        "id",
        "date",
        "probability",
        "resolves_by",
        "question",
        "reason",
    ),
    "provenance.csv": ("id", "date", "kind", "forecaster", "version", "basis"),
    "questions.csv": ("id", "group", "source", "fallback", "no_evidence", "rules"),
    "resolutions.csv": (
        "id",
        "known_on",
        "recorded_on",
        "outcome",
        "evidence",
        "notes",
    ),
}
# The column that says when a row was written. The check on pull requests uses it.
WRITTEN = {"predictions.csv": "date", "resolutions.csv": "recorded_on"}
KINDS = {"person", "ai", "model"}
OPTIONAL = {"rules"}
NOT_RECORDED = "not recorded"
MATERIAL_GAP = 0.10

Log = dict[str, list[dict[str, str]]]


def today() -> date:
    return datetime.now(UTC).date()


def load(folder: Path | str = "forecasts") -> Log:
    return {name: read_csv(Path(folder) / name) for name in COLUMNS}


def _date(text: str) -> date | None:
    """Read a date written as YYYY-MM-DD, and no other ISO form."""
    try:
        day = date.fromisoformat(text)
    except (TypeError, ValueError):
        return None
    return day if day.isoformat() == text else None


def _duplicates(rows: list[dict], *keys: str) -> set[tuple]:
    seen, repeated = set(), set()
    for row in rows:
        key = tuple(row[k] for k in keys)
        (repeated if key in seen else seen).add(key)
    return repeated


def errors(log: Log) -> list[str]:
    """Every problem in the current contents of the log."""
    found = []
    for name, columns in COLUMNS.items():
        for line, row in enumerate(log[name], 2):
            where = f"{name} row {line}"
            if tuple(row) != columns or None in row.values():
                found.append(f"{where}: expected the columns {', '.join(columns)}")
                continue
            found += [
                f"{where}: {c} is empty"
                for c in columns
                if not row[c].strip() and c not in OPTIONAL
            ]
            found += [
                f"{where}: {c} must be a date written as YYYY-MM-DD"
                for c in ("date", "resolves_by", "known_on", "recorded_on")
                if c in row and _date(row[c]) is None
            ]
    if found:
        return found  # The checks below need complete rows and real dates.

    predictions, provenance = log["predictions.csv"], log["provenance.csv"]
    questions, resolutions = log["questions.csv"], log["resolutions.csv"]
    for name, keys in (
        ("predictions.csv", ("id", "date")),
        ("provenance.csv", ("id", "date")),
        ("questions.csv", ("id",)),
        ("resolutions.csv", ("id", "recorded_on")),
    ):
        for key in sorted(_duplicates(log[name], *keys)):
            found.append(f"{name}: more than one row for {' on '.join(key)}")

    first: dict[str, dict] = {}
    last: dict[str, dict] = {}
    for row in predictions:
        name = f"predictions.csv {row['id']} on {row['date']}"
        try:
            valid = 0 < float(row["probability"]) < 1
        except ValueError:
            valid = False
        if not valid:
            found.append(f"{name}: probability must be between 0 and 1")
        if row["date"] >= row["resolves_by"]:
            found.append(f"{name}: date must be before resolves_by")
        original = first.setdefault(row["id"], row)
        if any(row[c] != original[c] for c in ("question", "resolves_by")):
            found.append(f"{name}: an update cannot change the question or due date")
        if row["id"] in last and row["date"] < last[row["id"]]["date"]:
            found.append(f"{name}: an update must be later than the row before it")
        last[row["id"]] = row

    logged = {(r["id"], r["date"]) for r in predictions}
    explained = {(r["id"], r["date"]) for r in provenance}
    for key in sorted(logged ^ explained):
        file = "provenance.csv" if key in logged else "predictions.csv"
        found.append(f"{file}: no row for {key[0]} on {key[1]}")
    for key in sorted(set(first) ^ {q["id"] for q in questions}):
        file = "questions.csv" if key in first else "predictions.csv"
        found.append(f"{file}: no row for {key}")

    for row in provenance:
        name = f"provenance.csv {row['id']} on {row['date']}"
        if row["kind"] not in KINDS:
            found.append(f"{name}: kind must be one of {', '.join(sorted(KINDS))}")
        if row["kind"] == "model" and row["version"] == NOT_RECORDED:
            found.append(f"{name}: a model forecast needs a version")
    for row in questions:
        if row["no_evidence"] not in ("no", "void"):
            found.append(f"questions.csv {row['id']}: no_evidence must be no or void")

    recorded: dict[str, str] = {}
    for row in resolutions:
        name = f"resolutions.csv {row['id']} on {row['recorded_on']}"
        if row["outcome"] not in OUTCOMES:
            found.append(f"{name}: outcome must be 1, 0 or void")
        if not row["evidence"].startswith("https://"):
            found.append(f"{name}: evidence must be an https link")
        if row["known_on"] > row["recorded_on"]:
            found.append(f"{name}: known_on cannot be after recorded_on")
        if row["recorded_on"] < recorded.get(row["id"], ""):
            found.append(f"{name}: a correction must be later than the row before it")
        recorded[row["id"]] = row["recorded_on"]
        if row["id"] not in first:
            found.append(f"{name}: no such question")
        elif row["outcome"] != "void" and first[row["id"]]["date"] >= row["known_on"]:
            found.append(f"{name}: known before the first forecast, so must be void")
    return found


def _git(folder: Path, *args: str) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(["git", "-C", str(folder), *args], capture_output=True)


def history_errors(
    folder: Path | str, base: str, since: str | None = None, now: date | None = None
) -> list[str]:
    """Compare the log with an earlier commit, which must be unchanged at the start.

    With `since`, rows added after `base` must also carry a date from that
    commit's date to today, in UTC. This stops new rows being backdated.
    """
    folder = Path(folder)
    for commit in filter(None, (base, since)):
        if _git(folder, "rev-parse", "--verify", f"{commit}^{{commit}}").returncode:
            raise ValueError(f"commit {commit} is not available")
    start = None
    if since:
        stamp = _git(folder, "show", "-s", "--format=%ct", since).stdout
        start = datetime.fromtimestamp(int(stamp), UTC).date()
    end = now or today()

    found = []
    for name in COLUMNS:
        path = folder / name
        shown = _git(folder, "show", f"{base}:./{name}")
        old = b"" if shown.returncode else shown.stdout
        if not path.exists():
            found.append(f"{name}: cannot be deleted")
            continue
        new = path.read_bytes()
        if not new.endswith(b"\n"):
            # Otherwise a later change could extend the last row unnoticed.
            found.append(f"{name}: must end with a new line")
        # A file with only a header holds no record yet, so its columns can change.
        if old.count(b"\n") > 1 and not new.startswith(old):
            found.append(
                f"{name}: is append-only. Add new rows at the end instead of "
                "editing, deleting, reordering or inserting earlier rows"
            )
            continue
        if start is None or name not in WRITTEN:
            continue
        skip = len(_rows(old))
        for row in _rows(new)[skip:]:
            day = _date(row.get(WRITTEN[name]) or "")
            if day is None or not start <= day <= end:
                found.append(
                    f"{name} {row.get('id')}: {WRITTEN[name]} of a new row must be "
                    f"from {start} to {end} (UTC)"
                )
    return found


def _rows(text: bytes) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(text.decode("utf-8"), newline="")))


def _above(series: str, year: int, level: float) -> Callable[[dict], float]:
    """Share of runs above a level in thousands. Ties do not matter."""
    return lambda runs: float(np.mean(runs[series][year] > level))


def _any_fall(runs: dict[str, Paths]) -> float:
    paths = np.array([runs["humanoid"][year] for year in range(2026, 2031)])
    return float(np.mean((np.diff(paths, axis=0) < 0).any(axis=0)))


# Questions that the trend line can answer.
COMPUTED: dict[str, Callable[[dict[str, Paths]], float]] = {
    "F01": _above("humanoid", 2026, 50),
    "F02": _above("humanoid", 2026, 60),
    "F03": _above("industrial", 2026, 603.307),
    "F04": _above("industrial", 2026, 655),
    "F11": _above("humanoid", 2027, 100),
    "F12": _any_fall,
    "F13": _above("humanoid", 2030, 250),
    "F14": _above("humanoid", 2030, 890),
    "F19": _above("industrial", 2029, 806),
}


def open_questions(log: Log) -> list[dict[str, str]]:
    """The latest forecast for each question without a result, soonest first."""
    done = latest_resolutions(log["resolutions.csv"])
    latest: dict[str, dict] = {}
    for row in sorted(log["predictions.csv"], key=lambda r: r["date"]):
        latest[row["id"]] = row
    rows = [row for key, row in latest.items() if key not in done]
    return sorted(rows, key=lambda r: (r["resolves_by"], r["id"]))


def due(log: Log, now: date, days: int) -> tuple[list[dict], list[dict]]:
    """Open questions past their due date, and those due within some days."""
    overdue, soon = [], []
    for row in open_questions(log):
        left = (date.fromisoformat(row["resolves_by"]) - now).days
        if left < 0:
            overdue.append(row)
        elif left <= days:
            soon.append(row)
    return overdue, soon


def divergences(log: Log, runs: dict[str, Paths]) -> list[tuple[dict, float]]:
    """Open questions where the trend line and the logged forecast disagree."""
    rows = []
    for row in open_questions(log):
        if row["id"] in COMPUTED:
            model = COMPUTED[row["id"]](runs)
            if abs(model - float(row["probability"])) >= MATERIAL_GAP:
                rows.append((row, model))
    return rows
