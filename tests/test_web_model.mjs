// Checks web/model.js against the numbers export_run.py already wrote.
// Usage: node tests/test_web_model.mjs results/api_comparison_2026-12-07
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import * as M from '../web/model.js';

const run = process.argv[2];
const dash = JSON.parse(readFileSync(join(run, 'dashboard.json'), 'utf8'));
const summary = JSON.parse(readFileSync(join(run, 'summary.json'), 'utf8'));
const conditions = M.byCondition(dash.cases);

const counts = (cases) => {
  const out = {};
  for (const c of cases) out[c.outcome] = (out[c.outcome] || 0) + 1;
  return out;
};

assert.equal(conditions.size, summary.length);
for (const row of summary) {
  const cases = [...conditions.get(M.conditionKey(row.model, row.strategy)).values()];
  assert.deepEqual(counts(cases), row.outcomes, `${row.model} ${row.strategy}`);
  assert.equal(cases.length, row.n_evaluated);
}

for (const [model, flows] of Object.entries(dash.flows)) {
  const cells = M.flips(conditions.get(M.conditionKey(model, 'S1')), conditions.get(M.conditionKey(model, 'S4')));
  const mine = [...cells].map(([key, ids]) => [key, [...ids].sort()]).sort();
  const theirs = flows.map((f) => [`${f.source}>${f.target}`, [...f.query_ids].sort()]).sort();
  assert.deepEqual(mine, theirs, model);
  console.log(model, 'S1 -> S4', M.flipTotals(cells));
}

let sliceRows = 0;
for (const [feature, rows] of Object.entries(dash.feature_slices)) {
  for (const row of rows) {
    const slice = { id: 'x', feature, value: row[feature] };
    const cases = [...conditions.get(M.conditionKey(row.model, row.strategy)).values()].filter((c) => M.inSlice(c, slice));
    assert.deepEqual(counts(cases), row.outcomes, `${feature}=${row[feature]} ${row.model} ${row.strategy}`);
    sliceRows += 1;
  }
}

const OUTCOME_OF = {
  'code execution': 'invalid', 'surface-form check': 'invalid', deconstruction: 'unparseable',
  'chart type check': 'illegal_chart', 'data check': 'illegal_data', 'order check': 'illegal_order',
};
for (const c of dash.cases) {
  const failed = M.failedCheck(c);
  assert.equal(failed ? OUTCOME_OF[failed.aspect] : 'pass', c.outcome, c.query_id);
}

const slices = M.sliceList(dash.feature_slices);
console.log(`ok: ${summary.length} conditions, ${sliceRows} slice rows, ${dash.cases.length} cases, ${slices.length} V2 rows`);
