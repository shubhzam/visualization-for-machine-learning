"""Run S1-S4 on the 70-query sample straight through each provider's API.

Every raw API response is saved as JSON under api_runs/responses/<model>/<strategy>/.
Prompts, batching, self-repair and scoring are the same as web_chat.py.

Usage (project root, Docker running for S4 and scoring):
  put ANTHROPIC_API_KEY=..., OPENAI_API_KEY=..., GEMINI_API_KEY=... in the project .env (or export them)
  python scripts/api_chat.py run anthropic <model> --limit 10    # smoke test, check the cost
  python scripts/api_chat.py run anthropic <model>
  python scripts/api_chat.py run openai <model>
  python scripts/api_chat.py run gemini <model>
  python scripts/api_chat.py status
  python scripts/api_chat.py score
Progress lives in api_runs/progress.sqlite (new / in_progress / completed per query), so a rerun
of the same command skips finished work and never pays for a reply that was already saved.
Add --skip-repair to collect S1-S3 without Docker; rerun without it later to add S4.
"""
import argparse
import json
import logging
import os
import re
import sqlite3
import ssl
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import web_chat as web

log = logging.getLogger('api_chat')


@dataclass(frozen=True)
class ApiConfig:
    work_dir: Path = web.ROOT / 'api_runs'
    # a batch of 10 code answers is ~4-6k tokens, the rest is headroom for thinking models
    max_output_tokens: int = 16000
    timeout_seconds: int = 600
    max_retries: int = 6
    retry_base_seconds: float = 5.0
    # how many times in a row a batch may come back with nothing usable before we stop
    max_stalls: int = 3
    db_name: str = 'progress.sqlite'


# provider: (key env var, endpoint, url override env var for testing)
PROVIDERS = {
    'anthropic': ('ANTHROPIC_API_KEY', 'https://api.anthropic.com/v1/messages', 'CHARTBREAK_ANTHROPIC_URL'),
    'openai': ('OPENAI_API_KEY', 'https://api.openai.com/v1/chat/completions', 'CHARTBREAK_OPENAI_URL'),
    'gemini': ('GEMINI_API_KEY', 'https://generativelanguage.googleapis.com/v1beta/openai/chat/completions',
               'CHARTBREAK_GEMINI_URL'),
    'vllm': ('VLLM_API_KEY', 'http://localhost:8000/v1/chat/completions', 'CHARTBREAK_VLLM_URL'),
    # openrouter, one key per model (each key has its own credit limit)
    'openrouter_qwen': ('OPENROUTER_QWEN_API_KEY', 'https://openrouter.ai/api/v1/chat/completions',
                        'CHARTBREAK_OPENROUTER_URL'),
    'openrouter_llama': ('OPENROUTER_LLAMA_API_KEY', 'https://openrouter.ai/api/v1/chat/completions',
                         'CHARTBREAK_OPENROUTER_URL'),
}
# out of credit means stop, not retry
OUT_OF_MONEY = ('insufficient_quota', 'credit balance', 'billing', 'exceeded your current quota')


class Progress:
    """One row per (model, strategy, query): new -> in_progress -> completed."""

    def __init__(self, path, model):
        path.parent.mkdir(parents=True, exist_ok=True)
        # several terminals share this file, so wait for locks instead of failing
        self.db = sqlite3.connect(path, timeout=60)
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.execute("""CREATE TABLE IF NOT EXISTS progress (
            model TEXT, strategy TEXT, query_id TEXT,
            status TEXT NOT NULL CHECK (status IN ('new', 'in_progress', 'completed')),
            batch INTEGER, attempts INTEGER NOT NULL DEFAULT 0, updated_at TEXT,
            PRIMARY KEY (model, strategy, query_id))""")
        self.model = model
        if model:
            # rows still in_progress were cut off by a crash or ctrl-c, so they go back to new
            with self.db:
                reset = self.db.execute("UPDATE progress SET status='new', updated_at=? "
                                        "WHERE model=? AND status='in_progress'", (now(), model)).rowcount
            if reset:
                log.info(f'{reset} queries were in progress when the last run stopped, back to new')

    def add(self, strategy, ids):
        with self.db:
            self.db.executemany("INSERT OR IGNORE INTO progress (model, strategy, query_id, status, updated_at) "
                                "VALUES (?, ?, ?, 'new', ?)", [(self.model, strategy, q, now()) for q in ids])

    def mark(self, strategy, ids, status, batch=None):
        bump = 1 if status == 'in_progress' else 0
        with self.db:
            self.db.executemany("UPDATE progress SET status=?, batch=COALESCE(?, batch), "
                                "attempts=attempts+?, updated_at=? WHERE model=? AND strategy=? AND query_id=?",
                                [(status, batch, bump, now(), self.model, strategy, q) for q in ids])

    def completed(self, strategy):
        rows = self.db.execute("SELECT query_id FROM progress WHERE model=? AND strategy=? AND status='completed'",
                               (self.model, strategy))
        return {row[0] for row in rows}

    def report(self):
        rows = self.db.execute("SELECT model, strategy, status, COUNT(*) FROM progress "
                               "GROUP BY model, strategy, status ORDER BY model, strategy, status").fetchall()
        if not rows:
            print('nothing tracked yet')
        for model, strategy, status, count in rows:
            print(f'{model:40} {strategy:10} {status:12} {count}')


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def reply_text(provider, response):
    """Pull (text, stop reason, (input tokens, output tokens)) out of a raw response."""
    if provider == 'anthropic':
        text = ''.join(b.get('text', '') for b in response.get('content', []) if b.get('type') == 'text')
        usage = response.get('usage', {})
        return text, response.get('stop_reason'), (usage.get('input_tokens', 0), usage.get('output_tokens', 0))
    choice = response['choices'][0]
    usage = response.get('usage') or {}
    return (choice['message'].get('content') or '', choice.get('finish_reason'),
            (usage.get('prompt_tokens', 0), usage.get('completion_tokens', 0)))


