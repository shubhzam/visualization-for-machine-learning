"""Run S1-S4 on chat websites by copy and paste, then score with the real sandbox and checkers.

Usage (macOS, from the project root, Docker running):
  python scripts/web_chat.py chat chatgpt
  python scripts/web_chat.py score
"""
import argparse
import hashlib
import json
import logging
import os
import re
import subprocess
import sys
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

# lets the script run from the repo even if the package isn't pip installed
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from chartbreak.analysis import export
from chartbreak.data import load_viseval, public_input, select_examples, stratified_sample
from chartbreak.execution import DockerRunner, first_failure
from chartbreak.prompts import SYSTEM, extract_code, is_keep, messages
from chartbreak.runner import config_split

log = logging.getLogger('web_chat')


@dataclass(frozen=True)
class WebConfig:
    base_config: Path = ROOT / 'configs' / 'live_sample.json'
    work_dir: Path = ROOT / 'web_runs'
    batch_size: int = 10
    # s2 carries three worked examples per query, so its batches are smaller
    s2_batch_size: int = 5
    max_repairs: int = 2
    # tags result rows and the output folder, so cli runs are never labelled as website runs
    label: str = 'web'


PLAN_RULE = ('For each query write only a short plan: joins, filters, aggregation, chart type, axes '
             'and sorting. Do not write code yet.')
PLAN_FOLLOW_UP = ('Now implement your plans. For every query reply with the line "### QUERY <id>" '
                  'followed by exactly one fenced python block.')
CODE_RULE = ('For every query reply with the line "### QUERY <id>" followed by exactly one fenced '
             'python block.')
REPAIR_RULE = ('Each query below shows code you wrote and what happened when it ran. Self-check it '
               'against the question.\nFor every query reply with the line "### QUERY <id>" followed '
               'by either the single word KEEP (only if it ran successfully and needs no change) or '
               'one fenced python block with corrected code.')


def load_sample(config):
    """Same stratified queries and s2 examples the api harness would use."""
    base = json.loads(config.base_config.read_text())
    cases = load_viseval(ROOT / base['dataset_dir'])
    base['split_file'] = str(ROOT / base['split_file'])
    dev, evaluation = config_split(cases, base)
    sample = stratified_sample(evaluation, base['sample_per_chart_type'], base['seed'])
    allowed = set(json.loads((ROOT / base['s2_verified_examples']).read_text())['verified'])
    examples = {c['query_id']: select_examples(dev, c, allowed=allowed) for c in sample}
    return sample, examples


def build_prompt(blocks, rule):
    header = (
        f'{SYSTEM}\nThere are {len(blocks)} independent queries below. Treat each one on its own.\n'
        'Do not run code, search the web or use tools. Reply in the chat itself, not in a canvas, '
        f'file or artifact. Do not skip a query.\n{rule}\n'
    )
    return header + '\n' + '\n\n'.join(blocks) + '\n'


def query_block(case, strategy, examples):
    block = f'### QUERY {case["query_id"]}\n'
    if strategy == 'S2':
        # reuse the harness message list so the examples are exactly what the api run would send
        shots = messages(case, 'S2', examples)[1:-1]
        for number, (question, answer) in enumerate(zip(shots[::2], shots[1::2]), 1):
            block += (f'Worked example {number} (do not answer it)\n{question["content"]}\n'
                      f'{answer["content"]}\n')
        block += 'Now answer this one:\n'
    return block + json.dumps(public_input(case))


def parse_reply(text):
    """Split one pasted reply into {query_id: section text}."""
    # [ \t] not \s around the header: \s also matches newlines, which let the header swallow the
    # previous answer's closing ``` (and a bare opening ``` after it), so extract_code saw no block
    parts = re.split(r'^[#\t *`]*QUERY\s+([^\s*`]+:\d+)[\t *:`]*$', text, flags=re.M)
    return {parts[i]: parts[i + 1] for i in range(1, len(parts) - 1, 2)}


def is_answer(section, allow_keep):
    if '```' in section:
        return True
    if not allow_keep:
        return False
    # some models write a short self-check note first and end with KEEP, on its own line or as the
    # last word of the note; scoring (is_keep) already treats any reply without code as keep
    lines = [line for line in section.strip().splitlines() if line.strip()]
    if not lines:
        return False
    last = lines[-1].strip()
    return re.fullmatch(r'\W*keep\W*', last, re.I) is not None or re.search(r'\bKEEP\W*$', last) is not None


