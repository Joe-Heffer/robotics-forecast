import json
import re
import shutil
from pathlib import Path

from robotics_forecast import (
    assumptions,
    baseline,
    explorer,
    scenarios,
    scoring,
    site,
)

ROOT = Path(__file__).parent.parent


def _build_fast(out: Path, root: Path = ROOT) -> str:
    """Build the site and return the text of every page, joined."""
    site.build(
        root,
        out,
        causal_samples=500,
        compare_samples=200,
        backtest_draws=200,
    )
    return "".join((out / p.file).read_text(encoding="utf-8") for p in site.PAGES)


def test_site_builds_with_every_prediction(tmp_path):
    page = _build_fast(tmp_path)
    assert "Early work." in page
    for row in scoring.read_csv(ROOT / "forecasts/questions.csv"):
        assert f'<th scope="row">{row["id"]}</th>' in page
    assert "F13-causal" not in page
    assert "Models alone: trend line 58%" in page


def test_site_fixes_backtest_units_and_industrial_axis(tmp_path):
    page = _build_fast(tmp_path)
    assert "570,000" in page
    assert "553,052" in page
    assert "517,385" in page
    assert "570 million" not in page

    import numpy as np

    reg = assumptions.load(ROOT / "assumptions.yaml")
    ind_2035_p90 = float(np.percentile(baseline.run(reg)["industrial"][2035], 90))
    top_tick, _ = site._clean_linear_max(ind_2035_p90)
    assert top_tick >= ind_2035_p90
    assert "2035" in page
    assert "1.5M" in page or "1.5 million" in page
    assert "axis extends to 1.5 million" in page


def test_site_includes_causal_sections_and_datasets(tmp_path):
    page = _build_fast(tmp_path)
    for expected in (
        "Full causal median",
        "Trend-line median",
        "the cost and supply model",
        "Paid autonomous robot-hours",
        "US cost per useful hour vs. wage",
        "What limits humanoid output over time?",
        "When do tasks reach 24-month payback?",
        "Which uncertain inputs move the forecast most?",
        "Research priorities (2035 variance share)",
        "https://github.com/Joe-Heffer/robotics-forecast/issues/10",
        "Switching loops and trade regimes one at a time",
        "No supply limits",
        "Decoupling",
        "Rival model tournament",
        "Published forecasts vs. no change",
        "FAA",
        "CARB",
        "Empirical learning rates",
        "<code>tri: 0.05 / 0.15 / 0.25</code>",
        "What the tests cover",
        "Pooled reliability evidence",
        "Closed-loop discovery in chemistry, materials and biology",
        "Self-driving laboratory (V2) medians and 80% ranges by domain",
        "9 empirical CSV",
    ):
        assert expected in page
    assert "still need broader historical S-curve backtests (issue 16)" not in page
    assert "__BG(" not in page
    assert 'class="heat"' in page

    for filename in (
        "observations.csv",
        "labor_market.csv",
        "deployments.csv",
        "component_bom.csv",
        "supply_chain_capacity.csv",
        "capability_benchmarks.csv",
        "interventions.csv",
        "sdl_observations.csv",
        "sdl_economics.csv",
    ):
        assert f"data/{filename}" in page

    # Ensure embedded JSON parses cleanly
    payload = {}
    for match in re.findall(
        r'<script id="site-data" type="application/json">(.*?)</script>',
        page,
        re.DOTALL,
    ):
        payload |= json.loads(match.replace("<\\/", "</"))
    assert "sensitivity" in payload and "cases" in payload
    assert set(payload["sensitivity"]) == {
        "shipments_2035",
        "paid_hours_2035",
        "us_cost_2035",
        "mtbi_2035",
    }
    assert len(payload["cases"]) >= 10


def test_site_linkifies_multi_url_sources_without_spaces(tmp_path):
    page = _build_fast(tmp_path)
    hrefs = re.findall(r'href="([^"]+)"', page)
    assert hrefs
    for href in hrefs:
        assert " " not in href, f"broken href with whitespace: {href!r}"
    # Verify individual URLs from multi-source entries are present
    assert "https://www.bls.gov/news.release/ecec.t04.htm" in hrefs
    assert (
        "https://ec.europa.eu/eurostat/web/products-eurostat-news/w/ddn-20260331-2"
        in hrefs
    )


