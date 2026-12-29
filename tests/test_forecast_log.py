import copy
import os
import shutil
import subprocess
from datetime import date
from pathlib import Path

import pytest

from robotics_forecast import cli, forecast_log, scoring

ROOT = Path(__file__).parent.parent
RESULT = {
    "id": "F01",
    "known_on": "2027-02-01",
    "recorded_on": "2027-02-10",
    "outcome": "1",
    "evidence": "https://example.com/report",
    "notes": "Counterpoint gave a figure above the threshold.",
}


@pytest.fixture(scope="module")
def real_log():
    return forecast_log.load(ROOT / "forecasts")


@pytest.fixture
def log(real_log):
    return copy.deepcopy(real_log)


def test_published_log_is_valid(real_log):
    assert forecast_log.errors(real_log) == []


@pytest.mark.parametrize(
    ("file", "changes", "message"),
    [
        ("predictions.csv", {"probability": "1"}, "between 0 and 1"),
        ("predictions.csv", {"probability": "nan"}, "between 0 and 1"),
        ("predictions.csv", {"probability": "high"}, "between 0 and 1"),
        ("predictions.csv", {"date": "20261229"}, "YYYY-MM-DD"),
        ("predictions.csv", {"date": "2027-02-30"}, "YYYY-MM-DD"),
        ("predictions.csv", {"resolves_by": "2026-12-29"}, "before resolves_by"),
        ("predictions.csv", {"reason": " "}, "reason is empty"),
        ("predictions.csv", {"id": "F99"}, "no row for F99"),
        ("provenance.csv", {"kind": "robot"}, "kind must be"),
        ("provenance.csv", {"kind": "model"}, "needs a version"),
        ("questions.csv", {"no_evidence": "yes"}, "no or void"),
        ("questions.csv", {"id": "F02"}, "more than one row for F02"),
    ],
)
def test_bad_rows_are_rejected(log, file, changes, message):
    log[file][0].update(changes)
    assert any(message in e for e in forecast_log.errors(log))


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({}, None),
        ({"outcome": "void"}, None),
        ({"outcome": "yes"}, "1, 0 or void"),
        ({"evidence": "seen on television"}, "https"),
        ({"evidence": "https://"}, "https"),
        ({"evidence": "https://example.com/a and others"}, "https"),
        ({"evidence": "https://[broken"}, "https"),
        ({"known_on": "2028-01-01", "recorded_on": "2028-02-01"}, None),
        ({"known_on": "2028-01-02", "recorded_on": "2028-02-01"}, "resolves_by"),
        ({"notes": ""}, "notes is empty"),
        ({"known_on": "2027-02-11"}, "after recorded_on"),
        ({"known_on": "2026-12-29"}, "must be void"),
        ({"known_on": "2026-12-29", "outcome": "void"}, None),
        ({"id": "F99"}, "no such question"),
    ],
)
def test_resolutions_are_checked(log, changes, message):
    log["resolutions.csv"] = [{**RESULT, **changes}]
    found = forecast_log.errors(log)
    assert (found == []) if message is None else any(message in e for e in found)


def test_update_cannot_change_the_question(log):
    update = {**log["predictions.csv"][0], "date": "2027-01-05"}
    log["predictions.csv"].append(update)
    log["provenance.csv"].append({**log["provenance.csv"][0], "date": "2027-01-05"})
    assert forecast_log.errors(log) == []
    update["question"] = "Something easier"
    assert any("cannot change" in e for e in forecast_log.errors(log))


def test_forecast_made_after_the_event_does_not_count(log):
    late = {**log["predictions.csv"][0], "date": "2027-02-05", "probability": "0.99"}
    rows = [*log["predictions.csv"], late]
    assert scoring.score(rows, [RESULT])["F01"] == pytest.approx(0.04**2)


def test_void_and_corrected_results(log):
    rows = log["predictions.csv"]
    void = {**RESULT, "outcome": "void"}
    assert scoring.score(rows, [void]) == {}
    corrected = {**RESULT, "outcome": "0", "recorded_on": "2027-03-01"}
    assert scoring.score(rows, [void, corrected])["F01"] == pytest.approx(0.96**2)


