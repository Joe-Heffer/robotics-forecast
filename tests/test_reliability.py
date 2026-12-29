from pathlib import Path

import numpy as np
import pytest

from robotics_forecast import assumptions, cli, reliability
from robotics_forecast.reliability import Case, Prior

ROOT = Path(__file__).parent.parent
N = 20_000


@pytest.fixture(scope="module")
def register():
    return assumptions.load(ROOT / "assumptions.yaml")


@pytest.fixture(scope="module")
def rows():
    return reliability.load(ROOT / "data")


def site(hours, interventions, measured_by="independent"):
    return {
        "hours": hours,
        "interventions": interventions,
        "years": 0.0,
        "measured_by": measured_by,
        "use": "main",
    }


def test_likelihood_matches_a_poisson_count_when_sites_are_alike():
    got = reliability.log_likelihood(site(10, 3), np.log([5.0]), np.zeros(1))
    assert got[0] == pytest.approx(3 * np.log(2) - 2)


def test_plenty_of_data_overrides_the_prior(register):
    """Many sites that all show 20 hours should give about 20 hours."""
    many = [site(2000, 100) for _ in range(30)]
    for centre in (5.0, 80.0):
        case = Case("x", Prior(centre=centre, spread=0.3))
        low, mid, high = reliability.fit(register, many, case, N)["mtbi_2026"]
        assert low < 20 < high and mid == pytest.approx(20, rel=0.25)


def test_no_data_returns_the_prior(register):
    found = reliability.fit(register, [], Case("x"), N)
    assert found["mtbi_2026"] == found["mtbi_2026_before"]
    assert found["growth"] == found["growth_before"]


def test_vendor_reports_count_for_less(register):
    def mid(measured_by):
        used = [site(200, 0, measured_by)]
        return reliability.fit(register, used, Case("x"), N)["mtbi_2026"][1]

    assert 2 < mid("vendor") < mid("independent")


def test_cases_choose_their_sites(rows):
    cases = {c.label: reliability.chosen(rows, c) for c in reliability.CASES}
    assert all(r["use"] == "main" for r in cases[reliability.MAIN])
    left = cases["Without vendors' reports"]
    assert left and all(r["measured_by"] != "vendor" for r in left)
    assert len(cases["With inspection robots"]) == len(rows)
    assert set(reliability.SETTLING) <= set(cases)


def test_published_sites_do_not_settle_the_level(register, rows):
    """docs/pooled-mtbi.md says so. Revisit that page if this fails."""
    results = reliability.fit_all(register, rows, N)
    assert not reliability.settled(results)


def test_command(capsys):
    cli.main(["pool-mtbi", "--assumptions", str(ROOT / "assumptions.yaml"),
              "--data", str(ROOT / "data")])  # fmt: skip
    assert "the current range stays" in capsys.readouterr().out
