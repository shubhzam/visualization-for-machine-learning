"""Prepare a blinded manual checker audit; compare independently recorded labels.

Only human-entered review labels count as human review. The blinded worksheet
never includes VisEval outcomes or checker messages. Keep the separate reveal
key hidden until after first-pass reviews are recorded.
"""
import argparse
import csv
import hashlib
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

from .analysis import EVALUATED, load_results

VERDICTS = {"correct", "incorrect", "uncertain"}
AUDIT_FIELDS = (
    "audit_id", "model", "strategy", "query_id", "chart_id", "question",
    "png", "svg", "code_path", "human_verdict", "reviewer_notes",
    "ai_assisted", "reviewer_id",
)
KEY_FIELDS = ("audit_id", "automatic_outcome", "checker_messages", "mode")
COMPARISON_FIELDS = (
    "audit_id", "model", "strategy", "query_id", "chart_id", "question",
    "automatic_outcome", "automatic_correct", "human_verdict", "agreement",
    "reviewer_notes", "ai_assisted", "reviewer_id", "checker_messages",
)


def _id(record):
    token = json.dumps([record["model"], record["strategy"], record["query_id"]],
                       ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(token.encode("utf-8")).hexdigest()[:20]


def sample_audit_cases(records, *, n=40, seed=42, allow_simulated=False):
    """Balanced round-robin across (model,strategy,outcome), favor distinct charts.

    Excludes truncated, provider errors and non-evaluable outcomes. Selection
    is reproducible, but is a stratified *audit sample*, not a random prevalence
    sample. Never estimate population checker error rates without weighting.
    """
    if not isinstance(n, int) or isinstance(n, bool) or n <= 0:
        raise ValueError("n must be a positive integer")
    if not isinstance(seed, int) or isinstance(seed, bool):
        raise ValueError("seed must be an integer")
    records = list(records)
    if not allow_simulated and any(r.get("mode") in {"mock", "demo"} for r in records):
        raise ValueError("Demo/mock records are simulated, not research audit evidence")
    groups = defaultdict(list)
    seen = set()
    for r in records:
        if r.get("outcome") not in EVALUATED or r.get("truncated"):
            continue
        key = (r["model"], r["strategy"], r["query_id"])
        if key in seen:
            raise ValueError(f"Duplicate evaluated result: {key}")
        seen.add(key)
        if r.get("chart_id") is None:
            raise ValueError(f"Missing chart_id: {key}")
        groups[(r["model"], r["strategy"], r["outcome"])].append(r)
    rng = random.Random(seed)
    for key in sorted(groups):
        groups[key].sort(key=lambda r: (str(r["chart_id"]), str(r["query_id"])))
        rng.shuffle(groups[key])
    ordered_groups = sorted(groups)
    selected, used, used_charts = [], set(), set()
    # Round-robin, first maximizing chart diversity; then filling any remaining slots.
    for distinct_only in (True, False):
        if len(selected) == n:
            break
        while len(selected) < n:
            progress = False
            for group_key in ordered_groups:
                candidate = next((r for r in groups[group_key]
                                  if _id(r) not in used and
                                  (not distinct_only or r["chart_id"] not in used_charts)), None)
                if candidate is None:
                    continue
                selected.append(candidate)
                used.add(_id(candidate))
                used_charts.add(candidate["chart_id"])
                progress = True
                if len(selected) == n:
                    break
            if not progress:
                break
    return selected


def _messages(record):
    return json.dumps(record.get("checks") or [], ensure_ascii=False, sort_keys=True)


def prepare_audit(records, destination, *, n=40, seed=42, allow_simulated=False):
    """Write blind review CSV and *separate* reveal key; return selected count.

    Do not open audit_key.csv before completing first-pass human judgments.
    Chart paths refer to artifacts in the original experiment output directory.
    """
    chosen = sample_audit_cases(records, n=n, seed=seed,
                                allow_simulated=allow_simulated)
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    worksheet = destination / "audit_blind.csv"
    reveal = destination / "audit_key.csv"
    with worksheet.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, AUDIT_FIELDS)
        writer.writeheader()
        for r in chosen:
            writer.writerow(dict(audit_id=_id(r), model=r["model"],
                                 strategy=r["strategy"], query_id=r["query_id"],
                                 chart_id=r["chart_id"], question=r.get("query", ""),
                                 png=r.get("png") or "", svg=r.get("svg") or "",
                                 code_path=r.get("code_path") or "",
                                 human_verdict="", reviewer_notes="", ai_assisted="",
                                 reviewer_id=""))
    with reveal.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, KEY_FIELDS)
        writer.writeheader()
        for r in chosen:
            writer.writerow(dict(audit_id=_id(r), automatic_outcome=r["outcome"],
                                 checker_messages=_messages(r), mode=r.get("mode") or ""))
    return {"worksheet": worksheet, "key": reveal, "n_selected": len(chosen),
            "n_unique_charts": len({r["chart_id"] for r in chosen})}


