"""Command line entry point. Run from the repository root."""

import argparse
import csv
import json
import os
import sys
from pathlib import Path

import numpy as np

from . import (
    analysis,
    assumptions,
    baseline,
    causal,
    diff,
    history,
    reports,
    scoring,
    sdl,
    site,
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
    loops = causal.without(loops, args.off)
    overrides = causal.regime(register, args.policy)
    result = causal.simulate(register, loops, args.samples, overrides)
    if args.fit:
        result = analysis.fit(register, result).result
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
        f"{'':<20}{'ships':>8}{'ships':>8}{'shift':>7}{'hours':>8}{'shift':>7}"
        f"{'China':>7}{'units':>8}{'units':>8}{'units':>8}{'shift':>7}{'10k':>6}{'10k':>6}{'10k':>6}"
    )
    print(
        f"{'case':<20}{'2030':>8}{'2035':>8}{'':>7}{'2035':>8}{'':>7}"
        f"{'share':>7}{'China':>8}{'US':>8}{'Europe':>8}{'':>7}{'China':>6}{'US':>6}{'Eur':>6}"
    )
    for row in analysis.compare(assumptions.load(path), samples):
        print(
            f"{row['case']:<20}{row['shipments_2030']:>8.0f}"
            f"{row['shipments_2035']:>8.0f}{row['distance_shipments']:>7.2f}"
            f"{row['paid_hours_2035']:>8.0f}{row['distance_hours']:>7.2f}"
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


def fit(path: Path | str, samples: int | None) -> None:
    register = assumptions.load(path)
    before = causal.simulate(register, n=samples)
    after = analysis.fit(register, before)
    runs = len(after.index)
    print(f"Effective runs after the 2026 check: {after.effective_runs:.0f} of {runs}")
    print(f"\n{'result (10%, 50%, 90%)':<26}{'before':^27}{'after':^27}")
    old, new = analysis.outcomes(before), analysis.outcomes(after.result)
    for name in old:
        cells = [_show(x) for o in (old, new) for x in analysis.quantiles(o[name])]
        print(f"{name:<26}" + "".join(cells))
    print("\nInputs the check changes most (shift is the Kolmogorov-Smirnov distance)")
    print(f"{'input':<26}{'before':^27}{'after':^27}{'shift':>7}")
    for row in after.narrowed[:8]:
        cells = [_show(x) for x in row["before"] + row["after"]]
        print(f"{row['input']:<26}" + "".join(cells) + f"{row['distance']:>7.2f}")
    left = sum(r["distance"] < analysis.MATERIAL_DISTANCE for r in after.narrowed)
    print(f"\n{left} of {len(after.narrowed)} uncertain inputs are left as judgement.")


def backtest(path: Path | str) -> None:
    """Errors in one published forecast."""
    rows = scoring.read_csv(path)
    for label, column in (
        ("IFR 2022 forecast", "forecast"),
        ("No change", "last_known"),
    ):
        error = scoring.mean_absolute_percentage_error(rows, column)
        print(f"{label:<20}mean absolute error {error:.1%}")


def score(
    predictions: Path | str = "forecasts/predictions.csv",
    resolutions: Path | str = "forecasts/resolutions.csv",
) -> None:
    scores = scoring.score(
        scoring.read_csv(predictions),
        scoring.read_csv(resolutions),
    )
    if not scores:
        print("No predictions have resolved yet.")
        return
    for key, value in scores.items():
        print(f"{key}: {value:.3f}")
    print(
        f"Mean Brier score: {sum(scores.values()) / len(scores):.3f} (n={len(scores)})"
    )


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
    options.add_argument("--policy", help="Policy regime from the assumptions file")
    options.add_argument(
        "--fit", action="store_true", help="Drop runs that contradict 2026"
    )
    options.add_argument("--format", choices=("table", "json", "csv"), default="table")

    for name, text in (
        ("compare", "Switch loops and policies one at a time"),
        ("parity", "Show which tasks pay back first, by region and robot type"),
        ("sensitivity", "Rank the uncertain inputs of the causal model"),
        ("fit", "Check the causal model against 2026 and report the effect"),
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

    score_parser = subparsers.add_parser(
        "score", help="Compute Brier scores for resolved predictions"
    )
    score_parser.add_argument(
        "--predictions",
        default="forecasts/predictions.csv",
        help="Path to predictions CSV",
    )
    score_parser.add_argument(
        "--resolutions",
        default="forecasts/resolutions.csv",
        help="Path to resolutions CSV",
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
            changed = changed or args.fit or args.capital != "random"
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
        fit(args.assumptions, args.samples)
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
    elif args.command == "sdl":
        try:
            run_sdl(args)
        except ValueError as error:
            parser.error(str(error))
    elif args.command == "build-site":
        print(f"Wrote {site.build('.', args.out, causal_samples=args.samples)}")
    else:
        score(args.predictions, args.resolutions)