def load_env(path):
    """Read KEY=VALUE lines from .env. Keys already exported in the shell win."""
    if not path.exists():
        return
    for line in path.read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, value = line.removeprefix('export ').split('=', 1)
        value = value.strip().strip('"').strip("'")
        # an empty value in the template should not hide a key exported in the shell
        if value:
            os.environ.setdefault(key.strip(), value)


def ssl_context():
    # python.org builds on macOS often ship without root certificates, certifi fixes that
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


class Client:
    def __init__(self, config, provider, model, extra):
        key_env, default_url, url_env = PROVIDERS[provider]
        self.key = os.environ.get(key_env)
        if not self.key:
            raise SystemExit(f'set {key_env} first')
        self.config, self.provider, self.model, self.extra = config, provider, model, extra
        self.url = os.environ.get(url_env, default_url)
        self.use_temperature = True
        self.context = ssl_context()
        self.usage = dict(calls=0, input_tokens=0, output_tokens=0)

    def body(self, messages):
        if self.provider == 'anthropic':
            body = dict(model=self.model, max_tokens=self.config.max_output_tokens,
                        system=web.SYSTEM, messages=messages)
        else:
            limit_key = 'max_completion_tokens' if self.provider == 'openai' else 'max_tokens'
            body = {'model': self.model, limit_key: self.config.max_output_tokens,
                    'messages': [{'role': 'system', 'content': web.SYSTEM}] + messages}
        if self.use_temperature:
            body['temperature'] = 0
        body.update(self.extra)
        return body

    def headers(self):
        if self.provider == 'anthropic':
            return {'x-api-key': self.key, 'anthropic-version': '2023-06-01',
                    'content-type': 'application/json'}
        return {'authorization': f'Bearer {self.key}', 'content-type': 'application/json'}

    def post(self, body):
        """Send one request, retrying rate limits and server errors."""
        for attempt in range(self.config.max_retries):
            request = urllib.request.Request(self.url, data=json.dumps(body).encode(),
                                             headers=self.headers(), method='POST')
            try:
                with urllib.request.urlopen(request, timeout=self.config.timeout_seconds,
                                            context=self.context) as response:
                    return json.loads(response.read())
            except urllib.error.HTTPError as error:
                detail = error.read().decode(errors='replace')[-2000:]
                if any(word in detail.lower() for word in OUT_OF_MONEY):
                    raise SystemExit(f'{self.provider} is out of credit:\n{detail}')
                # some newer models only accept their default temperature
                if error.code == 400 and 'temperature' in detail and 'temperature' in body:
                    log.warning(f'{self.model} rejects temperature, retrying without it')
                    self.use_temperature = False
                    body = {k: v for k, v in body.items() if k != 'temperature'}
                    continue
                if error.code not in (408, 409, 429) and error.code < 500:
                    raise SystemExit(f'{self.provider} returned {error.code}:\n{detail}')
                log.warning(f'{self.provider} returned {error.code}, retry {attempt + 1}')
            except (urllib.error.URLError, TimeoutError) as error:
                log.warning(f'network error ({error}), retry {attempt + 1}')
            time.sleep(self.config.retry_base_seconds * 2 ** attempt)
        raise SystemExit(f'{self.provider} kept failing, rerun the same command to resume')

    def chat(self, messages, save_to):
        """One call. Saves the raw request and response as json, returns the reply text."""
        body = self.body(messages)
        started = time.time()
        response = self.post(body)
        save_to.write_text(json.dumps(dict(provider=self.provider, model=self.model, request=body,
                                           response=response,
                                           elapsed_seconds=round(time.time() - started, 1)),
                                      indent=1), encoding='utf-8')
        text, stop, used = reply_text(self.provider, response)
        if stop in ('max_tokens', 'length'):
            log.warning(f'reply hit the output limit, some queries may be missing ({save_to.name})')
        self.usage['calls'] += 1
        self.usage['input_tokens'] += used[0]
        self.usage['output_tokens'] += used[1]
        log.info(f'{self.model}: {self.usage["calls"]} calls, {self.usage["input_tokens"]:,} in / '
                 f'{self.usage["output_tokens"]:,} out tokens so far')
        return text


