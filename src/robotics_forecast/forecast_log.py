"""Check the forecast log, and report which questions need attention."""

import csv
import io
import math
import subprocess
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

from .scoring import MODEL_SUFFIXES, OUTCOMES, latest_resolutions, read_csv, split_id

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
    "topics.csv": ("id", "topic"),
    "benchmarks.csv": (
        "id",
        "recorded_on",
        "published_on",
        "forecaster",
        "kind",
        "value",
        "implies",
        "evidence",
        "notes",
    ),
}
# The column that says when a row was written. The check on pull requests uses it.
WRITTEN = {
    "predictions.csv": "date",
    "resolutions.csv": "recorded_on",
    "benchmarks.csv": "recorded_on",
}
KINDS = {"person", "ai", "model"}
OPTIONAL = {"rules", "implies"}
# Every North Star metric, leading indicator and main driver in docs/. Each needs
# questions at two horizons or more.
TRACKED = {
    "shipments": "Humanoid shipments",
    "installations": "Industrial installations",
    "mtbi": "MTBI and H95",
    "cost": "Cost per useful hour",
    "paid_hours": "Paid robot-hours",
    "production_cost": "Unit production cost",
    "supply": "Component supply",
    "supervision": "Supervision ratio",
    "payback": "Payback period",
    "lab_horizon": "Unattended lab running",
    "lab_cost": "Cost per lab experiment",
    "lab_output": "Lab output per researcher",
    "capital": "Capital",
    "policy": "Policy and trade",
    "generalisation": "Success on unseen tasks",
}
OTHER_TOPICS = {
    "deployment": "Deployment by company or use",
    "autonomy": "Autonomous driving",
    "lab_adoption": "Lab adoption",
}
TOPICS = TRACKED | OTHER_TOPICS
HORIZONS = ("near", "medium", "long")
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


def _is_link(text: str) -> bool:
    """Whether this is one https address with a full host name."""
    try:
        parts = urlsplit(text)
        host = parts.hostname or ""
    except ValueError:
        return False
    return (
        parts.scheme == "https"
        and "." in host.strip(".")
        and not set(text) & {*" \t\r\n"}
    )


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
                for c in (
                    "date",
                    "resolves_by",
                    "known_on",
                    "recorded_on",
                    "published_on",
                )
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
        ("topics.csv", ("id",)),
        ("benchmarks.csv", ("id", "forecaster", "recorded_on")),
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
    # A model's own forecast has the question's id with a suffix, such as
    # F13-causal, and shares its rules and result.
    asked = {key for key in first if split_id(key)[1] is None}
    for name in ("questions.csv", "topics.csv"):
        for key in sorted(asked ^ {row["id"] for row in log[name]}):
            file = name if key in asked else "predictions.csv"
            found.append(f"{file}: no row for {key}")
    for key in sorted(set(first) - asked):
        parent, model = split_id(key)
        if model not in MODEL_SUFFIXES:
            found.append(f"predictions.csv {key}: unknown model {model}")
        if parent not in asked:
            found.append(f"predictions.csv {key}: no question {parent}")
        elif any(
            first[key][c] != first[parent][c] for c in ("question", "resolves_by")
        ):
            found.append(f"predictions.csv {key}: must ask the same as {parent}")

    for row in provenance:
        name = f"provenance.csv {row['id']} on {row['date']}"
        if (row["kind"] == "model") != (split_id(row["id"])[1] is not None):
            found.append(f"{name}: a model forecast needs a model suffix on its id")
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
        if not _is_link(row["evidence"]):
            found.append(f"{name}: evidence must be an https link")
        if row["known_on"] > row["recorded_on"]:
            found.append(f"{name}: known_on cannot be after recorded_on")
        if row["recorded_on"] < recorded.get(row["id"], ""):
            found.append(f"{name}: a correction must be later than the row before it")
        recorded[row["id"]] = row["recorded_on"]
        if row["id"] not in asked:
            found.append(f"{name}: no such question")
        elif row["outcome"] != "void" and first[row["id"]]["date"] >= row["known_on"]:
            found.append(f"{name}: known before the first forecast, so must be void")
        if row["id"] in asked:
            # By then `no_evidence` has settled any question left open.
            limit = date.fromisoformat(first[row["id"]]["resolves_by"])
            if date.fromisoformat(row["known_on"]) > limit + timedelta(days=1):
                found.append(
                    f"{name}: known_on cannot be later than the day after resolves_by"
                )

    for row in log["topics.csv"]:
        if row["topic"] not in TOPICS:
            found.append(f"topics.csv {row['id']}: unknown topic {row['topic']}")
    known = {k: r["known_on"] for k, r in latest_known(resolutions).items()}
    for row in log["benchmarks.csv"]:
        name = f"benchmarks.csv {row['id']} by {row['forecaster']}"
        if row["id"] not in asked:
            found.append(f"{name}: no such question")
        if not _is_link(row["evidence"]):
            found.append(f"{name}: evidence must be an https link")
        if row["published_on"] > row["recorded_on"]:
            found.append(f"{name}: published_on cannot be after recorded_on")
        if row["id"] in known and row["recorded_on"] >= known[row["id"]]:
            found.append(f"{name}: must be recorded before the answer was known")
        try:
            value = float(row["value"])
        except ValueError:
            value = math.nan
        if row["kind"] == "probability":
            if not 0 <= value <= 1 or row["implies"]:
                found.append(f"{name}: needs a value from 0 to 1 and no implies")
        elif row["kind"] == "point":
            if not math.isfinite(value) or row["implies"] not in ("0", "1"):
                found.append(f"{name}: needs a number, and implies must be 0 or 1")
        else:
            found.append(f"{name}: kind must be probability or point")
    return found


