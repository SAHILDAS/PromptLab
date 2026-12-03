from collections import Counter, defaultdict
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Experiment, Run


def usage_summary(session: Session) -> dict:
    counts: Counter[str] = Counter()
    providers: Counter[str] = Counter()
    models: Counter[tuple[str, str]] = Counter()
    daily: Counter[str] = Counter()
    usage: dict[str, Counter] = defaultdict(Counter)
    costs: dict[str, Decimal] = defaultdict(Decimal)
    unknown_cost = 0
    total_duration = 0.0
    query = (
        select(
            Experiment.created_at,
            Run.status,
            Run.provider,
            Run.model,
            Run.duration_ms,
            Run.usage_source,
            Run.input_tokens,
            Run.output_tokens,
            Run.cost_source,
            Run.estimated_cost_usd,
        )
        .join(Run, Run.experiment_id == Experiment.id)
        .execution_options(yield_per=500)
    )
    for row in session.execute(query):
        counts[row.status] += 1
        providers[row.provider] += 1
        models[row.provider, row.model] += 1
        daily[row.created_at.date().isoformat()] += 1
        total_duration += row.duration_ms
        bucket = usage[row.usage_source or "unavailable"]
        bucket["runs"] += 1
        if row.input_tokens is not None:
            bucket["input_tokens"] += row.input_tokens
            bucket["input_reported"] += 1
        if row.output_tokens is not None:
            bucket["output_tokens"] += row.output_tokens
            bucket["output_reported"] += 1
        if row.estimated_cost_usd is None:
            unknown_cost += 1
        else:
            costs[row.cost_source] += row.estimated_cost_usd
    runs = counts.total()
    return {
        "runs": runs,
        "experiments": session.query(Experiment).count(),
        "statuses": dict(counts),
        "mean_duration_ms": total_duration / runs if runs else None,
        "usage": {source: dict(bucket) for source, bucket in usage.items()},
        "costs_usd": {source: format(value, ".12f") for source, value in costs.items()},
        "unknown_cost": unknown_cost,
        "providers": dict(providers),
        "models": [
            {"provider": provider, "model": model, "runs": count}
            for (provider, model), count in sorted(models.items())
        ],
        "daily": [
            {"date": date, "runs": count} for date, count in sorted(daily.items())
        ],
    }
