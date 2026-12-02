"""Paired, chart-clustered bootstrap confidence intervals for strategy comparisons.

The *paired* sample includes only query IDs evaluated under both strategies.
The *cluster* is chart_id: all paraphrases of a sampled chart travel together.
This prevents treating several prompts for the same underlying chart as
independent observations when estimating the uncertainty of a pass-rate delta.
"""

from collections import defaultdict
import math
import random

from .analysis import EVALUATED


def _percentile(sorted_values, fraction):
    """Linearly interpolated empirical quantile, with fraction in [0, 1]."""
    position = (len(sorted_values) - 1) * fraction
    low = int(position)
    high = min(low + 1, len(sorted_values) - 1)
    return sorted_values[low] + (position - low) * (sorted_values[high] - sorted_values[low])


def paired_chart_bootstrap(records, model, strategy_a="S1", strategy_b="S4",
                           *, resamples=2000, confidence=0.95, seed=42):
    """Return strategy-B minus strategy-A pass-rate difference and a cluster CI.

    Confidence intervals are percentile bootstrap intervals and are conditional
    on observed paired evaluable queries. Resample *charts* with replacement;
    each sampled chart contributes all its matched queries. Both strategies
    always use precisely the same matched subset.

    Returns a dictionary of sample counts, both pass rates, delta, CI bounds,
    and bootstrap settings. No inferential interval is produced with fewer
    than two unique charts; empty matched samples have null point estimates.
    Note: percentile intervals are descriptive and do not replace a clustered
    hypothesis test when making statistical significance claims.
    """
    if strategy_a == strategy_b:
        raise ValueError("Choose two different strategies.")
    if not isinstance(resamples, int) or isinstance(resamples, bool) or resamples <= 0:
        raise ValueError("resamples must be a positive integer.")
    if not isinstance(seed, int) or isinstance(seed, bool):
        raise ValueError("seed must be an integer.")
    if not isinstance(confidence, (int, float)) or not math.isfinite(confidence) or not 0 < confidence < 1:
        raise ValueError("confidence must be strictly between 0 and 1.")

    indexed = {strategy_a: {}, strategy_b: {}}
    for row in records:
        if row.get("model") != model or row.get("strategy") not in indexed:
            continue
        strategy = row["strategy"]
        query_id = row["query_id"]
        if query_id in indexed[strategy]:
            raise ValueError(f"Duplicate query: model={model}, strategy={strategy}, query={query_id}")
        indexed[strategy][query_id] = row

    a, b = indexed[strategy_a], indexed[strategy_b]
    clusters = defaultdict(list)
    for query_id in sorted(a.keys() & b.keys()):
        ra, rb = a[query_id], b[query_id]
        if (ra.get("outcome") not in EVALUATED or rb.get("outcome") not in EVALUATED
                or ra.get("truncated") or rb.get("truncated")):
            continue
        if ra.get("chart_id") is None or rb.get("chart_id") is None:
            raise ValueError(f"Missing chart_id for query {query_id}")
        if ra["chart_id"] != rb["chart_id"]:
            raise ValueError(f"Chart ID mismatch for query {query_id}")
        clusters[ra["chart_id"]].append((int(ra["outcome"] == "pass"), int(rb["outcome"] == "pass")))

    chart_groups = list(clusters.values())
    n_charts = len(chart_groups)
    n_pairs = sum(map(len, chart_groups))
    n_a_pass = sum(a_pass for group in chart_groups for a_pass, _ in group)
    n_b_pass = sum(b_pass for group in chart_groups for _, b_pass in group)
    rate_a = n_a_pass / n_pairs if n_pairs else None
    rate_b = n_b_pass / n_pairs if n_pairs else None
    delta = (n_b_pass - n_a_pass) / n_pairs if n_pairs else None

    low = high = None
    if n_charts >= 2:
        rng = random.Random(seed)
        # Preaggregate chart values to make repetitions efficient, while
        # keeping each chart's paraphrases together and preserving pairing.
        cluster_counts = [(len(group), sum(b_pass - a_pass for a_pass, b_pass in group))
                          for group in chart_groups]
        estimates = []
        for _ in range(resamples):
            draws = [cluster_counts[rng.randrange(n_charts)] for _ in range(n_charts)]
            total_queries = sum(q_count for q_count, _ in draws)
            estimates.append(sum(diff for _, diff in draws) / total_queries)
        estimates.sort()
        alpha = 1 - confidence
        low = _percentile(estimates, alpha / 2)
        high = _percentile(estimates, 1 - alpha / 2)

    return {
        "model": model,
        "strategy_a": strategy_a,
        "strategy_b": strategy_b,
        "n_pairs": n_pairs,
        "n_charts": n_charts,
        "n_excluded_or_unmatched": len(a.keys() | b.keys()) - n_pairs,
        "pass_rate_a": rate_a,
        "pass_rate_b": rate_b,
        "delta_pass_rate": delta,
        "ci_low": low,
        "ci_high": high,
        "confidence": confidence,
        "resamples": resamples,
        "seed": seed,
        "method": "paired_chart_cluster_percentile_bootstrap",
    }
