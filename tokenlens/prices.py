"""Model price table: USD per 1M tokens (input, output).

List prices change; this table is a starting point and can be overridden by
dropping a prices.json next to the database. Unknown models are recorded as
"unpriced" so the dashboard can say exactly how much of the spend is an
estimate.
"""
from __future__ import annotations

import json
from pathlib import Path

PRICES_PER_MTOK: dict[str, tuple[float, float]] = {
    "gpt-4o": (2.50, 10.00),
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-5.2": (5.00, 20.00),
    "claude-sonnet-4.5": (3.00, 15.00),
    "claude-haiku-4.5": (0.80, 4.00),
    "gemini-2.0-flash": (0.10, 0.40),
    "llama3.2-local": (0.0, 0.0),  # own hardware: electricity, not tokens
    "cursor-small": (0.0, 0.0),    # bundled in the Cursor subscription
}


def load_prices(data_dir: str | Path) -> dict[str, tuple[float, float]]:
    override = Path(data_dir) / "prices.json"
    if override.exists():
        raw = json.loads(override.read_text(encoding="utf-8"))
        return {k: (float(v[0]), float(v[1])) for k, v in raw.items()}
    return dict(PRICES_PER_MTOK)


def cost_usd(model: str, input_tokens: int, output_tokens: int,
             prices: dict[str, tuple[float, float]]) -> float | None:
    """Cost of one event, or None when the model is unpriced."""
    if model not in prices:
        return None
    pin, pout = prices[model]
    return round((input_tokens * pin + output_tokens * pout) / 1_000_000, 6)
