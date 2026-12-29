"""Load and validate the assumptions register."""

from pathlib import Path
from typing import Any

import yaml

STATUSES = {"measured", "estimated", "guess"}


REQUIRED_GROUPS = ("humanoid", "industrial")


def load(path: Path | str = "assumptions.yaml") -> dict[str, Any]:
    """Read the register, checking that each input is labelled and explained."""
    register = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(register, dict):
        raise ValueError("assumptions register must be a mapping")
    for name in ("samples", "causal_samples"):
        samples = register.get(name)
        if isinstance(samples, bool) or not isinstance(samples, int) or samples <= 0:
            raise ValueError(f"{name} must be a positive integer")
    for group in REQUIRED_GROUPS:
        if not isinstance(register.get(group), dict):
            raise ValueError(f"{group}: group is missing or not a mapping")
    for group, section in register.items():
        if not isinstance(section, dict):
            continue
        for name, entry in section.items():
            label = f"{group}.{name}"
            if not isinstance(entry, dict):
                raise ValueError(f"{label}: entry must be a mapping")
            if "value" not in entry or entry["value"] is None:
                raise ValueError(f"{label}: value is missing")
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
