"""Token cost accounting. Prices are configuration, not code: put your provider's
current prices (USD per million tokens) in prices.json. Unpriced models cost $0 and
are reported as unpriced, so nothing is silently made up."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Price:
    input_per_mtok: float
    output_per_mtok: float


def load_prices(path: str | Path | None = None) -> dict[str, Price]:
    path = Path(path or os.environ.get("STEPWISE_PRICES", "prices.json"))
    if not path.exists():
        return {}
    raw = json.loads(path.read_text())
    return {k: Price(float(v["input_per_mtok"]), float(v["output_per_mtok"])) for k, v in raw.items()}


def cost_usd(model: str, input_tokens: int, output_tokens: int, prices: dict[str, Price]) -> float | None:
    """None means the model has no price configured (for example a local model)."""
    p = prices.get(model)
    if p is None:
        return None
    return (input_tokens * p.input_per_mtok + output_tokens * p.output_per_mtok) / 1_000_000
