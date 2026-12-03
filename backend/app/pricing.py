from decimal import Decimal

from pydantic import BaseModel, Field

from .providers import Usage


class TokenRates(BaseModel):
    input_per_million: Decimal = Field(ge=0, max_digits=12, decimal_places=6)
    output_per_million: Decimal = Field(ge=0, max_digits=12, decimal_places=6)


def estimate(
    usage: Usage, rates: TokenRates | None
) -> tuple[Decimal | None, str | None]:
    if usage.billing in {"simulated", "local"}:
        return Decimal(0), usage.billing
    if rates is None or usage.input_tokens is None or usage.output_tokens is None:
        return None, None
    amount = (
        usage.input_tokens * rates.input_per_million
        + usage.output_tokens * rates.output_per_million
    ) / 1_000_000
    return amount, "token_rate_estimate"