def read_replies(folder, allow_keep=False):
    replies = {}
    for path in sorted(folder.glob('batch_*.txt')):
        for query_id, section in parse_reply(path.read_text(encoding='utf-8')).items():
            if is_answer(section, allow_keep):
                replies[query_id] = section
    return replies


def clipboard_copy(text):
    subprocess.run(['pbcopy'], input=text.encode('utf-8'), check=True,
                   env={**os.environ, 'LC_CTYPE': 'UTF-8'})


def clipboard_paste():
    result = subprocess.run(['pbpaste'], capture_output=True, check=True,
                            env={**os.environ, 'LC_CTYPE': 'UTF-8'})
    return result.stdout.decode('utf-8', errors='replace')


def wait(message):
    if input(f'{message} [enter, or q to quit] ').strip().lower() == 'q':
        raise SystemExit('stopped, run the same command again to resume')


def collect(folder, items, size, rule, strategy, allow_keep=False):
    """Keep asking until every query in items has a saved reply."""
    folder.mkdir(parents=True, exist_ok=True)
    while True:
        done = read_replies(folder, allow_keep)
        pending = [(qid, block) for qid, block in items if qid not in done]
        if not pending:
            return done
        batch = pending[:size]
        prompt = build_prompt([block for _, block in batch], PLAN_RULE if strategy == 'S3' else rule)
        number = len(list(folder.glob('batch_*.txt'))) + 1
        (folder / f'prompt_{number:02d}.md').write_text(prompt, encoding='utf-8')
        clipboard_copy(prompt)
        print(f'\n{strategy}: {len(pending)} queries left. Prompt is on your clipboard.')
        if strategy == 'S3':
            wait('Paste it in a NEW temporary chat and let the plans finish')
            clipboard_copy(PLAN_FOLLOW_UP)
            wait('Follow-up is on your clipboard. Paste it in the SAME chat, then copy that reply')
        else:
            wait('Paste it in a NEW temporary chat, then copy the whole reply')
        reply = clipboard_paste()
        found = [qid for qid, _ in batch if is_answer(parse_reply(reply).get(qid, ''), allow_keep)]
        # right after copying the prompt, the clipboard still holds the prompt itself
        if reply.strip() in {prompt.strip(), PLAN_FOLLOW_UP} or not found:
            print('The clipboard does not look like a reply. Nothing saved, trying this batch again.')
            continue
        (folder / f'batch_{number:02d}.txt').write_text(reply, encoding='utf-8')
        log.info(f'saved {len(found)} of {len(batch)} answers')


def execute_cached(config, runner, case, code):
    """Run code once and remember the result, so resuming does not re-run docker."""
    key = hashlib.sha256(f'{case["query_id"]}\n{code}'.encode()).hexdigest()[:20]
    folder = config.work_dir / 'exec' / key
    record = folder / 'result.json'
    if record.exists():
        return json.loads(record.read_text())
    result = runner.execute(code, case, folder)
    record.write_text(json.dumps(dict(ok=result['ok'], error=result['error'])))
    return result


def repair_chain(config, runner, case, site_dir, first_section):
    """Follow one query through the s4 rounds. Returns (final_code, next_round, block)."""
    code = extract_code(first_section)
    for round_number in range(1, config.max_repairs + 1):
        execution = execute_cached(config, runner, case, code)
        replies = read_replies(site_dir / f'S4_round{round_number}', allow_keep=True)
        section = replies.get(case['query_id'])
        if section is None:
            status = ('Execution succeeded.' if execution['ok']
                      else 'Execution error:\n' + execution['error'])
            block = (f'### QUERY {case["query_id"]}\n{json.dumps(public_input(case))}\n'
                     f'Your code:\n```python\n{code}\n```\n{status}')
            return code, round_number, block
        if execution['ok'] and is_keep(section):
            break
        # a bare KEEP on failing code leaves the failure in place
        if '```' in section:
            code = extract_code(section)
    return code, None, None