def latest_known(resolutions: list[dict]) -> dict[str, dict]:
    """The last result written for each question, valid or not."""
    return {row["id"]: row for row in resolutions}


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
        if not _extends(new, old):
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


def _extends(new: bytes, old: bytes) -> bool:
    """Whether every earlier row is unchanged at the start of the new version."""
    # A file with only a header holds no record yet, so its columns can change.
    return old.count(b"\n") <= 1 or new.startswith(old)


def audit(folder: Path | str) -> list[str]:
    """Compare the log with every earlier version on this branch.

    This finds a change that no check caught when it was made, such as a direct
    push whose run was cancelled. A version that changed earlier rows is ignored,
    so the audit passes again once those rows are restored.
    """
    folder = Path(folder)
    shallow = _git(folder, "rev-parse", "--is-shallow-repository")
    if shallow.returncode or shallow.stdout.strip() != b"false":
        raise ValueError("an audit needs a git repository with its full history")
    found = []
    for name in COLUMNS:
        listed = _git(folder, "log", "--first-parent", "--format=%h", "--", name)
        if listed.returncode:
            raise ValueError("an audit needs at least one commit")
        kept, broken = b"", None
        for commit in reversed(listed.stdout.decode().split()):
            shown = _git(folder, "show", f"{commit}:./{name}")
            if shown.returncode == 0 and _extends(shown.stdout, kept):
                kept, broken = shown.stdout, None
            else:
                broken = broken or commit
        path = folder / name
        if not _extends(path.read_bytes() if path.exists() else b"", kept):
            where = f"commit {broken}" if broken else "the working copy"
            found.append(f"{name}: {where} changed or removed earlier rows")
    return found


def _rows(text: bytes) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(text.decode("utf-8"), newline="")))


def open_questions(log: Log) -> list[dict[str, str]]:
    """The latest forecast for each question without a result, soonest first."""
    done = latest_resolutions(log["resolutions.csv"])
    latest: dict[str, dict] = {}
    for row in sorted(log["predictions.csv"], key=lambda r: r["date"]):
        latest[row["id"]] = row
    rows = [
        row
        for key, row in latest.items()
        if key not in done and split_id(key)[1] is None
    ]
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


def divergences(log: Log, answers: list[dict]) -> list[tuple[dict, list[dict]]]:
    """Open questions where a model and the logged forecast disagree.

    `answers` comes from translate.answers. Only direct answers are compared.
    """
    rows = []
    for row in open_questions(log):
        gaps = [
            a
            for a in answers
            if a["id"] == row["id"]
            and a["direct"]
            and abs(a["probability"] - float(row["probability"])) >= MATERIAL_GAP
        ]
        if gaps:
            rows.append((row, gaps))
    return rows


def horizon(row: dict[str, str]) -> str:
    """Near is up to 24 months from forecast to due date, medium up to 60."""
    days = date.fromisoformat(row["resolves_by"]) - date.fromisoformat(row["date"])
    months = round(days.days / 365.25 * 12)
    return "near" if months <= 24 else "medium" if months <= 60 else "long"


def coverage(log: Log) -> dict[str, dict[str, list[str]]]:
    """Question ids by topic and horizon, using each question's first forecast."""
    topics = {row["id"]: row["topic"] for row in log["topics.csv"]}
    table = {topic: {h: [] for h in HORIZONS} for topic in TOPICS}
    seen = set()
    for row in sorted(log["predictions.csv"], key=lambda r: r["date"]):
        if row["id"] in topics and row["id"] not in seen:
            seen.add(row["id"])
            table[topics[row["id"]]][horizon(row)].append(row["id"])
    return table
