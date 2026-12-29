"""Command line entry point. Run from the repository root."""

import argparse
import os
import sys
from pathlib import Path

import numpy as np

from . import assumptions, baseline, diff, scoring, site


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
    results = diff.compare(base_reg, head_reg, model=model)
    if fmt == "markdown":
        print(diff.format_markdown(results, changed=changed, model=model))
    else:
        print(diff.format_text(results, changed=changed, model=model))


def backtest(path: Path | str = "backtests/ifr_2022_forecast.csv") -> None:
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


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="robotics-forecast", description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    sim_parser = subparsers.add_parser("simulate", help="Run baseline quantiles")
    sim_parser.add_argument(
        "--assumptions",
        default="assumptions.yaml",
        help="Path to the assumptions YAML file",
    )

    val_parser = subparsers.add_parser(
        "validate", help="Validate assumptions, observations, and provenance links"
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

    bt_parser = subparsers.add_parser(
        "backtest", help="Report errors in past published forecasts"
    )
    bt_parser.add_argument(
        "--file",
        default="backtests/ifr_2022_forecast.csv",
        help="Path to the backtest CSV file",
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

    args = parser.parse_args(argv)
    if args.command == "simulate":
        simulate(args.assumptions)
    elif args.command == "validate":
        validate(args.assumptions, args.observations, args.stale_days)
    elif args.command == "diff":
        run_diff(args.base, args.head, args.model, args.fmt)
    elif args.command == "backtest":
        backtest(args.file)
    elif args.command == "build-site":
        print(f"Wrote {site.build('.', args.out)}")
    else:
        score(args.predictions, args.resolutions)
