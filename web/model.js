// Data logic for the dashboard, kept free of the DOM so tests/test_web_model.mjs can run it in node.

// pass first, then the first failing check in VisEval's order
export const OUTCOMES = ['pass', 'invalid', 'unparseable', 'illegal_chart', 'illegal_data', 'illegal_order'];

export const LABELS = {
  pass: 'pass', invalid: 'invalid code', unparseable: 'unparseable', illegal_chart: 'wrong chart type',
  illegal_data: 'wrong data', illegal_order: 'wrong order',
};

export const conditionKey = (model, strategy) => `${model}|${strategy}`;

export function byCondition(cases) {
  const out = new Map();
  for (const c of cases) {
    if (!OUTCOMES.includes(c.outcome)) throw new Error(`unexpected outcome ${c.outcome} for ${c.query_id}`);
    const key = conditionKey(c.model, c.strategy);
    if (!out.has(key)) out.set(key, new Map());
    if (out.get(key).has(c.query_id)) throw new Error(`${c.query_id} appears twice in ${key}`);
    out.get(key).set(c.query_id, c);
  }
  return out;
}

export function flipKind(from, to) {
  if (from === to) return 'same';
  if (to === 'pass') return 'fixed';
  if (from === 'pass') return 'broken';
  return 'changed';
}

export function flips(a, b, keep = () => true) {
  const cells = new Map();
  for (const [id, ca] of a) {
    const cb = b.get(id);
    if (!cb || !keep(ca)) continue;
    const key = `${ca.outcome}>${cb.outcome}`;
    if (!cells.has(key)) cells.set(key, []);
    cells.get(key).push(id);
  }
  return cells;
}

export function flipTotals(cells) {
  const totals = { fixed: 0, broken: 0, changed: 0, same: 0 };
  for (const [key, ids] of cells) totals[flipKind(...key.split('>'))] += ids.length;
  return { ...totals, net: totals.fixed - totals.broken };
}

// V2 rows: every chart type and hardness level, and the "yes" side of each yes/no feature
const ORDER = {
  chart_type: ['Bar', 'Pie', 'Line', 'Scatter', 'Stacked Bar', 'Grouping Line', 'Grouping Scatter'],
  hardness: ['Easy', 'Medium', 'Hard', 'Extra Hard'],
};
export const YES_NO = {
  join: 'Join', multi_table: 'Multiple tables', sort: 'Sort required', binning: 'Binning',
  three_channels: 'Third channel',
};

export function sliceList(featureSlices) {
  const rows = [{ id: 'all', label: 'All queries' }];
  for (const [feature, values] of Object.entries(ORDER)) {
    const present = new Set(featureSlices[feature].map((r) => r[feature]));
    for (const v of values) if (present.has(v)) rows.push({ id: `${feature}=${v}`, feature, value: v, label: v });
  }
  for (const [feature, label] of Object.entries(YES_NO)) {
    if (featureSlices[feature].some((r) => r[feature] === true)) rows.push({ id: `${feature}=true`, feature, value: true, label });
  }
  return rows;
}

export function inSlice(c, slice) {
  return slice.id === 'all' || c.features[slice.feature] === slice.value;
}

export function failedCheck(c) {
  return (c.checks || []).find((check) => !check.answer) || null;
}
