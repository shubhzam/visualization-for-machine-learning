"""Every number we quote about an exported run, recomputed from its files and written as one markdown page."""
import argparse
import itertools
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

import web_chat

ORDER = ['pass', 'invalid', 'unparseable', 'illegal_chart', 'illegal_data', 'illegal_order']


def csv_names(code):
    return re.findall(r'/data/([A-Za-z0-9_\-]+)\.csv', code)


def mcnemar(b, c):
    n = b + c
    if n == 0:
        return 1.0
    return min(1.0, 2 * sum(math.comb(n, k) for k in range(min(b, c) + 1)) / 2 ** n)


def holm(pvalues):
    order = sorted(range(len(pvalues)), key=lambda i: pvalues[i])
    adjusted, running = [0.0] * len(pvalues), 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (len(pvalues) - rank) * pvalues[i]))
        adjusted[i] = running
    return adjusted


def tables_read(vql, tables):
    return [t for t in tables if re.search(r'\b(?:from|join)\s+' + re.escape(t.lower()) + r'\b', vql.lower())]


def pct(k, n):
    return f'{k}/{n} ({100 * k / n:.1f}%)'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    parser.add_argument('--dataset', type=Path, default=Path('data/visEval_dataset'))
    parser.add_argument('--split', type=Path, default=Path('splits/split_v1.json'))
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()

    dash = json.loads((args.run / 'dashboard.json').read_text(encoding='utf-8'))
    paired = json.loads((args.run / 'paired_evaluation.json').read_text(encoding='utf-8'))
    cases = dash['cases']
    models = list(dict.fromkeys(r['model'] for r in dash['summary']))
    strategies = sorted({r['strategy'] for r in dash['summary']})
    cell = {(c['model'], c['strategy'], c['query_id']): c for c in cases}
    queries = sorted({c['query_id'] for c in cases})
    passed = lambda m, s, q: cell[m, s, q]['outcome'] == 'pass'
    lines = [f'# Numbers for {args.run.as_posix()}', '',
             f'Written by scripts/summarize_run.py from dashboard.json and paired_evaluation.json in that folder.', '']

    outcomes = Counter(c['outcome'] for c in cases)
    lines += ['## Run', '',
              f'- {len(models)} models x {len(strategies)} strategies x {len(queries)} queries = {len(cases)} outputs',
              f'- {len({c["chart_id"] for c in cases})} charts; provider errors: {outcomes.get("provider_error", 0)}', '']

    lines += ['## Pass rate (95% chart-clustered bootstrap interval)', '', '| Model | ' + ' | '.join(strategies) + ' |',
              '|---|' + '---|' * len(strategies)]
    for m in models:
        row = []
        for s in strategies:
            r = next(x for x in dash['summary'] if x['model'] == m and x['strategy'] == s)
            row.append(f"{r['outcomes'].get('pass', 0)}/{r['n_evaluated']} = {100 * r['pass_rate']:.1f}% "
                       f"[{100 * r['ci_low']:.1f}, {100 * r['ci_high']:.1f}]")
        lines.append(f'| {m} | ' + ' | '.join(row) + ' |')

    fails = sum(v for k, v in outcomes.items() if k != 'pass')
    lines += ['', f'## First failing check, all {fails} failures', '']
    lines += [f'- {o}: {pct(outcomes[o], fails)}' for o in ORDER[1:] if outcomes.get(o)]

    lines += ['', '## S1 to S4 (self-repair)', '']
    for m in models:
        kinds = Counter()
        for q in queries:
            a, b = cell[m, 'S1', q]['outcome'], cell[m, 'S4', q]['outcome']
            kinds['unchanged' if a == b else 'fixed' if b == 'pass' else 'broken' if a == 'pass' else 'failure changed'] += 1
        edited = sum(cell[m, 'S4', q]['attempts'][-1]['code'] != cell[m, 'S1', q]['attempts'][-1]['code'] for q in queries)
        lines.append(f"- {m}: fixed {kinds['fixed']}, broken {kinds['broken']}, failure changed {kinds['failure changed']}, "
                     f"net {kinds['fixed'] - kinds['broken']:+d}; S4 final code differs from S1 code on {edited} of {len(queries)}")

    for r in paired:
        p = mcnemar(r['n_a_only'], r['n_b_only'])
        assert math.isclose(p, r['p_value'], rel_tol=1e-9), (r, p)
    # evaluation_summary corrects each model's strategy comparisons as their own family
    for model in models:
        family = [r for r in paired if r['model'] == model]
        for r, a in zip(family, holm([r['p_value'] for r in family])):
            assert math.isclose(a, r['p_adjusted'], rel_tol=1e-9), (r, a)
    assert sum(r['model'] in models for r in paired) == len(paired), 'paired rows for a model not in the run'
    model_tests = []
    for s in strategies:
        for m1, m2 in itertools.combinations(models, 2):
            b = sum(passed(m1, s, q) and not passed(m2, s, q) for q in queries)
            c = sum(passed(m2, s, q) and not passed(m1, s, q) for q in queries)
            model_tests.append((s, m1, m2, b, c, mcnemar(b, c)))
    model_adjusted = holm([t[-1] for t in model_tests])
    lines += ['', '## Paired tests (exact McNemar, Holm-corrected)', '',
              f"- Strategy vs strategy within a model ({len(paired)} tests, from paired_evaluation.json; this script "
              f"reproduces every p and adjusted p): smallest p = {min(r['p_value'] for r in paired):.3f}, "
              f"significant after Holm: {sum(r['significant'] for r in paired)}",
              f'- Model vs model within a strategy ({len(model_tests)} tests, computed here): smallest p = '
              f'{min(t[-1] for t in model_tests):.3f}, smallest Holm-adjusted p = {min(model_adjusted):.3f}, '
              f'significant after Holm: {sum(p < 0.05 for p in model_adjusted)}']

    per_query = {q: sum(passed(m, s, q) for m in models for s in strategies) for q in queries}
    conditions = len(models) * len(strategies)
    never = [q for q, k in per_query.items() if k == 0]
    lines += ['', '## Per query', '',
              f'- Pass in all {conditions} conditions: {sum(k == conditions for k in per_query.values())} of {len(queries)}',
              f'- Fail in all {conditions} conditions: {len(never)}']
    for q in never:
        why = Counter(cell[m, s, q]['outcome'] for m in models for s in strategies)
        c = cell[models[0], strategies[0], q]
        lines.append(f"    - {q} ({c['features']['chart_type']}): {dict(why)}: {c['query']}")

    lines += ['', f'## Pass rate by feature, pooled over all {conditions} conditions', '']
    for feature in ['chart_type', 'hardness', 'join', 'multi_table', 'sort', 'binning', 'three_channels']:
        groups = defaultdict(lambda: [0, 0])
        for c in cases:
            groups[c['features'][feature]][0] += c['outcome'] == 'pass'
            groups[c['features'][feature]][1] += 1
        parts = [f'{v}: {pct(*groups[v])}' for v in sorted(groups, key=str)]
        lines.append(f'- {feature}: ' + '; '.join(parts))

    owner = {c['query_id']: {Path(t).stem.lower() for t in c['tables']} for c in cases}
    lines += ['', '## Code that names a CSV it was not given', '',
              'Names are compared ignoring case. "Run failed" means the sandbox stopped because that file was missing.', '']
    for c in cases:
        named = {t.lower() for t in csv_names(c['attempts'][-1]['code'])} - owner[c['query_id']]
        if named:
            error = (c['attempts'][-1]['execution'].get('error') or '').lower()
            hit = sorted(t for t in named if f"no such file or directory: '/data/{t}.csv'" in error)
            lines.append(f"- {c['model']} {c['strategy']} {c['query_id']} ({c['outcome']}): names {', '.join(sorted(named))}; "
                         f"given {', '.join(sorted(owner[c['query_id']]))}; "
                         + (f"run failed on {', '.join(hit)}" if hit else 'run did not fail on it'))

    lines += ['', "## Answers in one call that read another query's table or repeat another answer", '']
    found = []
    for batch in sorted((args.run / 'responses').glob('*/*/batch_*.txt')):
        prompt = batch.with_name(batch.stem.replace('batch', 'prompt') + '.md')
        members = list(web_chat.parse_reply(prompt.read_text(encoding='utf-8')))
        codes = {}
        for q, answer in web_chat.parse_reply(batch.read_text(encoding='utf-8')).items():
            block = re.search(r'```(?:python)?\s*\n(.*?)```', answer, re.S)
            if q in members and block:
                codes[q] = block.group(1).strip()
        for q, code in codes.items():
            named = {t.lower() for t in csv_names(code)} - owner[q]
            others = sorted(m for m in members if m != q and named & owner.get(m, set()))
            twins = sorted(m for m, other in codes.items() if m != q and other == code)
            notes = ([f'reads a table given to {", ".join(others)}'] if others else []) + \
                    ([f'same code as {", ".join(twins)}'] if twins else [])
            if notes:
                found.append(f'- {batch.parent.parent.name} {batch.parent.name} {batch.stem} {q}: ' + '; '.join(notes))
    lines += found or ['- none']

    raw = json.loads((args.dataset / 'visEval.json').read_text(encoding='utf-8'))
    db_tables = json.loads((args.dataset / 'databases' / 'db_tables.json').read_text(encoding='utf-8'))
    eval_dbs = set(json.loads(args.split.read_text(encoding='utf-8'))['eval_dbs'])
    given = {c['chart_id']: {Path(t).stem.lower() for t in c['tables']} for c in cases}
    hit_charts = hit_queries = hit_eval = 0
    in_sample = []
    for chart_id, row in raw.items():
        vql = row['vis_query']['VQL']
        tables = db_tables[row['db_id']]
        # VisEval keeps a table only if its name is a whole space-separated word of the SQL
        selected = {t.lower() for t in tables if t.lower() in vql.lower().split()}
        if set(t.lower() for t in tables_read(vql, tables)) - selected:
            hit_charts += 1
            hit_queries += len(row['nl_queries'])
            hit_eval += len(row['nl_queries']) if row['db_id'] in eval_dbs else 0
            if chart_id in given:
                in_sample.append(chart_id)
    lines += ['', '## SQL that reads a table VisEval does not give the model', '',
              f'- Whole benchmark: {hit_charts} charts, {hit_queries} of '
              f'{sum(len(r["nl_queries"]) for r in raw.values())} queries, {hit_eval} in the evaluation split',
              f'- In this run: {len(in_sample)} charts: {", ".join(sorted(in_sample))}', '']

    args.out.write_text('\n'.join(lines), encoding='utf-8')
    print(f'wrote {args.out}')


if __name__ == '__main__':
    main()
