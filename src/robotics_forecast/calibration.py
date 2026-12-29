"""Ranges for the published humanoid forecast, set by past errors.

Kept apart from the backtests because the explorer runs it in the browser.
"""

from dataclasses import replace

import numpy as np

from . import causal

# Half-width of an 80% range for volumes, in logs, by years ahead. It is the error
# that four in five of the cost and supply model's past forecasts stayed within, with
# equal weight for each domain. A test compares it with the backtests.
ERROR_80 = {1: 0.15, 3: 0.40, 5: 0.76, 8: 1.45}


def widen(result: causal.Result) -> causal.Result:
    """Widen the range of humanoid shipments to match past errors.

    Each side of the median is stretched, in logs, until its 80% range is at least as
    wide as past errors. A side already that wide is left alone, and the median and
    the order of the runs never change. 2026 is mostly observed, so it stays. Years
    beyond the longest horizon tested use that horizon's error.
    """
    logs = np.log(result.humanoid_shipments)
    low, mid, high = np.quantile(logs, (0.1, 0.5, 0.9), axis=0)
    ahead = np.array(causal.YEARS) - causal.YEARS[0]
    needed = np.interp(ahead, list(ERROR_80), list(ERROR_80.values()))
    needed[0] = 0

    def stretch(width):
        ratio = np.divide(needed, width, out=np.ones_like(width), where=width > 0)
        return np.maximum(1, ratio)

    gap = logs - mid
    wider = mid + gap * np.where(gap < 0, stretch(mid - low), stretch(high - mid))
    shipments = np.exp(wider)
    # Both parts of the total move with it, so that they still add up.
    other = result.other_shipments * shipments / result.humanoid_shipments
    return replace(result, humanoid_shipments=shipments, other_shipments=other)
