from pathlib import Path

from robotics_forecast import scoring, site

ROOT = Path(__file__).parent.parent


def test_site_builds_with_every_prediction(tmp_path):
    page = site.build(ROOT, tmp_path).read_text(encoding="utf-8")
    assert '<html lang="en-GB">' in page
    for row in scoring.read_csv(ROOT / "forecasts/predictions.csv"):
        assert f'<th scope="row">{row["id"]}</th>' in page
    assert "Early work." in page