def _read_csv(path):
    with Path(path).open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def compare_audit(worksheet, key, destination):
    """Compare blinded human labels with checker; never fabricate human labels.

    Only 'correct'/'incorrect' count toward agreement. 'uncertain' and unfilled
    rows are reported separately. 'ai_assisted' is recorded, not inferred.
    """
    rows = _read_csv(worksheet)
    keys = _read_csv(key)
    ids = [r.get("audit_id") for r in rows]
    key_ids = [r.get("audit_id") for r in keys]
    if not all(ids) or len(set(ids)) != len(ids) or not all(key_ids) or len(set(key_ids)) != len(key_ids):
        raise ValueError("Missing or duplicate audit_id")
    if set(ids) != set(key_ids):
        raise ValueError("Blind worksheet and reveal key audit_id sets differ")
    by_id = {r["audit_id"]: r for r in keys}
    merged, count = [], Counter()
    for row in rows:
        verdict = (row.get("human_verdict") or "").strip().lower()
        if verdict and verdict not in VERDICTS:
            raise ValueError(f"Invalid human_verdict for {row['audit_id']}: {verdict}")
        entry = by_id[row["audit_id"]]
        automatic = entry["automatic_outcome"]
        if automatic not in EVALUATED:
            raise ValueError(f"Unknown checker outcome: {automatic}")
        automatic_correct = automatic == "pass"
        agreement = ""
        if verdict in {"correct", "incorrect"}:
            agreement = "agree" if (verdict == "correct") == automatic_correct else "disagree"
            count[agreement] += 1
        elif verdict == "uncertain":
            count["uncertain"] += 1
        else:
            count["not_reviewed"] += 1
        merged.append({**{k: row.get(k, "") for k in COMPARISON_FIELDS},
                       "automatic_outcome": automatic,
                       "automatic_correct": automatic_correct,
                       "human_verdict": verdict,
                       "agreement": agreement,
                       "checker_messages": entry["checker_messages"]})
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    csv_path = destination / "audit_comparison.csv"
    json_path = destination / "audit_summary.json"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, COMPARISON_FIELDS)
        writer.writeheader()
        writer.writerows(merged)
    reviewed = count["agree"] + count["disagree"]
    summary = dict(n_sampled=len(rows), n_reviewed=reviewed,
                   n_agree=count["agree"], n_disagree=count["disagree"],
                   n_uncertain=count["uncertain"], n_not_reviewed=count["not_reviewed"],
                   sample_agreement_rate=count["agree"] / reviewed if reviewed else None,
                   notes="Stratified audit sample; agreement is not a population error-rate estimate. "
                         "AI-assisted decisions should not be described as independent blinded review.")
    json_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return {"comparison": csv_path, "summary": json_path, "counts": summary}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Blinded VisEval checker-audit workflow")
    sub = parser.add_subparsers(dest="action", required=True)
    prep = sub.add_parser("prepare", help="Sample cases and write blinded worksheet")
    prep.add_argument("run_dir", type=Path, help="Experiment directory containing results.jsonl")
    prep.add_argument("--n", type=int, default=40)
    prep.add_argument("--seed", type=int, default=42)
    prep.add_argument("--output", type=Path)
    prep.add_argument("--allow-simulated", action="store_true", help="Only for dry runs")
    comp = sub.add_parser("compare", help="Compare filled worksheet with reveal key")
    comp.add_argument("audit_dir", type=Path)
    args = parser.parse_args(argv)
    if args.action == "prepare":
        result = prepare_audit(load_results(args.run_dir), args.output or args.run_dir / "audit",
                               n=args.n, seed=args.seed, allow_simulated=args.allow_simulated)
        print(f"Prepared {result['n_selected']} cases across {result['n_unique_charts']} charts. "
              f"Fill in {result['worksheet']} BEFORE opening {result['key']}.")
    else:
        result = compare_audit(args.audit_dir / "audit_blind.csv",
                               args.audit_dir / "audit_key.csv", args.audit_dir)
        print(json.dumps(result["counts"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
