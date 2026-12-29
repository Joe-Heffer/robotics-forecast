"""Command line entry point. Run from the repository root."""

import argparse
from pathlib import Path

import numpy as np

from . import assumptions, baseline, scoring, site


def simulate(path: Path | str = "assumptions.yaml") -> None:
    print("Trend-line baseline, thousands of robots a year")
    print(f"{'series':<12}{'year':>6}{'10%':>10}{'50%':>10}{'90%':>10}")
    for name, paths in baseline.run(assumptions.load(path)).items():
        for year, sample in paths.items():
            low, mid, high = np.percentile(sample, [10, 50, 90])
            print(f"{name:<12}{year:>6}{low:>10.0f}{mid:>10.0f}{high:>10.0f}")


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
    elif args.command == "backtest":
        backtest(args.file)
    elif args.command == "build-site":
        print(f"Wrote {site.build('.', args.out)}")
    else:
        score(args.predictions, args.resolutions)
