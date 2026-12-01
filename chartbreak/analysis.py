"""Paired outcomes and chart-clustered bootstrap intervals (standard library)."""
import csv
import json
import random
from collections import Counter, defaultdict
from pathlib import Path
from itertools import combinations
from math import comb

EVALUATED = {'pass','invalid','illegal_chart','illegal_data','illegal_order','unparseable'}


def load_results(run_dir):
    return [json.loads(line) for line in (Path(run_dir)/'results.jsonl').read_text().splitlines() if line.strip()]


def summary(records, group_by=('model','strategy'), seed=42, resamples=1000):
    groups = defaultdict(list)
    for row in records:
        key = tuple(row.get(k, row.get('features',{}).get(k)) for k in group_by)
        groups[key].append(row)
    rows = []
    for key, group in sorted(groups.items(), key=lambda x: str(x[0])):
        scored = [r for r in group if r['outcome'] in EVALUATED and not r.get('truncated')]
        clusters = defaultdict(list)
        for row in scored:
            clusters[row['chart_id']].append(int(row['outcome']=='pass'))
        values = list(clusters.values()); rng = random.Random(seed); samples = []
        if len(values) >= 2:
            for _ in range(resamples):
                selected = [rng.choice(values) for _ in values]
                samples.append(sum(map(sum,selected))/sum(map(len,selected)))
            samples.sort()
        n = len(scored)
        rows.append(dict(zip(group_by,key), n_total=len(group), n_evaluated=n,
            n_excluded=len(group)-n, n_charts=len(values),
            pass_rate=sum(r['outcome']=='pass' for r in scored)/n if n else None,
            ci_low=samples[int(.025*len(samples))] if samples else None,
            ci_high=samples[min(len(samples)-1,int(.975*len(samples)))] if samples else None,
            small_sample=len(values)<10, outcomes=dict(Counter(r['outcome'] for r in group))))
    return rows


def flips(records, model, strategy_a='S1', strategy_b='S4'):
    a = {r['query_id']:r for r in records if r['model']==model and r['strategy']==strategy_a}
    b = {r['query_id']:r for r in records if r['model']==model and r['strategy']==strategy_b}
    flows = defaultdict(list)
    for query in sorted(a.keys() & b.keys()):
        if all(r[query]['outcome'] in EVALUATED and not r[query].get('truncated') for r in (a, b)):
            flows[(a[query]['outcome'],b[query]['outcome'])].append(query)
    return [dict(source=s,target=t,count=len(ids),query_ids=ids) for (s,t),ids in sorted(flows.items())]


def export(run_dir):
    run_dir = Path(run_dir); records = load_results(run_dir)
    stats = summary(records)
    (run_dir/'summary.json').write_text(json.dumps(stats,indent=2))
    fields = ['query_id','chart_id','db_id','model','strategy','mode','outcome','elapsed_seconds']
    with (run_dir/'results.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');writer.writeheader();writer.writerows(records)
    payload = dict(mode=records[0]['mode'] if records else None, summary=stats,
        feature_slices={f:summary(records,('model','strategy',f)) for f in ['chart_type','hardness','join','sort','binning','three_channels','multi_table','num_tables']},
        flows={m:flips(records,m) for m in sorted({r['model'] for r in records})},cases=records)
    (run_dir/'dashboard.json').write_text(json.dumps(payload,indent=2))
    return payload


def mcnemar_exact_pvalue(a_only, b_only):
    """Two-sided exact McNemar test on discordant counts."""
    if not all(isinstance(v, int) and not isinstance(v, bool) and v >= 0 for v in (a_only, b_only)):
        raise ValueError('Discordant counts must be nonnegative integers.')
    n = a_only + b_only
    if n == 0:
        return 1.0
    # Exact binomial tail under P(A-only) = P(B-only) = 1/2.
    # Use integer arithmetic for stable probabilities, including large n.
    tail = sum(comb(n, k) for k in range(min(a_only, b_only) + 1))
    return min(1.0, 2 * (tail / (1 << n)))


def paired_mcnemar(records, model, strategy_a='S1', strategy_b='S4'):
    """Exact paired test on valid matched query IDs from one model.

    Excludes truncated and non-evaluable outcomes. For dependence caused by
    paraphrases of the same chart, complement this query-level test with a
    chart-clustered bootstrap before drawing inferential conclusions.
    """
    if strategy_a == strategy_b:
        raise ValueError('Choose two different strategies.')
    sets = {}
    for strategy in (strategy_a, strategy_b):
        subset = {}
        for r in records:
            if r.get('model') != model or r.get('strategy') != strategy:
                continue
            qid = r['query_id']
            if qid in subset:
                raise ValueError(f'Duplicate result for {model}/{strategy}/{qid}')
            subset[qid] = r
        sets[strategy] = subset
    a, b = sets[strategy_a], sets[strategy_b]
    counts = Counter()
    chart_ids = set()
    for qid in a.keys() & b.keys():
        ra, rb = a[qid], b[qid]
        if (ra.get('outcome') not in EVALUATED or rb.get('outcome') not in EVALUATED
                or ra.get('truncated') or rb.get('truncated')):
            continue
        if ra.get('chart_id') != rb.get('chart_id'):
            raise ValueError(f'Chart ID mismatch for query {qid}')
        chart_ids.add(ra.get('chart_id'))
        counts[(ra['outcome'] == 'pass', rb['outcome'] == 'pass')] += 1
    both_pass, a_only, b_only, neither_pass = (counts[(True, True)], counts[(True, False)],
                                               counts[(False, True)], counts[(False, False)])
    n = sum((both_pass, a_only, b_only, neither_pass))
    return dict(model=model, strategy_a=strategy_a, strategy_b=strategy_b,
                n_pairs=n, n_charts=len(chart_ids), n_both_pass=both_pass,
                n_a_only=a_only, n_b_only=b_only, n_neither_pass=neither_pass,
                pass_rate_a=(both_pass + a_only) / n if n else None,
                pass_rate_b=(both_pass + b_only) / n if n else None,
                delta_pass_rate=(b_only - a_only) / n if n else None,
                p_value=mcnemar_exact_pvalue(a_only, b_only) if n else None,
                test='exact_two_sided_mcnemar')


def holm_correction(rows, alpha=0.05):
    """Holm-adjusted p-values, correcting the family of nonmissing tests."""
    if not 0 < alpha < 1:
        raise ValueError('alpha must be between zero and one.')
    out = [dict(row, p_adjusted=None, significant=None) for row in rows]
    valid = sorted((i for i, r in enumerate(rows) if r.get('p_value') is not None),
                   key=lambda i: rows[i]['p_value'])
    running_max = 0.0
    for rank, i in enumerate(valid):
        p = rows[i]['p_value']
        if not 0 <= p <= 1:
            raise ValueError('p_value must lie in [0, 1].')
        running_max = max(running_max, (len(valid) - rank) * p)
        p_adj = min(1.0, running_max)
        out[i]['p_adjusted'] = p_adj
        out[i]['significant'] = p_adj < alpha
    return out


def compare_strategies(records, model, strategies=('S1', 'S2', 'S3', 'S4'), alpha=0.05):
    """All pairwise exact McNemar tests for one model, Holm-corrected."""
    return holm_correction([paired_mcnemar(records, model, a, b)
                            for a, b in combinations(strategies, 2)], alpha=alpha)
