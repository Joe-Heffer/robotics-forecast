"""Command line entry point. Run from the repository root."""

import argparse

import numpy as np

from . import assumptions, baseline, scoring


def simulate() -> None:
    print("Trend-line baseline, thousands of robots a year")
    print(f"{'series':<12}{'year':>6}{'10%':>10}{'50%':>10}{'90%':>10}")
    for name, paths in baseline.run(assumptions.load()).items():
        for year, sample in paths.items():
            low, mid, high = np.percentile(sample, [10, 50, 90])
            print(f"{name:<12}{year:>6}{low:>10.0f}{mid:>10.0f}{high:>10.0f}")


def backtest() -> None:
    rows = scoring.read_csv("backtests/ifr_2022_forecast.csv")
    for label, column in (
        ("IFR 2022 forecast", "forecast"),
        ("No change", "last_known"),
    ):
        error = scoring.mean_absolute_percentage_error(rows, column)
        print(f"{label:<20}mean absolute error {error:.1%}")


def score() -> None:
    scores = scoring.score(
        scoring.read_csv("forecasts/predictions.csv"),
        scoring.read_csv("forecasts/resolutions.csv"),
    )
    if not scores:
        print("No predictions have resolved yet.")
        return
    for key, value in scores.items():
        print(f"{key}: {value:.3f}")
    print(
        f"Mean Brier score: {sum(scores.values()) / len(scores):.3f} (n={len(scores)})"
    )


def main() -> None:
    commands = {"simulate": simulate, "backtest": backtest, "score": score}
    parser = argparse.ArgumentParser(prog="robotics-forecast", description=__doc__)
    parser.add_argument("command", choices=commands)
    commands[parser.parse_args().command]()
