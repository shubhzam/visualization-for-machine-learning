"""Build a reproducible table of paired prompting-strategy comparisons.

The exact McNemar test is query-level. The confidence interval resamples
entire chart clusters, preserving all paraphrases and matched strategy pairs.
Do not interpret query-level McNemar p-values as chart-cluster-aware tests.
"""
import argparse
import csv
import json
from itertools import combinations
from pathlib import Path

from .analysis import paired_mcnemar, holm_correction, load_results
from .paired_bootstrap import paired_chart_bootstrap

FIELDS = (
    "model", "strategy_a", "strategy_b", "n_pairs", "n_charts",
    "n_both_pass", "n_a_only", "n_b_only", "n_neither_pass",
    "pass_rate_a", "pass_rate_b", "delta_pass_rate", "ci_low", "ci_high",
    "p_value", "p_adjusted", "significant", "confidence", "resamples",
)


def evaluation_table(records, *, strategies=("S1", "S2", "S3", "S4"),
                     resamples=2000, confidence=0.95, seed=42, alpha=0.05,
                     allow_simulated=False):
    """Return per-model pairwise comparisons with Holm correction per model.

    A comparison includes only queries with evaluable, untruncated outcomes for
    BOTH strategies. Empty comparisons retain None for rates and intervals.
    Simulated/demo runs are disallowed unless explicitly opted in for testing.
    """
    records = list(records)
    strategies = tuple(strategies)
    if len(strategies) < 2 or len(set(strategies)) != len(strategies):
        raise ValueError("Need at least two distinct strategies")
    if not 0 < alpha < 1:
        raise ValueError("alpha must lie strictly between 0 and 1")
    if not allow_simulated and any(r.get("mode") in {"demo", "mock"} for r in records):
        raise ValueError("Simulated demo/mock results are not research evidence")

    models = sorted({r["model"] for r in records})
    all_rows = []
    for model in models:
        model_rows = []
        for a, b in combinations(strategies, 2):
            test = paired_mcnemar(records, model, a, b)
            boot = paired_chart_bootstrap(
                records, model, a, b, resamples=resamples,
                confidence=confidence, seed=seed,
            )
            if (test["n_pairs"] != boot["n_pairs"]
                    or test["n_charts"] != boot["n_charts"]
                    or test["delta_pass_rate"] != boot["delta_pass_rate"]):
                raise ValueError(f"Inconsistent paired samples: {model} {a}/{b}")
            model_rows.append({
                **test,
                "ci_low": boot["ci_low"],
                "ci_high": boot["ci_high"],
                "confidence": confidence,
                "resamples": resamples,
            })
        # Each model constitutes its own family of pairwise comparisons.
        all_rows.extend(holm_correction(model_rows, alpha=alpha))
    return all_rows


def write_evaluation_table(records, destination, **kwargs):
    """Write CSV + JSON together, returning their paths and in-memory rows."""
    rows = evaluation_table(records, **kwargs)
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    csv_path = destination / "paired_evaluation.csv"
    json_path = destination / "paired_evaluation.json"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    json_path.write_text(json.dumps(rows, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return {"csv": csv_path, "json": json_path, "rows": rows}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Export paired strategy evaluation summaries")
    parser.add_argument("run_dir", type=Path, help="Directory containing results.jsonl")
    parser.add_argument("--resamples", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--allow-simulated", action="store_true", help="Only for demo/testing")
    args = parser.parse_args(argv)
    records = load_results(args.run_dir)
    result = write_evaluation_table(
        records, args.run_dir, resamples=args.resamples, seed=args.seed,
        allow_simulated=args.allow_simulated,
    )
    print(f"Wrote {len(result['rows'])} comparisons to {result['csv']} and {result['json']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
