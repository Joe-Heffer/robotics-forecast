"""Command line entry point. Run from the repository root."""

import argparse
import csv
import json
import os
import sys
from dataclasses import replace
from datetime import date
from pathlib import Path

import numpy as np

from . import (
    analysis,
    assumptions,
    baseline,
    calibration,
    causal,
    diff,
    fitting,
    forecast_log,
    history,
    publish,
    reports,
    scenarios,
    scoring,
    sdl,
    site,
    translate,
)


def simulate(path: Path | str = "assumptions.yaml") -> None:
    print("Trend-line baseline, thousands of robots a year")
    print(f"{'series':<12}{'year':>6}{'10%':>10}{'50%':>10}{'90%':>10}")
    for name, paths in baseline.run(assumptions.load(path)).items():
        for year, sample in paths.items():
            low, mid, high = np.percentile(sample, [10, 50, 90])
            print(f"{name:<12}{year:>6}{low:>10.0f}{mid:>10.0f}{high:>10.0f}")


def validate(
    assumptions_path: Path | str = "assumptions.yaml",
    observations_path: Path | str | None = None,
    stale_days: int = assumptions.DEFAULT_STALE_DAYS,
) -> None:
    try:
        warnings_list = assumptions.validate(
            assumptions_path, observations_path, stale_days=stale_days
        )
        register = assumptions.load(assumptions_path)
        causal.check(register)
        sdl.check(register)
        folder = Path(assumptions_path).parent / "backtests"
        if (folder / history.HISTORY).exists():
            history.load_forecasts(history.load(folder), folder)
        scenarios.load_records(Path(assumptions_path).parent)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
    in_gha = os.environ.get("GITHUB_ACTIONS") == "true"
    for msg in warnings_list:
        if in_gha:
            print(f"::warning::{msg}")
        else:
            print(f"WARNING: {msg}", file=sys.stderr)
    print(f"Validation passed ({len(warnings_list)} warning(s)).")


def run_diff(
    base_path: Path | str,
    head_path: Path | str,
    model: str = "baseline",
    fmt: str = "text",
) -> None:
    base_reg = assumptions.load(base_path)
    head_reg = assumptions.load(head_path)
    changed = diff.changed_inputs(base_reg, head_reg)
    notes = diff.changed_notes(base_reg, head_reg)
    results = diff.compare(base_reg, head_reg, model=model)
    if fmt == "markdown":
        print(diff.format_markdown(results, changed, model, notes))
    else:
        print(diff.format_text(results, changed, model, notes))


def _show(value: float | None, width: int = 9) -> str:
    if value is None or not np.isfinite(value):
        return f"{'never':>{width}}"
    digits = 0 if abs(value) >= 100 else 1 if abs(value) >= 10 else 2
    return f"{value:>{width}.{digits}f}"