def restore_ids(text, ids):
    """Put back a query id the model shortened in a header, e.g. '### QUERY 1413' for '1413@y_name@ASC:0'.

    Seen in S3: the plan step abbreviates the ids and the code step copies them. Only a header whose
    short id matches exactly one requested id is rewritten. The raw reply stays untouched in call_*.json.
    """
    by_prefix = {}
    for qid in ids:
        by_prefix.setdefault(re.split('[@:]', qid)[0], []).append(qid)

    def fix(match):
        token = match.group(2)
        full = by_prefix.get(token, [])
        if token in ids or len(full) != 1:
            return match.group(0)
        return match.group(1) + full[0] + match.group(3)
    return re.sub(r'^([#\t *`]*QUERY\s+)([^\s*`:]+)([\t *:`]*)$', fix, text, flags=re.M)


def fix_query_space(text, ids, where=''):
    """Put back the missing space in a header, e.g. '### QUERY988@x_name@DESC:0' for '988@x_name@DESC:0'.

    Seen with Qwen2.5-Coder: the same reply comes back on every re-ask at temperature 0, so without this
    the run stops. Only a header whose id is exactly one of the requested ids is rewritten, anything else
    stays unparsed as before. The raw reply stays untouched in call_*.json. Every fix is logged, also to
    api_runs/header_fixes.tsv, so they can be counted.
    """
    def fix(match):
        if match.group(2) not in ids:
            return match.group(0)
        log.info(f'header fix: added the space after QUERY for {match.group(2)} ({where})')
        if where:
            with (ApiConfig.work_dir / 'header_fixes.tsv').open('a', encoding='utf-8') as out:
                out.write('\t'.join([now(), *where.split('/'), match.group(2)]) + '\n')
        return f'{match.group(1)} {match.group(2)}{match.group(3)}'
    return re.sub(r'^([#\t *`]*QUERY)([^\s*`]+:\d+)([\t *:`]*)$', fix, text, flags=re.M)


def answered(text, ids, allow_keep):
    parsed = web.parse_reply(text)
    return [qid for qid in ids if web.is_answer(parsed.get(qid, ''), allow_keep)]


def recover(folder, allow_keep):
    """A call whose json was saved but whose batch file was not (crash in between) is not paid twice."""
    for call in sorted(folder.glob('call_*.json')):
        number = call.stem.split('_')[1]
        if call.stem.endswith('_plan') or any((folder / f'{kind}_{number}.txt').exists()
                                               for kind in ('batch', 'rejected')):
            continue
        saved = json.loads(call.read_text(encoding='utf-8'))
        text = reply_text(saved['provider'], saved['response'])[0]
        prompt = folder / f'prompt_{number}.md'
        if prompt.exists():
            asked = list(web.parse_reply(prompt.read_text(encoding='utf-8')))
            text = restore_ids(fix_query_space(text, asked, f'{folder.parent.name}/{folder.name}/{number}'), asked)
        ids = list(web.parse_reply(text))
        kind = 'batch' if answered(text, ids, allow_keep) else 'rejected'
        (folder / f'{kind}_{number}.txt').write_text(text, encoding='utf-8')
        log.info(f'recovered {call.name} from disk as {kind}_{number}.txt, no new call needed')