def run_chat(config, site):
    sample, examples = load_sample(config)
    runner = DockerRunner()
    runner.preflight()
    site_dir = config.work_dir / 'responses' / site
    site_dir.mkdir(parents=True, exist_ok=True)
    name_file = site_dir / 'model.txt'
    if not name_file.exists():
        name_file.write_text(input(f'Model name shown on the {site} website: ').strip() or site)
    for strategy, size in (('S1', config.batch_size), ('S2', config.s2_batch_size), ('S3', config.batch_size)):
        items = [(c['query_id'], query_block(c, strategy, examples[c['query_id']])) for c in sample]
        collect(site_dir / strategy, items, size, CODE_RULE, strategy)
    first = read_replies(site_dir / 'S1')
    for round_number in range(1, config.max_repairs + 1):
        print(f'\nrunning code in docker to build self-repair round {round_number}...')
        items = []
        for case in sample:
            _, needed, block = repair_chain(config, runner, case, site_dir, first[case['query_id']])
            if needed == round_number:
                items.append((case['query_id'], block))
        collect(site_dir / f'S4_round{round_number}', items, config.batch_size, REPAIR_RULE,
                f'S4_round{round_number}', allow_keep=True)
    print(f'\n{site} is complete')


def evaluate_code(case, code, runner, folder):
    target = folder / 'attempt-0'
    execution = runner.execute(code, case, target)
    checks = [dict(aspect='code execution', answer=execution['ok'],
                   rationale=execution['error'] or 'Code executed.')]
    if execution['ok']:
        checks += runner.evaluate(execution, case, folder)
    return dict(outcome=first_failure(checks), checks=checks,
                attempts=[dict(code=code, execution=execution)], svg=execution['svg'],
                png=execution['png'], code_path=str(target / 'input' / 'generated.py'))


def final_code(config, runner, case, site_dir, strategy, replies):
    """The code that gets scored, or None if the replies are not complete yet."""
    if strategy != 'S4':
        section = replies[strategy].get(case['query_id'])
        return None if section is None else extract_code(section)
    first = replies['S1'].get(case['query_id'])
    if first is None:
        return None
    code, needed, _ = repair_chain(config, runner, case, site_dir, first)
    return None if needed else code


def run_score(config):
    sample, examples = load_sample(config)
    responses = config.work_dir / 'responses'
    sites = [p for p in sorted(responses.glob('*')) if p.is_dir()]
    if not sites:
        raise SystemExit('nothing to score yet, run the chat command first')
    runner = DockerRunner()
    runner.preflight()
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    run_dir = (ROOT / 'outputs' / f'{config.label}-{stamp}-{uuid.uuid4().hex[:6]}').resolve()
    run_dir.mkdir(parents=True)
    with (run_dir / 'results.jsonl').open('w', encoding='utf-8') as out:
        for site in sites:
            name_file = site / 'model.txt'
            model_id = name_file.read_text().strip() if name_file.exists() else site.name
            replies = {s: read_replies(site / s) for s in ('S1', 'S2', 'S3')}
            for strategy in ('S1', 'S2', 'S3', 'S4'):
                for case in sample:
                    folder = run_dir / 'cases' / uuid.uuid4().hex[:20]
                    code = final_code(config, runner, case, site, strategy, replies)
                    if code is None:
                        details = dict(outcome='provider_error', checks=[], attempts=[],
                                       error='no reply pasted', svg=None, png=None, code_path=None)
                    else:
                        folder.mkdir(parents=True)
                        details = evaluate_code(case, code, runner, folder)
                    record = {k: v for k, v in case.items() if k not in {'ground_truth', 'reference_sql'}}
                    shots = [e['query_id'] for e in examples[case['query_id']]] if strategy == 'S2' else []
                    record.update(model=f'{site.name}-{config.label}', model_id=model_id, strategy=strategy,
                                  mode=config.label, elapsed_seconds=0, calls=[], readability='not_evaluated',
                                  example_ids=shots, truncated=False, **details)
                    out.write(json.dumps(record) + '\n')
                    out.flush()
                    log.info(f'{site.name} {strategy} {case["query_id"]}: {record["outcome"]}')
    export(run_dir)
    log.info(f'saved run: {run_dir}')


def main():
    logging.basicConfig(level=logging.INFO, format='%(message)s')
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    chat = commands.add_parser('chat', help='collect replies from one website')
    chat.add_argument('site', choices=['chatgpt', 'claude', 'gemini'])
    commands.add_parser('score', help='score everything collected so far')
    args = parser.parse_args()
    config = WebConfig()
    run_chat(config, args.site) if args.command == 'chat' else run_score(config)


if __name__ == '__main__':
    main()
