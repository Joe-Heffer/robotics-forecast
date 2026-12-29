import re
from pathlib import Path

import numpy as np
import pytest
import yaml

from robotics_forecast import (
    assumptions,
    causal,
    cli,
    explorer,
    publish,
    scenarios,
    sdl,
)

ROOT = Path(__file__).parent.parent


@pytest.fixture(scope="module")
def register():
    return assumptions.load(ROOT / "assumptions.yaml")


@pytest.fixture(scope="module")
def result(register):
    return causal.simulate(register, n=4000)


def record(outcome, confidence=0.9):
    return {"outcome": outcome, "confidence": confidence}


def test_every_run_has_one_scenario_and_follows_the_rules(result):
    groups = scenarios.classify(result)
    assert scenarios.probabilities(groups).sum() == pytest.approx(1)
    assert set(groups) == {0, 1, 2, 3}
    mtbi, hours = result.mtbi[:, 4, 0, 0], scenarios.paid_hours(result)[:, 4]
    binds = result.binding_world[:, 4] != 0
    assert (mtbi[groups == 0] < 8).all() and (mtbi[groups > 0] >= 8).all()
    assert (hours[groups == 1] < 100).all() and (hours[groups > 1] >= 100).all()
    assert binds[groups == 2].all() and not binds[groups == 3].any()


def test_signposts_average_back_to_the_start(result):
    groups, found = scenarios.classify(result), scenarios.masks(result)
    base = scenarios.probabilities(groups)
    rows = scenarios.signpost_table(groups, found)
    assert 5 <= len(rows) <= 10
    for row in rows:
        assert 0 < row["chance"] < 1
        mixed = row["chance"] * np.array(row["yes"])
        mixed += (1 - row["chance"]) * np.array(row["no"])
        assert mixed == pytest.approx(base)


def test_reweighting_follows_bayes():
    found = {"A": np.array([True, True, False, False])}
    groups = np.array([0, 1, 1, 1])
    weight = scenarios.reweight(found, {"A": record(1)})
    assert scenarios.probabilities(groups, weight)[0] == pytest.approx(0.9 / 2)
    none = scenarios.reweight(found, {"A": record(1, 0.5)})
    assert none == pytest.approx(np.ones(4))
    assert scenarios.effective_runs(none) == pytest.approx(4)


def test_evidence_moves_the_current_probabilities(result):
    summary = scenarios.summarise(result, {"S02": record(1, 0.95)})
    assert summary["current"][0] < summary["prior"][0] / 2
    assert sum(summary["current"]) == pytest.approx(1)


def _project(tmp_path, rows="", resolutions=""):
    (tmp_path / "scenarios").mkdir()
    (tmp_path / "forecasts").mkdir()
    head = "signpost,date,outcome,confidence,evidence\n"
    (tmp_path / "scenarios/signposts.csv").write_text(head + rows)
    head = "id,known_on,recorded_on,outcome,evidence,notes\n"
    (tmp_path / "forecasts/resolutions.csv").write_text(head + resolutions)
    return tmp_path


def test_records_use_the_log_unless_the_file_has_a_row(tmp_path):
    root = _project(
        tmp_path,
        "S01,2028-02-01,0,0.8,https://a.example\n"
        "S01,2028-03-01,1,0.9,https://b.example\n",
        "F06,2028-01-01,2028-01-02,0,https://c.example,\n"
        "F06,2028-01-01,2028-02-02,1,https://c.example,Correction\n"
        "F11,2028-01-01,2028-01-02,0,https://d.example,\n",
    )
    records = scenarios.load_records(root)
    assert set(records) == {"S01", "S09"}
    assert (records["S01"]["outcome"], records["S01"]["confidence"]) == (1, 0.9)
    assert records["S09"]["outcome"] == 1


def test_void_results_settle_nothing(tmp_path):
    row = "F06,2028-01-01,2028-01-02,void,https://c.example,\n"
    assert scenarios.load_records(_project(tmp_path, resolutions=row)) == {}


@pytest.mark.parametrize(
    "row",
    [
        "S99,2028-01-01,1,0.9,https://a.example",
        "S01,2028-01-01,2,0.9,https://a.example",
        "S01,2028-01-01,1,1,https://a.example",
        "S01,2028-01-01,1,0.4,https://a.example",
        "S01,soon,1,0.9,https://a.example",
        "S01,2028-01-01,1,0.9,trust me",
        "S02,2028-02-01,1,0.9,https://a.example\n"
        "S02,2028-01-01,1,0.9,https://a.example",
    ],
)
def test_bad_records_are_rejected(tmp_path, row):
    with pytest.raises(ValueError, match="signposts.csv"):
        scenarios.load_records(_project(tmp_path, row + "\n"))