def make_collect(config, client, progress):
    """Replacement for web_chat.collect that calls the api and checkpoints every batch."""
    def collect(folder, items, size, rule, strategy, allow_keep=False):
        folder.mkdir(parents=True, exist_ok=True)
        progress.add(strategy, [qid for qid, _ in items])
        stalls = 0
        while True:
            recover(folder, allow_keep)
            done = web.read_replies(folder, allow_keep)
            # the saved replies on disk are the truth, the table mirrors them
            progress.mark(strategy, [qid for qid, _ in items if qid in done], 'completed')
            pending = [(qid, block) for qid, block in items if qid not in done]
            if not pending:
                return done
            batch = pending[:size]
            ids = [qid for qid, _ in batch]
            prompt = web.build_prompt([block for _, block in batch],
                                      web.PLAN_RULE if strategy == 'S3' else rule)
            number = len(list(folder.glob('batch_*.txt'))) + len(list(folder.glob('rejected_*.txt'))) + 1
            prompt_file = folder / f'prompt_{number:02d}.md'
            same_prompt = prompt_file.exists() and prompt_file.read_text(encoding='utf-8') == prompt
            prompt_file.write_text(prompt, encoding='utf-8')
            progress.mark(strategy, ids, 'in_progress', batch=number)
            log.info(f'{strategy}: {len(pending)} queries left, sending {len(batch)} (batch {number})')
            messages = [{'role': 'user', 'content': prompt}]
            if strategy == 'S3':
                plan_file = folder / f'call_{number:02d}_plan.json'
                if same_prompt and plan_file.exists():
                    # the plans for this exact batch were already paid for before a crash
                    saved = json.loads(plan_file.read_text(encoding='utf-8'))
                    plan = reply_text(saved['provider'], saved['response'])[0]
                    log.info(f'reusing saved plans from {plan_file.name}')
                else:
                    plan = client.chat(messages, plan_file)
                messages += [{'role': 'assistant', 'content': plan},
                             {'role': 'user', 'content': web.PLAN_FOLLOW_UP}]
            reply = client.chat(messages, folder / f'call_{number:02d}.json')
            reply = restore_ids(fix_query_space(reply, ids, f'{folder.parent.name}/{strategy}/{number:02d}'), ids)
            found = answered(reply, ids, allow_keep)
            if not found:
                stalls += 1
                (folder / f'rejected_{number:02d}.txt').write_text(reply, encoding='utf-8')
                progress.mark(strategy, ids, 'new')
                if stalls >= config.max_stalls:
                    raise SystemExit(f'no usable reply after {stalls} tries, check {folder}')
                continue
            stalls = 0
            (folder / f'batch_{number:02d}.txt').write_text(reply, encoding='utf-8')
            progress.mark(strategy, found, 'completed')
            # skipped queries go back to new and are asked again in the next batch
            progress.mark(strategy, [q for q in ids if q not in found], 'new')
            log.info(f'saved {len(found)} of {len(batch)} answers')
    return collect


class NoDocker:
    """Lets S1-S3 run without Docker when self-repair is skipped."""
    def preflight(self):
        pass


def run(config, args):
    client = Client(config, args.provider, args.model, json.loads(args.extra))
    folder_name = args.model.replace('/', '_')
    name_file = config.work_dir / 'responses' / folder_name / 'model.txt'
    name_file.parent.mkdir(parents=True, exist_ok=True)
    name_file.write_text(args.model)
    progress = Progress(config.work_dir / config.db_name, folder_name)
    web.collect = make_collect(config, client, progress)
    if args.limit:
        full = web.load_sample
        web.load_sample = lambda c: (lambda s, e: (s[:args.limit], e))(*full(c))
    if args.skip_repair:
        web.DockerRunner = NoDocker
    shared = web.WebConfig(work_dir=config.work_dir, label='api', max_repairs=0 if args.skip_repair else 2)
    web.run_chat(shared, folder_name)
    log.info(f'done. usage this session: {client.usage}')
    progress.report()


def main():
    logging.basicConfig(level=logging.INFO, format='%(message)s')
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest='command', required=True)
    runner = commands.add_parser('run', help='collect replies from one model')
    runner.add_argument('provider', choices=sorted(PROVIDERS))
    runner.add_argument('model', help='exact model id, also the folder name')
    runner.add_argument('--limit', type=int, default=0, help='only the first N queries (smoke test)')
    runner.add_argument('--skip-repair', action='store_true', help='S1-S3 only, no Docker needed')
    runner.add_argument('--extra', default='{}',
                        help='json merged into every request, e.g. \'{"reasoning_effort": "low"}\'')
    commands.add_parser('status', help='show new / in_progress / completed counts')
    commands.add_parser('score', help='score everything collected so far')
    args = parser.parse_args()
    load_env(web.ROOT / '.env')
    config = ApiConfig()
    if args.command == 'status':
        Progress(config.work_dir / config.db_name, None).report()
    elif args.command == 'score':
        web.run_score(web.WebConfig(work_dir=config.work_dir, label='api'))
    else:
        run(config, args)


if __name__ == '__main__':
    main()