@pytest.fixture
def repo(tmp_path):
    """A repository whose first commit is dated 10 January 2027."""
    folder = tmp_path / "forecasts"
    shutil.copytree(ROOT / "forecasts", folder)
    result = ",".join(f'"{v}"' for v in RESULT.values())
    with open(folder / "resolutions.csv", "a", encoding="utf-8") as file:
        file.write(result + "\n")
    env = {
        "GIT_AUTHOR_DATE": "2027-01-10T12:00:00Z",
        "GIT_COMMITTER_DATE": "2027-01-10T12:00:00Z",
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "PATH": os.environ["PATH"],
    }
    for args in (
        ["init", "-q"],
        ["add", "."],
        ["-c", "user.name=t", "-c", "user.email=t@example.com"]
        + ["-c", "commit.gpgsign=false", "commit", "-qm", "log"],
    ):
        subprocess.run(["git", *args], cwd=tmp_path, env=env, check=True)
    return folder


def history(folder, since="HEAD"):
    return forecast_log.history_errors(folder, "HEAD", since, now=date(2027, 1, 20))


@pytest.mark.parametrize("name", list(forecast_log.COLUMNS))
def test_earlier_rows_cannot_change(repo, name):
    assert history(repo) == []
    path = repo / name
    original = path.read_bytes()
    lines = original.splitlines(keepends=True)
    changed = [
        original.replace(lines[1][:3], b"F00", 1),
        b"".join(lines[:-1]),
        b"".join([lines[0], b"new\n", *lines[1:]]),
        original.rstrip(b"\n") + b" extra\n",
    ]
    if len(lines) > 2:
        changed.append(b"".join([lines[0], *reversed(lines[1:])]))
    for text in changed:
        path.write_bytes(text)
        assert any("append-only" in e for e in history(repo))
    path.unlink()
    assert any("deleted" in e for e in history(repo))


@pytest.mark.parametrize(
    ("day", "ok"),
    [
        ("2027-01-09", False),
        ("2027-01-10", True),
        ("2027-01-20", True),
        ("2027-01-21", False),
        ("soon", False),
    ],
)
def test_new_rows_cannot_be_backdated(repo, day, ok):
    with open(repo / "predictions.csv", "a", encoding="utf-8") as file:
        file.write(f"F01,{day},0.9,2027-12-31,question,reason\n")
    assert (history(repo) == []) is ok
    assert history(repo, since=None) == []


def commit_all(folder):
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com"]
    git += ["-c", "commit.gpgsign=false", "commit", "-qam", "change"]
    subprocess.run(git, cwd=folder, check=True)


def test_audit_finds_a_change_that_was_already_committed(repo):
    path = repo / "predictions.csv"
    original = path.read_bytes()
    path.write_bytes(original.replace(b"0.96", b"0.06", 1))
    commit_all(repo)
    path.write_bytes(path.read_bytes() + b"F01,2027-01-15,0.9,2027-12-31,q,r\n")
    commit_all(repo)
    assert forecast_log.history_errors(repo, "HEAD~1") == []
    found = forecast_log.audit(repo)
    assert len(found) == 1 and "changed or removed earlier rows" in found[0]
    path.write_bytes(original)
    commit_all(repo)
    assert forecast_log.audit(repo) == []


def test_audit_accepts_new_rows_and_sees_uncommitted_changes(repo):
    path = repo / "predictions.csv"
    original = path.read_bytes()
    path.write_bytes(original + b"F01,2027-01-15,0.9,2027-12-31,q,r\n")
    commit_all(repo)
    assert forecast_log.audit(repo) == []
    path.write_bytes(original)
    assert "working copy" in forecast_log.audit(repo)[0]
    path.unlink()
    assert "working copy" in forecast_log.audit(repo)[0]


def test_audit_needs_full_history(tmp_path, repo):
    path = repo / "predictions.csv"
    path.write_bytes(path.read_bytes() + b"F01,2027-01-15,0.9,2027-12-31,q,r\n")
    commit_all(repo)
    clone = tmp_path / "clone"
    subprocess.run(
        ["git", "clone", "-q", "--depth=1", f"file://{tmp_path}", str(clone)],
        check=True,
    )
    with pytest.raises(ValueError, match="full history"):
        forecast_log.audit(clone / "forecasts")


def test_columns_can_change_while_a_file_has_no_rows(repo):
    path = repo / "resolutions.csv"
    text = path.read_text(encoding="utf-8")
    path.write_text("id,old\n", encoding="utf-8")
    commit_all(repo)
    path.write_text(text, encoding="utf-8")
    assert forecast_log.history_errors(repo, "HEAD") == []


def test_last_row_must_be_complete(repo):
    path = repo / "predictions.csv"
    path.write_bytes(path.read_bytes() + b"F01,2027-01-15,0.9")
    assert any("new line" in e for e in history(repo))


