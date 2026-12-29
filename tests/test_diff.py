import copy
from pathlib import Path

import numpy as np
import yaml

from robotics_forecast import assumptions, baseline, cli, diff

ROOT = Path(__file__).parent.parent


def test_diff_self_is_zero():
    reg = assumptions.load(ROOT / "assumptions.yaml")
    assert diff.changed_inputs(reg, reg) == []
    results = diff.compare(reg, reg)
    assert results
    for d in results:
        assert d.base_p10 == d.head_p10
        assert d.base_p50 == d.head_p50
        assert d.base_p90 == d.head_p90


def test_humanoid_change_does_not_affect_industrial():
    base = assumptions.load(ROOT / "assumptions.yaml")
    head = copy.deepcopy(base)
    head["humanoid"]["median_growth"]["value"][2027] = 2.1
    assert diff.changed_inputs(base, head) == ["humanoid.median_growth"]
    results = diff.compare(base, head)
    industrial_diffs = [d for d in results if d.series == "industrial"]
    humanoid_diffs = [d for d in results if d.series == "humanoid" and d.year >= 2027]
    assert industrial_diffs
    for d in industrial_diffs:
        assert d.base_p10 == d.head_p10
        assert d.base_p50 == d.head_p50
        assert d.base_p90 == d.head_p90
    assert any(d.head_p50 > d.base_p50 for d in humanoid_diffs)


def test_humanoid_input_change_does_not_shift_other_streams():
    base = assumptions.load(ROOT / "assumptions.yaml")
    head = copy.deepcopy(base)
    head["humanoid"]["shipped_q4_2026"]["distribution"] = {
        "type": "triangular",
        "low": 20,
        "mode": 25,
        "high": 35,
    }
    base_paths = baseline.run(base)["humanoid"]
    head_paths = baseline.run(head)["humanoid"]
    np.testing.assert_allclose(
        base_paths[2027] / base_paths[2026],
        head_paths[2027] / head_paths[2026],
        rtol=1e-14,
        atol=0,
    )


def test_diff_formatters_and_cli(tmp_path, capsys):
    base_path = ROOT / "assumptions.yaml"
    head = yaml.safe_load(base_path.read_text(encoding="utf-8"))
    head["humanoid"]["shipped_jan_sep_2026"]["value"] = 45
    head_path = tmp_path / "head.yaml"
    head_path.write_text(yaml.safe_dump(head, sort_keys=False), encoding="utf-8")

    cli.main(["diff", str(base_path), str(head_path)])
    text_out = capsys.readouterr().out
    assert "Assumption impact report (baseline)" in text_out
    assert "humanoid.shipped_jan_sep_2026" in text_out

    cli.main(["diff", str(base_path), str(head_path), "--format", "markdown"])
    md_out = capsys.readouterr().out
    assert "## Assumption impact report (baseline)" in md_out
    assert "| Series | Year |" in md_out
    assert "`humanoid.shipped_jan_sep_2026`" in md_out


def test_legacy_untyped_assumptions_diff_cleanly(tmp_path):
    """Files from before named distributions keep the parameters in ``value``."""
    legacy = yaml.safe_load((ROOT / "assumptions.yaml").read_text(encoding="utf-8"))
    for group, name in (("humanoid", "shipped_q4_2026"), ("industrial", "growth_2026")):
        entry = legacy[group][name]
        spec = entry.pop("distribution")
        entry["value"] = {k: v for k, v in spec.items() if k != "type"}
    legacy_path = tmp_path / "legacy.yaml"
    legacy_path.write_text(yaml.safe_dump(legacy, sort_keys=False), encoding="utf-8")

    legacy_reg = assumptions.load(legacy_path)
    head_reg = assumptions.load(ROOT / "assumptions.yaml")
    assert diff.changed_inputs(legacy_reg, head_reg) == []
    assert "humanoid.shipped_q4_2026" in diff.changed_notes(legacy_reg, head_reg)
    results = diff.compare(legacy_reg, head_reg)
    assert results
    for d in results:
        assert d.base_p10 == d.head_p10
        assert d.base_p50 == d.head_p50
        assert d.base_p90 == d.head_p90


def _causal_registers():
    base = assumptions.load(ROOT / "assumptions.yaml")
    base["samples"] = base["causal_samples"] = 1000
    return base, copy.deepcopy(base)


def test_causal_diff_reports_a_causal_input():
    base, head = _causal_registers()
    assert all(
        (d.base_p10, d.base_p50, d.base_p90) == (d.head_p10, d.head_p50, d.head_p90)
        for d in diff.compare(base, head, model="causal")
    )
    head["causal"]["mtbi_annual_growth"]["value"] = {"p10": 2.4, "p90": 4.8}
    results = diff.compare(base, head, model="causal")
    last = {d.series: d for d in results if d.year == 2035}
    assert last["MTBI (hours)"].head_p50 > last["MTBI (hours)"].base_p50
    text = diff.format_text(results, diff.changed_inputs(base, head), "causal")
    assert "Changed inputs: causal.mtbi_annual_growth\n" in text
    assert "No effect on: industrial (thousands)\n" in text
    assert "nan" not in text and "inf" not in text


def test_settings_and_notes_are_told_apart():
    base, head = _causal_registers()
    head["seed"] = base["seed"] + 1
    head["humanoid"]["slump"]["rationale"] = "Reworded."
    assert diff.changed_inputs(base, head) == ["seed"]
    assert diff.changed_notes(base, head) == ["humanoid.slump"]


def test_format_handles_payback_that_never_comes():
    inf = float("inf")
    row = diff.QuantileDiff("payback", 2030, 5.0, 4.0, 90.0, inf, inf, inf)
    table = diff.format_markdown([row])
    assert "5.00 → 4.00 (Δ -1.00 (-20.0%))" in table
    assert "| 90.0 → never |" in table
    assert "never → never (Δ 0.0)" in table