def simulate_causal(args: argparse.Namespace) -> None:
    register = assumptions.load(args.assumptions)
    if args.supply_only:
        loops = causal.SUPPLY_ONLY
    else:
        loops = causal.Loops(capital=args.capital)
    loops = replace(causal.without(loops, args.off), time_trend=args.time_trend)
    if args.cutoff and not args.fit:
        raise ValueError("--cutoff needs --fit")
    overrides = causal.regime(register, args.policy)
    result = causal.simulate(register, loops, args.samples, overrides)
    if args.supply_only and loops == causal.SUPPLY_ONLY and not args.fit:
        result = calibration.widen(result)
    if args.fit:
        result = fitting.fit(register, result, args.cutoff).result
    if args.format == "table":
        print_causal(result)
        return
    rows = analysis.summary(result)
    if args.format == "json":
        json.dump(rows, sys.stdout, indent=1)
        print()
        return
    names = ["metric", "year", "region", "type", "task", "limit", "unit"]
    names += ["p10", "p50", "p90", "share"]
    writer = csv.DictWriter(sys.stdout, names, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


def print_causal(result: causal.Result) -> None:
    r, mobile = result, len(causal.MOBILE)
    hours = r.paid_hours[..., :mobile].sum(axis=(2, 3))
    tables = [
        ("Humanoid shipments, all uses (thousands)", r.humanoid_shipments),
        (
            "Humanoids for factories and warehouses, worldwide (thousands)",
            r.humanoid_shipments - r.other_shipments,
        ),
        ("Humanoids for all other uses (thousands)", r.other_shipments),
        (
            "Industrial installations (thousands), copied from the baseline",
            r.industrial_installations,
        ),
        ("Paid autonomous hours, mobile robots (millions)", hours),
        ("MTBI (operating hours) *", r.mtbi[:, :, 0, 0]),
        ("H95 (operating hours) *", r.mtbi[:, :, 0, 0] * causal.H95_FACTOR),
        ("Supervision (minutes per operating hour) *", r.supervision[:, :, 0, 0]),
    ]
    for i, region in enumerate(causal.REGIONS):
        units = r.v1_units[:, :, i, :mobile].sum(axis=2)
        tables += [
            (f"{region}: mobile robots for V1 uses (thousands)", units),
            (f"{region}: cost per useful hour (US$) *", r.cost[:, :, i, 0, 0]),
            (f"{region}: payback (months) *", r.payback[:, :, i, 0, 0]),
        ]
    tables += [
        ("Humanoid production cost (US$)", r.production_cost[:, :, 0]),
        (
            "Component ceiling (thousand humanoids)",
            analysis.component_ceiling(r),
        ),
    ]
    print("Causal model. * is a humanoid handling totes.")
    for title, sample in tables:
        print(f"\n{title}")
        print("      " + "".join(f"{year:>9}" for year in causal.YEARS))
        for label, line in zip(
            ("10%", "50%", "90%"), analysis.quantiles(sample), strict=True
        ):
            print(f"{label:>6}" + "".join(_show(x) for x in line))
    print("\nWhat limits humanoid output (share of runs, worldwide)")
    print(" " * 14 + "".join(f"{year:>6}" for year in causal.YEARS))
    shares = analysis.binding_shares(r.binding_world)
    for i, limit in enumerate(causal.LIMITS):
        print(f"{limit:<14}" + "".join(f"{x:>6.0%}" for x in shares[:, i]))


def compare(path: Path | str, samples: int | None) -> None:
    print("Median results. Robots in thousands, paid hours in millions.")
    print("Shift is the Kolmogorov-Smirnov distance from the default, the larger of")
    print(f"2030 and 2035. Below {analysis.MATERIAL_DISTANCE} is not material.")
    print("Units are mobile robots for V1 uses, 2026-35, and their shift is the")
    print("largest of the three regions. 10k is the first year in")
    print("which the median passes 10,000 (- if none).\n")
    print(
        f"{'':<20}{'ships':>8}{'ships':>8}{'shift':>7}{'hours':>8}{'hours':>8}{'shift':>7}"
        f"{'China':>7}{'units':>8}{'units':>8}{'units':>8}{'shift':>7}{'10k':>6}{'10k':>6}{'10k':>6}"
    )
    print(
        f"{'case':<20}{'2030':>8}{'2035':>8}{'':>7}{'2030':>8}{'2035':>8}{'':>7}"
        f"{'share':>7}{'China':>8}{'US':>8}{'Europe':>8}{'':>7}{'China':>6}{'US':>6}{'Eur':>6}"
    )
    for row in analysis.compare(assumptions.load(path), samples):
        print(
            f"{row['case']:<20}{row['shipments_2030']:>8.0f}"
            f"{row['shipments_2035']:>8.0f}{row['distance_shipments']:>7.2f}"
            f"{row['paid_hours_2030']:>8.0f}{row['paid_hours_2035']:>8.0f}{row['distance_hours']:>7.2f}"
            f"{row['china_share']:>7.0%}"
            + "".join(f"{row[f'{x}_units']:>8.0f}" for x in causal.REGIONS)
            + f"{row['distance_regions']:>7.2f}"
            + "".join(f"{row[f'{x}_10k_year'] or '-':>6}" for x in causal.REGIONS)
        )


def parity(path: Path | str, samples: int | None, policy: str | None) -> None:
    register = assumptions.load(path)
    overrides = causal.regime(register, policy)
    rows = analysis.parity(causal.simulate(register, n=samples, overrides=overrides))
    print(f"Share of runs in which payback has reached {analysis.PARITY_MONTHS} months")
    print("Year is when half of runs have reached it (- if not by 2035).\n")
    years = (2028, 2030, 2032, 2035)
    print(
        f"{'region':<9}{'type':<20}{'task':<18}{'year':>6}"
        + "".join(f"{year:>7}" for year in years)
    )
    for row in rows:
        print(
            f"{row['region']:<9}{row['type']:<20}{row['task']:<18}"
            f"{row['year'] or '-':>6}"
            + "".join(f"{row['shares'][year]:>7.0%}" for year in years)
        )


def sensitivity(
    path: Path | str,
    samples: int | None,
    top: int,
    fmt: str = "text",
    by: str = "mean",
    fixed: bool = False,
) -> None:
    register = assumptions.load(path)
    print(reports.sensitivity(register, samples, top, fmt, by, fixed))


def show_scenarios(path: Path | str, samples: int | None, fmt: str) -> None:
    register = assumptions.load(path)
    records = scenarios.load_records(Path(path).parent)
    summary = scenarios.summarise(causal.simulate(register, n=samples), records)
    print(reports.scenarios(summary, fmt))


def run_publish(check: bool) -> None:
    if not check:
        print("Wrote " + ", ".join(publish.write()))
        return
    stale = publish.outdated()
    if stale:
        print(
            "ERROR: out of date: "
            + ", ".join(stale)
            + ". Run `uv run robotics-forecast publish` and commit the result.",
            file=sys.stderr,
        )
        raise SystemExit(1)
    print("Generated pages are up to date.")


def backtest(path: Path | str) -> None:
    """Errors in one published forecast."""
    rows = scoring.read_csv(path)
    for label, column in (
        ("IFR 2022 forecast", "forecast"),
        ("No change", "last_known"),
    ):
        error = scoring.mean_absolute_percentage_error(rows, column)
        print(f"{label:<20}mean absolute error {error:.1%}")


def score(folder: Path | str = "forecasts") -> None:
    print(reports.score(forecast_log.load(folder)))


def coverage(folder: Path | str = "forecasts") -> None:
    print("Questions by topic and time from first forecast to due date")
    print(f"\n{'topic':<30}" + "".join(f"{h:>8}" for h in forecast_log.HORIZONS))
    for topic, cells in forecast_log.coverage(forecast_log.load(folder)).items():
        print(
            f"{forecast_log.TOPICS[topic]:<30}"
            + "".join(f"{len(ids) or '-':>8}" for ids in cells.values())
        )


def propose(args: argparse.Namespace) -> None:
    """Show each model's answers beside the log. Nothing is written."""
    log = forecast_log.load(args.forecasts)
    asked = {row["id"]: row for row in forecast_log.open_questions(log)}
    rows = [
        r
        for r in translate.answers(assumptions.load(args.assumptions), args.samples)
        if r["id"] in asked
    ]
    if args.rows:
        version = translate.version()
        writer = csv.writer(sys.stdout, lineterminator="\n")
        day = forecast_log.today().isoformat()
        direct = [r for r in rows if r["direct"]]
        for r in direct:
            q = asked[r["id"]]
            reason = f"{translate.MODELS[r['model']]}, unadjusted"
            writer.writerow(
                (f"{r['id']}-{r['model']}", day, f"{r['probability']:.2f}")
                + (q["resolves_by"], q["question"], reason)
            )
        print()
        for r in direct:
            basis = "Share of runs that answer yes, kept between 0.01 and 0.99"
            writer.writerow(
                (f"{r['id']}-{r['model']}", day, "model")
                + (translate.MODELS[r["model"]], f"{r['model']} {version}", basis)
            )
        return
    print("Share of runs that answer yes, beside the judged forecast in the log.")
    print("Related figures are context: the question also needs someone to publish.")
    print("* marks the model chosen for that output in docs/decision-record.md.\n")
    print(f"{'id':<6}{'model':<10}{'model says':>11}{'logged':>8}  note")
    for r in rows:
        logged = float(asked[r["id"]]["probability"])
        note = "" if r["direct"] else f"Related: {r['note']}"
        model = r["model"] + ("*" if r["default"] else "")
        print(f"{r['id']:<6}{model:<10}{r['share']:>11.1%}{logged:>8.0%}  {note}")


def check_log(
    folder: Path | str, base: str | None, since: str | None, audit: bool = False
) -> None:
    try:
        found = forecast_log.history_errors(folder, base, since) if base else []
        found += forecast_log.audit(folder) if audit else []
        found += forecast_log.errors(forecast_log.load(folder))
    except (OSError, ValueError) as error:
        found = [str(error)]
    if found:
        for message in found:
            print(f"ERROR: {message}", file=sys.stderr)
        raise SystemExit(1)
    print("The forecast log is valid.")


def due(args: argparse.Namespace) -> None:
    log = forecast_log.load(args.forecasts)
    now = args.today or forecast_log.today()
    overdue, soon = forecast_log.due(log, now, args.days)
    print(f"# Forecast log on {now}")
    for title, rows in (
        ("Overdue", overdue),
        (f"Due within {args.days} days", soon),
    ):
        print(f"\n## {title}\n")
        for row in rows:
            print(f"* {row['id']}, due {row['resolves_by']}: {row['question']}")
        if not rows:
            print("None.")
    answers = translate.answers(assumptions.load(), 10_000)
    gaps = forecast_log.divergences(log, answers)
    print(f"\n## A model differs by {forecast_log.MATERIAL_GAP:.0%} or more\n")
    for row, models in gaps:
        logged = float(row["probability"])
        said = ", ".join(
            f"{translate.MODELS[m['model']].lower()} {m['probability']:.0%}"
            for m in models
        )
        print(f"* {row['id']}: logged {logged:.0%}, {said}. {row['question']}")
    if not gaps:
        print("None.")
    if overdue and args.strict:
        raise SystemExit(1)


def _print_sdl_comparison(title: str, comp: dict) -> None:
    print(title)
    print(f"{'metric':<24}{'base p50':>12}{'alt p50':>12}{'change':>10}{'KS':>8}")
    for name, row in comp["metrics"].items():
        print(
            f"{name:<24}{_show(row['base_p50'], 12)}{_show(row['alt_p50'], 12)}"
            f"{row['pct_change']:>+9.1f}%{row['ks_distance']:>8.3f}"
        )
    verdict = "material" if comp["material"] else "not material"
    print(
        f"\nMax KS distance: {comp['max_ks_distance']:.3f} "
        f"(threshold {analysis.MATERIAL_DISTANCE:.2f}: {verdict})"
    )


def _print_sdl_table(result: sdl.SDLResult, domain: str) -> None:
    domains = sdl.DOMAINS if domain == "all" else (domain,)
    shares = sdl.binding_shares(result.binding)
    print("Self-driving laboratories (V2 causal submodel)")
    for dom in domains:
        d = sdl.DOMAINS.index(dom)
        print(f"\n=== Domain: {dom} ===")
        for title, sample in (
            ("Lab MTBI (operating hours)", result.lab_mtbi[:, :, d]),
            (
                "Unattended horizon H95 (operating hours)",
                result.unattended_horizon[:, :, d],
            ),
            (
                "Validated throughput (E1 exp/week/cell)",
                result.validated_throughput[:, :, d],
            ),
            (
                "Cost per validated experiment (2026 US$)",
                result.cost_per_experiment[:, :, d],
            ),
            ("Loop time (hours)", result.loop_hours[:, :, d].sum(axis=-1)),
            ("Leverage (E1 exp/week/FTE)", result.leverage[:, :, d]),
        ):
            print(f"\n{title}")
            print("      " + "".join(f"{year:>9}" for year in sdl.YEARS))
            for label, line in zip(
                ("10%", "50%", "90%"), analysis.quantiles(sample), strict=True
            ):
                print(f"{label:>6}" + "".join(_show(x) for x in line))
        print(f"\nBinding bottleneck share ({dom})")
        print(" " * 16 + "".join(f"{year:>6}" for year in sdl.YEARS))
        for b, name in enumerate(sdl.BOTTLENECKS):
            print(f"{name:<16}" + "".join(f"{x:>6.0%}" for x in shares[:, d, b]))
    print("\nInstalled commercial/national-lab SDL cells (median)")
    print(f"{'sector':<22}" + "".join(f"{year:>7}" for year in sdl.YEARS))
    med_cells = analysis.quantiles(result.installed_cells, at=(0.5,))[0]
    for s, sec in enumerate(sdl.SECTORS):
        print(
            f"{sec:<22}"
            + "".join(f"{med_cells[y, s]:>7.0f}" for y in range(len(sdl.YEARS)))
        )


def run_sdl(args: argparse.Namespace) -> None:
    if args.no_feedback and not args.coupled:
        raise ValueError("--no-feedback needs --coupled")
    if args.domain != "all" and (args.coupled or args.gate_test):
        raise ValueError("--domain applies only to the standalone SDL model")
    register = assumptions.load(args.assumptions)
    if args.gate_test:
        payload = sdl.gate_test(register, n=args.samples)
        if args.format == "json":
            json.dump(payload, sys.stdout, indent=1)
            print()
            return
        if args.format == "csv":
            fields = ["metric", "base_p50", "alt_p50", "pct_change", "ks_distance"]
            writer = csv.DictWriter(sys.stdout, fields, lineterminator="\n")
            writer.writeheader()
            for name, row in payload["metrics"].items():
                writer.writerow({"metric": name, **row})
            return
        _print_sdl_comparison(
            f"SDL Gate Test: best-case hardware shock from {payload['start_year']} "
            "(vs V1 default)\n",
            payload,
        )
        return
    if args.coupled:
        coupled = sdl.simulate_coupled(
            register, feedback=not args.no_feedback, n=args.samples
        )
        if args.format == "json":
            payload = {
                "feedback_enabled": coupled.feedback_enabled,
                "comparison": coupled.comparison,
                "sdl": sdl.summary(coupled.sdl),
            }
            json.dump(payload, sys.stdout, indent=1)
            print()
            return
        if args.format == "csv":
            fields = ["metric", "base_p50", "alt_p50", "pct_change", "ks_distance"]
            writer = csv.DictWriter(sys.stdout, fields, lineterminator="\n")
            writer.writeheader()
            for name, row in coupled.comparison["metrics"].items():
                writer.writerow({"metric": name, **row})
            return
        mode = "ON" if coupled.feedback_enabled else "OFF"
        _print_sdl_comparison(
            f"Coupled V1+V2 simulation (recursive SDL feedback: {mode})\n",
            coupled.comparison,
        )
        return
    result = sdl.simulate(register, n=args.samples)
    if args.format == "table":
        _print_sdl_table(result, args.domain)
        return
    rows = sdl.summary(result)
    if args.domain != "all":
        rows = [row for row in rows if row["domain"] == args.domain]
    if args.format == "json":
        json.dump(rows, sys.stdout, indent=1)
        print()
        return
    names = ["metric", "year", "domain", "sector", "bottleneck", "unit"]
    names += ["p10", "p50", "p90", "share"]
    writer = csv.DictWriter(sys.stdout, names, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


def _positive(text: str) -> int:
    value = int(text)
    if value <= 0:
        raise argparse.ArgumentTypeError("must be positive")
    return value


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="robotics-forecast", description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    sim_parser = subparsers.add_parser(
        "simulate", help="Run a model and print quantiles"
    )
    sim_parser.add_argument(
        "--assumptions",
        default="assumptions.yaml",
        help="Path to the assumptions YAML file",
    )

    sim_parser.add_argument(
        "--model", choices=("baseline", "causal"), default="baseline"
    )
    options = sim_parser.add_argument_group("causal model only")
    options.add_argument("--samples", type=_positive, help="Number of runs")
    options.add_argument(
        "--off",
        nargs="+",
        choices=("data", "cost", "capital"),
        default=[],
        help="Switch off feedback loops",
    )
    options.add_argument(
        "--capital",
        choices=("loop", "random", "off"),
        default="random",
        help="Funding: responds to shipments, one random slump, or constant",
    )
    options.add_argument(
        "--supply-only",
        action="store_true",
        help="Costs and supply limits only, with capability held at 2026",
    )
    options.add_argument(
        "--time-trend",
        action="store_true",
        help="Credit part of past cost falls to time instead of output",
    )
    options.add_argument("--policy", help="Policy regime from the assumptions file")
    options.add_argument(
        "--fit", action="store_true", help="Weight runs by how well they match history"
    )
    options.add_argument(
        "--cutoff", type=date.fromisoformat, help="With --fit, as for the fit command"
    )
    options.add_argument("--format", choices=("table", "json", "csv"), default="table")

    for name, text in (
        ("compare", "Switch loops and policies one at a time"),
        ("parity", "Show which tasks pay back first, by region and robot type"),
        ("sensitivity", "Rank the uncertain inputs of the causal model"),
        ("fit", "Match the causal model to history and report the effect"),
    ):
        sub = subparsers.add_parser(name, help=text)
        sub.add_argument("--assumptions", default="assumptions.yaml")
        sub.add_argument(
            "--samples",
            type=_positive,
            # Enough for medians, since every case shares the same draws.
            default=10_000 if name == "compare" else None,
        )
        if name == "sensitivity":
            sub.add_argument("--top", type=_positive, default=10)
            sub.add_argument(
                "--by",
                choices=("mean", *analysis.MEASURES),
                default="mean",
                help="Rank by one measure, or by the average of all four",
            )
            sub.add_argument(
                "--fixed",
                action="store_true",
                help="Also move each fixed input by 10%% (takes about 20 seconds)",
            )
            sub.add_argument("--format", choices=reports.FORMATS, default="text")
        if name == "fit":
            sub.add_argument(
                "--cutoff",
                type=date.fromisoformat,
                help="Use only evidence public by this date, YYYY-MM-DD",
            )
            sub.add_argument("--format", choices=reports.FORMATS, default="text")
        if name == "parity":
            sub.add_argument("--policy", help="Policy regime from the assumptions file")

    val_parser = subparsers.add_parser(
        "validate", help="Validate the inputs and check that both models run on them"
    )
    val_parser.add_argument(
        "--assumptions",
        default="assumptions.yaml",
        help="Path to the assumptions YAML file",
    )
    val_parser.add_argument(
        "--observations",
        default=None,
        help=(
            "Path to the observations CSV file "
            "(default: <assumptions dir>/data/observations.csv)"
        ),
    )
    val_parser.add_argument(
        "--stale-days",
        type=int,
        default=assumptions.DEFAULT_STALE_DAYS,
        help="Age in days after which measured inputs emit a staleness warning",
    )

    diff_parser = subparsers.add_parser(
        "diff", help="Compare quantile outputs for two assumptions files"
    )
    diff_parser.add_argument("base", help="Path to the base assumptions YAML file")
    diff_parser.add_argument("head", help="Path to the head assumptions YAML file")
    diff_parser.add_argument(
        "--model",
        default="baseline",
        choices=sorted(diff.MODELS),
        help="Model to run for the comparison",
    )
    diff_parser.add_argument(
        "--format",
        dest="fmt",
        default="text",
        choices=("text", "markdown"),
        help="Output format",
    )

    for name, text in (
        ("backtest", "Test the rival models on past series"),
        ("tournament", "Apply the decision rule, and compare runs to 2035"),
    ):
        sub = subparsers.add_parser(name, help=text)
        sub.add_argument("--assumptions", default="assumptions.yaml")
        sub.add_argument("--data", default="backtests", help="Folder of past series")
        sub.add_argument("--format", choices=reports.FORMATS, default="text")
        if name == "backtest":
            sub.add_argument("--file", help="Only score one published forecast file")
        else:
            sub.add_argument(
                "--samples", type=_positive, default=10_000, help="Forward runs"
            )

    pool_parser = subparsers.add_parser(
        "pool-mtbi", help="Estimate MTBI from published hours and interventions"
    )
    pool_parser.add_argument("--assumptions", default="assumptions.yaml")
    pool_parser.add_argument("--data", default="data", help="Folder of datasets")
    pool_parser.add_argument("--format", choices=reports.FORMATS, default="text")

    scenario_parser = subparsers.add_parser(
        "scenarios", help="Show scenario probabilities and what would move them"
    )
    scenario_parser.add_argument("--assumptions", default="assumptions.yaml")
    scenario_parser.add_argument("--samples", type=_positive)
    scenario_parser.add_argument("--format", choices=reports.FORMATS, default="text")

    publish_parser = subparsers.add_parser(
        "publish", help="Regenerate scenarios/ and the list of open unknowns"
    )
    publish_parser.add_argument(
        "--check", action="store_true", help="Fail if a page is out of date"
    )

    for name, text in (
        ("score", "Score resolved questions against models and outside forecasts"),
        ("coverage", "Count questions by topic and horizon"),
        ("propose", "Show what the models say about questions in the log"),
    ):
        sub = subparsers.add_parser(name, help=text)
        sub.add_argument("--forecasts", default="forecasts", help="Log folder")
        if name == "propose":
            sub.add_argument("--assumptions", default="assumptions.yaml")
            sub.add_argument("--samples", type=_positive, help="Causal model runs")
            sub.add_argument(
                "--rows",
                action="store_true",
                help="Print rows for predictions.csv, then for provenance.csv",
            )

    log_parser = subparsers.add_parser(
        "check-log", help="Check the forecast log for errors and altered rows"
    )
    log_parser.add_argument("--forecasts", default="forecasts", help="Log folder")
    log_parser.add_argument("--base", help="Commit whose rows must be unchanged")
    log_parser.add_argument(
        "--since", help="Commit whose date is the earliest allowed for new rows"
    )
    log_parser.add_argument(
        "--audit", action="store_true", help="Also compare with every earlier version"
    )

    due_parser = subparsers.add_parser(
        "due", help="List questions to resolve, and forecasts to reconsider"
    )
    due_parser.add_argument("--forecasts", default="forecasts", help="Log folder")
    due_parser.add_argument("--days", type=_positive, default=90)
    due_parser.add_argument("--today", type=date.fromisoformat, help="YYYY-MM-DD")
    due_parser.add_argument(
        "--strict", action="store_true", help="Fail if any question is overdue"
    )

    site_parser = subparsers.add_parser("build-site", help="Build the static site")
    site_parser.add_argument("--out", default="_site", help="Output directory")
    site_parser.add_argument(
        "--samples",
        type=_positive,
        help="Override causal sample count when building the site",
    )

    sdl_parser = subparsers.add_parser(
        "sdl",
        help="Run the V2 SDL submodel, gate test, or coupled V1+V2 run",
    )
    sdl_parser.add_argument("--assumptions", default="assumptions.yaml")
    sdl_parser.add_argument("--samples", type=_positive, help="Number of runs")
    sdl_parser.add_argument(
        "--domain",
        choices=("all", *sdl.DOMAINS),
        default="all",
        help="Filter standalone SDL output to one domain",
    )
    sdl_mode = sdl_parser.add_mutually_exclusive_group()
    sdl_mode.add_argument(
        "--coupled",
        action="store_true",
        help="Run coupled V1+V2 simulation comparing recursive feedback on vs off",
    )
    sdl_parser.add_argument(
        "--no-feedback",
        action="store_true",
        help="Disable recursive hardware feedback when running --coupled",
    )
    sdl_mode.add_argument(
        "--gate-test",
        action="store_true",
        help="Run the Issue #6 best-case hardware shock gate test on V1",
    )
    sdl_parser.add_argument(
        "--format", choices=("table", "json", "csv"), default="table"
    )

    args = parser.parse_args(argv)
    if args.command == "simulate":
        if args.model == "causal":
            try:
                simulate_causal(args)
            except ValueError as error:
                parser.error(str(error))
        else:
            changed = args.samples or args.off or args.supply_only or args.policy
            changed = (
                changed
                or args.time_trend
                or args.fit
                or args.cutoff
                or args.capital != "random"
            )
            if changed or args.format != "table":
                sim_parser.error("these options need --model causal")
            simulate(args.assumptions)
    elif args.command == "compare":
        compare(args.assumptions, args.samples)
    elif args.command == "parity":
        try:
            parity(args.assumptions, args.samples, args.policy)
        except ValueError as error:
            parser.error(str(error))
    elif args.command == "sensitivity":
        sensitivity(
            args.assumptions, args.samples, args.top, args.format, args.by, args.fixed
        )
    elif args.command == "fit":
        register = assumptions.load(args.assumptions)
        try:
            print(reports.fit(register, args.samples, args.cutoff, args.format))
        except ValueError as error:
            parser.error(str(error))
    elif args.command == "validate":
        validate(args.assumptions, args.observations, args.stale_days)
    elif args.command == "diff":
        run_diff(args.base, args.head, args.model, args.fmt)
    elif args.command == "backtest":
        if args.file:
            backtest(args.file)
        else:
            register = assumptions.load(args.assumptions)
            print(reports.backtest(register, args.data, args.format))
    elif args.command == "tournament":
        register = assumptions.load(args.assumptions)
        print(reports.tournament(register, args.data, args.samples, args.format))
    elif args.command == "pool-mtbi":
        register = assumptions.load(args.assumptions)
        print(reports.pool_mtbi(register, args.data, args.format))
    elif args.command == "scenarios":
        try:
            show_scenarios(args.assumptions, args.samples, args.format)
        except ValueError as error:
            parser.error(str(error))
    elif args.command == "publish":
        run_publish(args.check)
    elif args.command == "sdl":
        try:
            run_sdl(args)
        except ValueError as error:
            parser.error(str(error))
    elif args.command == "check-log":
        if args.since and not args.base:
            log_parser.error("--since needs --base")
        check_log(args.forecasts, args.base, args.since, args.audit)
    elif args.command == "due":
        due(args)
    elif args.command == "build-site":
        print(f"Wrote {site.build('.', args.out, causal_samples=args.samples)}")
    elif args.command == "propose":
        try:
            propose(args)
        except ValueError as error:
            parser.error(str(error))
    elif args.command == "coverage":
        coverage(args.forecasts)
    else:
        score(args.forecasts)
