"""Write the VisEval ground truth for the charts in exported runs, for the case view in web/."""
import argparse
import json
import re
from pathlib import Path


def tables_read(vql, tables):
    return [t for t in tables if re.search(r'\b(?:from|join)\s+' + re.escape(t.lower()) + r'\b', vql.lower())]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runs', nargs='+', type=Path, help='exported run folders, each with a dashboard.json')
    parser.add_argument('--dataset', type=Path, default=Path('data/visEval_dataset'))
    parser.add_argument('--out', type=Path, default=Path('web/data/ground_truth.json'))
    args = parser.parse_args()

    raw = json.loads((args.dataset / 'visEval.json').read_text(encoding='utf-8'))
    db_tables = json.loads((args.dataset / 'databases' / 'db_tables.json').read_text(encoding='utf-8'))

    given = {}
    for run in args.runs:
        for case in json.loads((run / 'dashboard.json').read_text(encoding='utf-8'))['cases']:
            tables = sorted(Path(t).stem for t in case['tables'])
            if given.setdefault(case['chart_id'], tables) != tables:
                raise SystemExit(f"{case['chart_id']} was given different tables in different runs")

    out = {}
    for chart_id, tables in sorted(given.items()):
        row = raw[chart_id]
        read = tables_read(row['vis_query']['VQL'], db_tables[row['db_id']])
        # VisEval picks a query's tables by splitting the SQL on spaces, so "job_history)" never matches
        missing = sorted(t for t in read if t.lower() not in {g.lower() for g in tables})
        out[chart_id] = dict(vql=row['vis_query']['VQL'], vis_obj=row['vis_obj'], tables_not_given=missing)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    flagged = {k: v['tables_not_given'] for k, v in out.items() if v['tables_not_given']}
    print(f'{len(out)} charts written to {args.out}')
    print(f'{len(flagged)} read a table the model was not given: {flagged}')


if __name__ == '__main__':
    main()
