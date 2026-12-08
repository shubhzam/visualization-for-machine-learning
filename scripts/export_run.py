"""Copy a scored run into results/ so it can be committed and shared.

Keeps: raw API responses and prompts, results.jsonl/csv, summary, dashboard, paired stats, one PNG per case.
Drops: the exec cache, cases/ folders (copied CSVs, SVGs), progress.sqlite.
All absolute paths are rewritten to repo-relative ones, so the files work on any machine.

Usage (project root):
  python scripts/export_run.py outputs/api-<stamp> results/api_comparison_2026-12-07
"""
import argparse
import json
import logging
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from chartbreak.analysis import export

log = logging.getLogger('export_run')


@dataclass(frozen=True)
class ExportConfig:
    responses: Path = ROOT / 'api_runs' / 'responses'
    # per-run statistics files written next to results.jsonl by evaluation_summary
    extra_files: tuple = ('paired_evaluation.csv', 'paired_evaluation.json')
    # raw replies and prompts that are worth sharing, everything else in responses/ is skipped
    response_patterns: tuple = ('model.txt', 'prompt_*.md', 'call_*.json', 'batch_*.txt', 'rejected_*.txt')


def relative(value, root):
    """Turn an absolute path inside the repo into a repo-relative one."""
    if isinstance(value, str) and value.startswith(str(root)):
        return str(Path(value).relative_to(root))
    return value


def safe_name(query_id):
    return query_id.replace('@', '_').replace(':', '_').replace('/', '_')


def copy_chart(record, dest):
    """Copy the case PNG to charts/<model>/<strategy>/<query>.png and return its relative path."""
    source = record.get('png')
    if not source or not Path(source).is_file():
        return None
    target = Path('charts') / record['model'] / record['strategy'] / f'{safe_name(record["query_id"])}.png'
    (dest / target).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, dest / target)
    return str(target)


def rewrite_records(run_dir, dest):
    """Write a portable results.jsonl: charts copied in, svg and case paths dropped, the rest made relative."""
    count = 0
    with (run_dir / 'results.jsonl').open(encoding='utf-8') as source, \
            (dest / 'results.jsonl').open('w', encoding='utf-8') as out:
        for line in source:
            record = json.loads(line)
            record['png'] = copy_chart(record, dest)
            # svgs and the case folder are not shipped, so their paths would point nowhere
            record['svg'] = None
            record['code_path'] = None
            for attempt in record.get('attempts', []):
                execution = attempt.get('execution') or {}
                # the per-attempt chart paths point into cases/, which is not shipped
                execution['svg'] = execution['png'] = None
            record['tables'] = [relative(t, ROOT) for t in record.get('tables', [])]
            out.write(json.dumps(record) + '\n')
            count += 1
    return count


def copy_responses(config, dest):
    """Raw prompts and replies per model, without the docker exec cache."""
    copied = 0
    for pattern in config.response_patterns:
        for path in config.responses.rglob(pattern):
            target = dest / 'responses' / path.relative_to(config.responses)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
            copied += 1
    return copied


def main():
    logging.basicConfig(level=logging.INFO, format='%(message)s')
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('run_dir', type=Path, help='scored run, e.g. outputs/api-20261207T...')
    parser.add_argument('dest', type=Path, help='new folder under results/')
    args = parser.parse_args()
    config = ExportConfig()
    run_dir, dest = args.run_dir.resolve(), args.dest.resolve()
    if not (run_dir / 'results.jsonl').is_file():
        raise SystemExit(f'{run_dir} has no results.jsonl, score the run first')
    if dest.exists() and any(dest.iterdir()):
        raise SystemExit(f'{dest} is not empty, pick a new folder')
    dest.mkdir(parents=True, exist_ok=True)
    rows = rewrite_records(run_dir, dest)
    # rebuild summary, csv and dashboard from the portable records so they carry relative paths too
    export(dest)
    for name in config.extra_files:
        if (run_dir / name).is_file():
            shutil.copyfile(run_dir / name, dest / name)
    files = copy_responses(config, dest)
    (dest / 'SOURCE.txt').write_text(f'exported from {run_dir.name}\n', encoding='utf-8')
    charts = len(list((dest / 'charts').rglob('*.png'))) if (dest / 'charts').exists() else 0
    log.info(f'{rows} result rows, {charts} charts, {files} response files -> {dest}')


if __name__ == '__main__':
    main()
