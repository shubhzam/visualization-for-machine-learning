# ChartBreak Checker Audit

Adds **only** `chartbreak/checker_audit.py` and `tests/test_checker_audit.py` to the existing repository. Requires Python 3.10+ (3.12 recommended).

## Test

```bash
python3.12 -m unittest discover -s tests -p 'test_checker_audit.py' -v
python3.12 -m unittest discover -s tests -v
```

## Prepare a blinded worksheet from a *real* experiment

```bash
python3.12 -m chartbreak.checker_audit prepare outputs/YOUR_RUN_ID --n 40
```

This writes `outputs/YOUR_RUN_ID/audit/audit_blind.csv` (human review worksheet) and `audit_key.csv` (automatic verdicts and check messages). **Do not open the key until your first-pass ratings are recorded.** Each worksheet row contains the original question, model, strategy, chart ID, and existing image/code paths; paths refer back to the original run. Missing image paths (e.g. failed execution) are left blank. Review the code and/or execution failure details where appropriate; do not label a case solely from its missing chart.

Fill `human_verdict` as `correct`, `incorrect`, or `uncertain`; add `reviewer_notes`, `reviewer_id`, and `ai_assisted` (`yes` for decisions informed by ChatGPT, otherwise `no`). Save the CSV with headers and audit IDs unchanged. For a blinded first pass, do not inspect automatic labels, checker messages, or unblinded failure-oriented folders before making your rating. If you need ChatGPT help before deciding, record that it was AI-assisted rather than claiming independent blinded review.

## Reveal & compare

```bash
python3.12 -m chartbreak.checker_audit compare outputs/YOUR_RUN_ID/audit
```

Writes `audit_comparison.csv` and `audit_summary.json`. *No human rating is generated automatically.* Empty entries are counted as not reviewed. Results from simulated `demo`/`mock` runs are blocked by default; `--allow-simulated` is for dry-runs only. The sampler attempts to balance groups of model × strategy × automatic outcome and to cover unique chart IDs first: this is not a prevalence-weighted population sample. Checker agreement is NOT a checker error-rate estimate for all VisEval cases.

**Suggested human correctness criterion**: compare question, chart type, underlying values/aggregation, ordering, and visible encoding. Use `uncertain` when you cannot verify it with available evidence. Since chart correctness can require checking the underlying source data, images alone are not enough for every case. A second independent reviewer is optional but helps adjudication.