def test_page_check_allows_rounding_but_not_changes():
    page = "In 2030 the median is 243,000 (26%) and MTBI is 4.02."
    assert publish.same(page, page)
    assert publish.same(page, page.replace("26%", "27%"))
    assert publish.same(page, page.replace("243,000", "244,000"))
    assert not publish.same(page, page.replace("26%", "28%"))
    assert not publish.same(page, page.replace("243,000", "260,000"))
    assert not publish.same(page, page.replace("2030", "2031"))
    assert not publish.same(page, page.replace("median", "mean"))


@pytest.fixture(scope="module")
def pages():
    return publish.pages(ROOT, 3000)


def test_published_pages_have_the_structure_the_code_makes(pages):
    # `publish --check` compares the figures, with the full number of runs.
    names = {f"scenarios/{s.slug}.md" for s in scenarios.SCENARIOS}
    assert set(pages) == names | {"scenarios/README.md", publish.UNKNOWNS}
    for name, text in pages.items():
        assert (ROOT / name).read_text(encoding="utf-8").startswith(publish.NOTICE)
        assert "nan" not in text and "inf " not in text
        for link in re.findall(r"\]\((?!http|#)([^)#]+)", text):
            assert ((ROOT / name).parent / link).exists(), (name, link)


def test_unknowns_are_ranked_guesses(register, result):
    rows = publish.unknowns(register, result)
    assert len(rows) == publish.TOP_UNKNOWNS
    means = [row["mean"] for row in rows]
    assert means == sorted(means, reverse=True)
    for row in rows:
        section, name = "causal", row["input"].split(".")[0]
        if name == "humanoid":
            section, name = row["input"].split(".")
        assert register[section][name]["status"] == "guess"


def test_challenge_links_match_the_form():
    path = ROOT / ".github/ISSUE_TEMPLATE/challenge-assumption.yml"
    form = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert path.name in publish.challenge_url("wage")
    assert "input" in {field.get("id") for field in form["body"]}


def test_scenarios_command(capsys):
    path = str(ROOT / "assumptions.yaml")
    cli.main(["scenarios", "--assumptions", path, "--samples", "500"])
    text = capsys.readouterr().out
    assert all(s.name in text for s in scenarios.SCENARIOS)


# --- Assumption Explorer ---


def test_explorer_defaults_match_the_model(register):
    shown = explorer.run(register, n=500)
    full = causal.simulate(register, n=500)
    median = np.median(full.humanoid_shipments[:, -1]) * 1000
    assert shown["kpis"]["shipments"]["p50"][-1] == pytest.approx(median, rel=0.02)
    assert shown["models"]["full"] == shown["kpis"]["shipments"]
    assert sum(shown["scenarios"]) == pytest.approx(1, abs=0.001)
    for group in ("limits", "regions", "types"):
        totals = np.sum(list(shown[group].values()), axis=0)
        assert totals == pytest.approx(np.ones(10), abs=0.001)


def test_every_explorer_choice_changes_something(register):
    base = explorer.run(register, n=200)
    for control in explorer.CONTROLS:
        for step in (control.steps[0], control.steps[-1]):
            changed = explorer.run(register, {control.name: step}, n=200)
            assert changed["kpis"] != base["kpis"], (control.name, step)
            assert changed["models"]["trend"] == base["models"]["trend"]
    for policy in register["policy_regimes"]:
        assert explorer.overrides(register, {"policy": policy})


def test_lab_feedback_matches_the_coupled_model(register):
    shown = explorer.run(register, {"lab_feedback": "on"}, n=500)
    coupled = sdl.simulate_coupled(register, n=500).v1_on
    median = np.median(coupled.humanoid_shipments[:, -1]) * 1000
    assert shown["kpis"]["shipments"]["p50"][-1] == pytest.approx(median, rel=0.02)
    assert shown["kpis"] != explorer.run(register, n=500)["kpis"]


@pytest.mark.parametrize(
    "choices", [{"nope": 1}, {"wage": 7}, {"policy": "nope"}, {"lab_feedback": "nope"}]
)
def test_explorer_rejects_unknown_choices(register, choices):
    with pytest.raises(ValueError):
        explorer.overrides(register, choices)


def test_browser_modules_import_only_each_other():
    folder = ROOT / "src/robotics_forecast"
    for module in explorer.MODULES:
        text = (folder / f"{module}.py").read_text(encoding="utf-8")
        for names in re.findall(r"^from \. import (.+)$", text, re.M):
            assert set(names.split(", ")) <= set(explorer.MODULES), module
        for name in re.findall(r"^from \.(\w+) import", text, re.M):
            assert name in explorer.MODULES, module