def test_site_renders_revision_history_and_resolved_brier(tmp_path):
    proj = tmp_path / "proj"
    proj.mkdir()
    shutil.copy(ROOT / "assumptions.yaml", proj / "assumptions.yaml")
    for d in ("data", "backtests", "forecasts"):
        shutil.copytree(ROOT / d, proj / d)

    with (proj / "forecasts/predictions.csv").open("a", encoding="utf-8") as f:
        f.write(
            "F01,2026-12-30,0.92,2027-12-31,"
            '"Counterpoint reports more than 50,000 humanoids shipped in 2026",'
            "Updated estimate\n"
        )
    with (proj / "forecasts/resolutions.csv").open("a", encoding="utf-8") as f:
        f.write(
            "F01,2027-02-01,2027-02-02,1,https://example.com/report,"
            "Above the threshold.\n"
        )

    page = _build_fast(tmp_path / "out", root=proj)
    assert "1 earlier estimate(s)" in page
    assert "Brier 0.006" in page
    assert "Mean Brier score <strong>0.006</strong>" in page
    assert "https://example.com/report" in page
    # Calibration curve must stay hidden when fewer than 20 questions have resolved
    assert "Calibration curve" not in page


def test_site_includes_scenarios_and_the_explorer(tmp_path):
    page = _build_fast(tmp_path)
    for s in scenarios.SCENARIOS:
        assert s.name in page
    for post in scenarios.SIGNPOSTS:
        assert f"{post.id} · " in page
    for control in explorer.CONTROLS:
        assert f'<label for="x-{control.name}">' in page
        assert f'<select id="x-{control.name}"' in page
    for module in explorer.MODULES:
        source = ROOT / f"src/robotics_forecast/{module}.py"
        assert (tmp_path / f"py/{module}.py").read_bytes() == source.read_bytes()
    inputs = (ROOT / "assumptions.yaml").read_bytes()
    assert (tmp_path / "py/assumptions.yaml").read_bytes() == inputs
    assert (tmp_path / "explorer-worker.js").exists()


def test_calibration_curve_appears_after_twenty_results():
    ids = [f"Q{i}" for i in range(20)]
    predictions = [{"id": k, "date": "2027-01-01", "probability": "0.7"} for k in ids]
    results = [
        {"id": k, "known_on": "2027-02-01", "recorded_on": "2027-02-01", "outcome": o}
        for k, o in zip(ids, "1" * 14 + "0" * 6, strict=True)
    ]
    assert site._calibration_chart(predictions, results[:19]) == ""
    chart = site._calibration_chart(predictions, results)
    assert "Mean forecast 70%, observed 70% (n=20)" in chart


def test_site_pages_are_linked_to_each_other(tmp_path):
    _build_fast(tmp_path)
    pages = {
        p.file: (tmp_path / p.file).read_text(encoding="utf-8") for p in site.PAGES
    }
    ids = {
        name: set(re.findall(r' id="([^"]+)"', text)) for name, text in pages.items()
    }
    for page in site.PAGES:
        text = pages[page.file]
        assert '<html lang="en-GB">' in text
        assert text.count("<h1") == 1
        assert '<a class="skip" href="#main">Skip to content</a>' in text
        assert f'<a href="{page.href}" aria-current="page">' in text
        for anchor, _ in page.sections:
            assert anchor in ids[page.file]
        for href in re.findall(r'href="([^"]+)"', text):
            if href.startswith(("http", "data:")):
                continue
            path, _, anchor = href.partition("#")
            path = path.split("?")[0]
            name = "index.html" if path == "./" else path or page.file
            assert (tmp_path / name).is_file(), href
            if anchor:
                assert anchor in ids[name], href
    # Links into the former single page still arrive.
    assert '"explore": "explorer.html"' in pages["index.html"]
    assert '"inputs": "inputs.html"' in pages["index.html"]