def test_unknown_commit_is_an_error(repo):
    with pytest.raises(ValueError, match="not available"):
        forecast_log.history_errors(repo, "0" * 40)


def test_due_dates(log):
    overdue, soon = forecast_log.due(log, date(2027, 4, 1), 90)
    assert [r["id"] for r in overdue] == ["F09"]
    assert [r["id"] for r in soon] == ["F05", "F32", "F33", "F34", "F37"]
    log["resolutions.csv"] = [{**RESULT, "id": "F09"}]
    assert forecast_log.due(log, date(2027, 4, 1), 90)[0] == []


def test_divergence_uses_the_latest_forecast(log):
    answers = [
        {"id": "F01", "model": "baseline", "probability": 0.05, "direct": True},
        {"id": "F13", "model": "causal", "probability": 0.55, "direct": True},
        {"id": "F51", "model": "causal", "probability": 0.99, "direct": False},
    ]
    found = forecast_log.divergences(log, answers)
    assert [row["id"] for row, _ in found] == ["F01"]
    log["predictions.csv"].append(
        {**log["predictions.csv"][0], "date": "2027-01-05", "probability": "0.05"}
    )
    assert forecast_log.divergences(log, answers) == []


def test_portfolio_covers_every_tracked_topic(real_log):
    table = forecast_log.coverage(real_log)
    for topic in forecast_log.TRACKED:
        assert sum(bool(ids) for ids in table[topic].values()) >= 2, topic
    for horizon in forecast_log.HORIZONS:
        assert sum(bool(cells[horizon]) for cells in table.values()) >= 8
    soon = [
        r for r in forecast_log.open_questions(real_log) if r["resolves_by"] < "2028"
    ]
    assert len(soon) >= 25


def _last(log, file, key):
    return next(r for r in log[file] if r["id"] == key)


@pytest.mark.parametrize(
    ("file", "key", "changes", "message"),
    [
        ("topics.csv", "F01", {"topic": "robots"}, "unknown topic"),
        ("predictions.csv", "F13-causal", {"question": "Other"}, "same as F13"),
        ("provenance.csv", "F13-causal", {"kind": "ai"}, "model suffix"),
        ("provenance.csv", "F13", {"kind": "model", "version": "x"}, "model suffix"),
        ("benchmarks.csv", "F04", {"id": "F99"}, "no such question"),
        ("benchmarks.csv", "F04", {"kind": "guess"}, "probability or point"),
        ("benchmarks.csv", "F04", {"implies": ""}, "implies must be 0 or 1"),
        ("benchmarks.csv", "F04", {"kind": "probability"}, "from 0 to 1"),
        ("benchmarks.csv", "F04", {"published_on": "2027-01-01"}, "after recorded_on"),
        ("benchmarks.csv", "F04", {"evidence": "IFR"}, "https link"),
    ],
)
def test_topics_models_and_benchmarks_are_checked(log, file, key, changes, message):
    _last(log, file, key).update(changes)
    assert any(message in e for e in forecast_log.errors(log))


@pytest.mark.parametrize("bad_id", ["F13-magic", "F13-"])
def test_unknown_model_suffix_is_rejected(log, bad_id):
    for file in ("predictions.csv", "provenance.csv"):
        _last(log, file, "F13-causal")["id"] = bad_id
    assert any("unknown model" in e for e in forecast_log.errors(log))


def test_benchmark_recorded_with_hindsight_is_rejected(log):
    log["resolutions.csv"] = [{**RESULT, "id": "F04"}]
    assert forecast_log.errors(log) == []
    _last(log, "benchmarks.csv", "F04")["recorded_on"] = "2027-02-01"
    assert any("before the answer" in e for e in forecast_log.errors(log))


def test_commands(capsys, monkeypatch):
    monkeypatch.chdir(ROOT)
    cli.main(["check-log"])
    assert "valid" in capsys.readouterr().out
    checked = []
    monkeypatch.setattr(forecast_log, "audit", lambda f: checked.append(f) or [])
    cli.main(["check-log", "--audit"])
    assert checked == ["forecasts"]
    cli.main(["due", "--today", "2027-04-01"])
    assert "* F09, due 2027-03-31" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        cli.main(["due", "--today", "2027-04-01", "--strict"])
    with pytest.raises(SystemExit):
        cli.main(["check-log", "--base", "0" * 40])
