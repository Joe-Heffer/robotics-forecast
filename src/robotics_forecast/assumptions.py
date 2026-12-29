"""Load and validate the assumptions register."""

from pathlib import Path
from typing import Any

import yaml

STATUSES = {"measured", "estimated", "guess"}


def load(path: Path | str = "assumptions.yaml") -> dict[str, Any]:
    """Read the register, checking that each input is labelled and explained."""
    register = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    for group in ("humanoid", "industrial"):
        for name, entry in register[group].items():
            label = f"{group}.{name}"
            if entry.get("status") not in STATUSES:
                raise ValueError(f"{label}: status must be one of {sorted(STATUSES)}")
            if not entry.get("rationale"):
                raise ValueError(f"{label}: rationale is missing")
            if entry["status"] == "measured" and not entry.get("source"):
                raise ValueError(f"{label}: measured inputs need a source")
    return register


def values(register: dict[str, Any], group: str) -> dict[str, Any]:
    """Return the bare values for one group of inputs."""
    return {name: entry["value"] for name, entry in register[group].items()}
