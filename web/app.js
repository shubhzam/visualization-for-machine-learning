import * as d3 from 'https://cdn.jsdelivr.net/npm/d3@7.9.0/+esm';
import { diffLines } from 'https://cdn.jsdelivr.net/npm/diff@9.0.0/+esm';
import {
  OUTCOMES, LABELS, YES_NO, conditionKey, byCondition, flipKind, flips, flipTotals, sliceList, inSlice, failedCheck,
} from './model.js';

// one entry per exported run folder; the open-model run goes here once it exists
const RUNS = ['../results/api_comparison_2026-12-07/'];

// Okabe-Ito, checked for colour-blind separation; pass is the only green
const COLOR = {
  pass: '#009E73', invalid: '#0072B2', unparseable: '#56B4E9',
  illegal_chart: '#CC79A7', illegal_data: '#D55E00', illegal_order: '#E69F00',
};
const UNCHANGED = '#d4d4d4';
const KIND_LABEL = { fixed: 'Fixed', broken: 'Broken', changed: 'Failure changed', same: 'Unchanged' };

const pct = d3.format('.1%');
const interval = (r) => `[${(r.ci_low * 100).toFixed(1)}, ${(r.ci_high * 100).toFixed(1)}]`;
const fileName = (path) => path.split('/').pop();
const state = { A: null, B: null, slice: 'all', flow: null, query: null };
let data;

const tip = d3.select('body').append('div').attr('class', 'tip').attr('hidden', true);
function hover(selection, text) {
  selection
    .on('pointermove', (event, d) => tip.attr('hidden', null).text(text(d))
      .style('left', `${event.pageX + 12}px`).style('top', `${event.pageY + 12}px`))
    .on('pointerleave', () => tip.attr('hidden', true));
}

async function getJSON(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`${url} returned ${response.status}`);
  return response.json();
}

async function load() {
  const out = { summary: [], featureSlices: {}, cases: [] };
  for (const base of RUNS) {
    const run = await getJSON(`${base}dashboard.json`);
    out.summary.push(...run.summary);
    for (const [feature, rows] of Object.entries(run.feature_slices)) (out.featureSlices[feature] ||= []).push(...rows);
    for (const c of run.cases) out.cases.push({ ...c, base });
  }
  out.truth = await getJSON('data/ground_truth.json');
  out.conditions = byCondition(out.cases);
  out.models = [...new Set(out.summary.map((r) => r.model))];
  out.strategies = [...new Set(out.summary.map((r) => r.strategy))].sort();
  out.slices = sliceList(out.featureSlices);
  return out;
}

function readHash() {
  const p = new URLSearchParams(location.hash.slice(1));
  const pick = (key, fallback) => (data.conditions.has(p.get(key)) ? p.get(key) : fallback);
  state.A = pick('A', conditionKey(data.models[0], data.strategies[0]));
  state.B = pick('B', conditionKey(data.models[0], data.strategies.at(-1)));
  state.slice = data.slices.some((s) => s.id === p.get('slice')) ? p.get('slice') : 'all';
  state.flow = p.get('flow');
  state.query = p.get('q');
}

function set(patch) {
  Object.assign(state, patch);
  render();
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries({ A: state.A, B: state.B, slice: state.slice, flow: state.flow, q: state.query })) {
    if (v) p.set(k, v);
  }
  history.replaceState(null, '', `#${p}`);
}

function render() {
  const a = data.conditions.get(state.A);
  const b = data.conditions.get(state.B);
  const slice = data.slices.find((s) => s.id === state.slice);
  const cells = flips(a, b, (c) => inSlice(c, slice));
  if (state.flow && !cells.has(state.flow) && !(state.flow in KIND_LABEL)) state.flow = null;
  drawV1();
  drawV2();
  drawV3(cells, slice);
  drawList(cells, a, slice);
  drawCase(a, b);
}

function header() {
  const queries = new Set(data.cases.map((c) => c.query_id)).size;
  const charts = new Set(data.cases.map((c) => c.chart_id)).size;
  d3.select('#subtitle').text(`${data.models.length} models × ${data.strategies.length} prompting strategies on the same `
    + `${queries} VisEval queries (${charts} charts). An output's outcome is the first VisEval check it fails. `
    + 'Pass rates carry 95% chart-clustered bootstrap intervals.');
  const keys = d3.select('#legend').selectAll('span').data([...OUTCOMES, 'same']).join('span').attr('class', 'key');
  keys.append('span').attr('class', 'swatch').style('background', (o) => COLOR[o] || UNCHANGED);
  keys.append('span').text((o) => (o === 'same' ? 'unchanged from A to B (V3)' : LABELS[o]));
  d3.select('#footer').text(`Data: ${RUNS.join(', ')} (${data.cases.length} outputs). `
    + 'Not in this run yet: the CoML4VIS reference and the rerun-churn check.');
}

function bar(g, row, width, height, label) {
  const n = row.n_evaluated;
  let x = 0;
  const parts = OUTCOMES.filter((o) => row.outcomes[o]).map((o) => {
    const part = { o, x, w: (row.outcomes[o] / n) * width, count: row.outcomes[o] };
    x += part.w;
    return part;
  });
  hover(g.selectAll('rect').data(parts).join('rect')
    .attr('x', (p) => p.x).attr('width', (p) => Math.max(1, p.w - 2)).attr('height', height)
    .attr('fill', (p) => COLOR[p.o]),
  (p) => `${label}: ${LABELS[p.o]} ${p.count} of ${n} (${pct(p.count / n)})`);
  const [lo, hi] = [row.ci_low * width, row.ci_high * width];
  g.append('path').attr('d', `M${lo},${height / 2}H${hi}M${lo},0V${height}M${hi},0V${height}`)
    .attr('stroke', '#1f1f1f').attr('stroke-width', 1.5).attr('fill', 'none').attr('pointer-events', 'none');
}

function drawV1() {
  const cellW = 118;
  const cellH = 62;
  const top = 18;
  const left = 12 + 6.5 * d3.max(data.models, (m) => m.length);
  const svg = d3.select('#v1 .chart').html('').append('svg')
    .attr('viewBox', `0 0 ${left + cellW * data.strategies.length} ${top + cellH * data.models.length}`);
  svg.selectAll('text.col').data(data.strategies).join('text').attr('class', 'col')
    .attr('x', (s, i) => left + i * cellW + 6).attr('y', 12).attr('font-weight', 600).text((s) => s);
  svg.selectAll('text.row').data(data.models).join('text').attr('class', 'row')
    .attr('x', 0).attr('y', (m, i) => top + i * cellH + 30).text((m) => m);
  for (const row of data.summary) {
    const key = conditionKey(row.model, row.strategy);
    const tag = [state.A === key && 'A', state.B === key && 'B'].filter(Boolean).join(' ');
    const g = svg.append('g').attr('class', 'clickable')
      .attr('transform', `translate(${left + data.strategies.indexOf(row.strategy) * cellW},${top + data.models.indexOf(row.model) * cellH})`)
      .on('click', (event) => set(event.shiftKey ? { B: key, flow: null } : { A: key, flow: null }));
    g.append('rect').attr('width', cellW - 8).attr('height', cellH - 8).attr('rx', 4).attr('fill', tag ? '#e9e9e9' : '#fff');
    g.append('text').attr('x', 6).attr('y', 17).attr('font-weight', 600).text(pct(row.pass_rate));
    if (tag) g.append('text').attr('x', cellW - 14).attr('y', 17).attr('text-anchor', 'end').attr('font-weight', 700).text(tag);
    g.append('text').attr('class', 'muted').attr('x', 6).attr('y', 30)
      .text(`${row.outcomes.pass || 0}/${row.n_evaluated} ${interval(row)}`);
    bar(g.append('g').attr('transform', 'translate(6,37)'), row, cellW - 20, 10, `${row.model} ${row.strategy}`);
  }
}

function drawV2() {
  const rowH = 28;
  const left = 150;
  const barW = 210;
  const width = left + barW + 125;
  const [mA, sA] = state.A.split('|');
  const [mB, sB] = state.B.split('|');
  const find = (slice, model, strategy) => (slice.id === 'all'
    ? data.summary.find((r) => r.model === model && r.strategy === strategy)
    : data.featureSlices[slice.feature].find((r) => r.model === model && r.strategy === strategy && r[slice.feature] === slice.value));
  let y = 0;
  let previous = null;
  const rows = data.slices.map((slice) => {
    const group = typeof slice.value === 'boolean' ? 'yes/no' : slice.feature || 'all';
    if (previous !== null && group !== previous) y += 8;
    previous = group;
    const row = { slice, y, A: find(slice, mA, sA), B: find(slice, mB, sB) };
    y += rowH;
    return row;
  });
  const svg = d3.select('#v2 .chart').html('').append('svg').attr('viewBox', `0 0 ${width} ${y}`);
  svg.append('defs').append('pattern').attr('id', 'hatch').attr('width', 4).attr('height', 4)
    .attr('patternUnits', 'userSpaceOnUse').attr('patternTransform', 'rotate(45)')
    .append('line').attr('y2', 4).attr('stroke', '#fff').attr('stroke-width', 1.5);
  for (const row of rows) {
    const g = svg.append('g').attr('class', 'clickable').attr('transform', `translate(0,${row.y})`)
      .on('click', () => set({ slice: row.slice.id === state.slice ? 'all' : row.slice.id, flow: null }));
    g.append('rect').attr('width', width).attr('height', rowH - 2).attr('rx', 3)
      .attr('fill', row.slice.id === state.slice ? '#e9e9e9' : '#fff');
    g.append('text').attr('x', 4).attr('y', 17).text(row.slice.label);
    g.append('text').attr('class', 'muted').attr('x', left - 20).attr('y', 17).attr('text-anchor', 'end')
      .text(`n=${(row.A || row.B).n_evaluated}`);
    ['A', 'B'].forEach((tag, i) => {
      const r = row[tag];
      if (!r) return;
      const top = 4 + i * 11;
      g.append('text').attr('class', 'muted').attr('x', left - 12).attr('y', top + 8).text(tag);
      const barG = g.append('g').attr('transform', `translate(${left},${top})`);
      bar(barG, r, barW, 8, `${row.slice.label}, ${tag}`);
      if (r.small_sample) barG.append('rect').attr('width', barW).attr('height', 8).attr('fill', 'url(#hatch)').attr('pointer-events', 'none');
      g.append('text').attr('class', 'muted').attr('x', left + barW + 8).attr('y', top + 8).text(`${pct(r.pass_rate)} ${interval(r)}`);
    });
  }
}

function drawV3(cells, slice) {
  const totals = flipTotals(cells);
  const head = d3.select('#v3-head').html('');
  head.append('div').text(`A = ${state.A.replace('|', ' ')}  →  B = ${state.B.replace('|', ' ')} · ${slice.label}`);
  const line = head.append('div').attr('class', 'totals');
  for (const kind of ['fixed', 'broken', 'changed']) {
    line.append('button').attr('class', state.flow === kind ? 'on' : null).attr('disabled', totals[kind] ? null : true)
      .text(`${KIND_LABEL[kind]} ${totals[kind]}`)
      .on('click', () => set({ flow: state.flow === kind ? null : kind, query: null }));
  }
  line.append('span').text(`Unchanged ${totals.same}`);
  line.append('span').text(`Net ${d3.format('+')(totals.net)}`);
  line.append('span').text('Rerun churn: not measured yet');

  const W = 600;
  const H = 340;
  const nodeW = 12;
  const x0 = 150;
  const x1 = W - 150 - nodeW;
  const top = 22;
  const gap = 10;
  const svg = d3.select('#v3 .chart').html('').append('svg').attr('viewBox', `0 0 ${W} ${H}`);
  const links = [...cells].map(([key, ids]) => {
    const [from, to] = key.split('>');
    return { key, from, to, ids, kind: flipKind(from, to) };
  });
  const total = d3.sum(links, (l) => l.ids.length);
  if (!total) {
    svg.append('text').attr('x', x0).attr('y', top + 20).text('No queries in this slice.');
    return;
  }
  const order = (o) => OUTCOMES.indexOf(o);
  const column = (field) => OUTCOMES.map((o) => ({ o, n: d3.sum(links.filter((l) => l[field] === o), (l) => l.ids.length) }))
    .filter((d) => d.n);
  const left = column('from');
  const right = column('to');
  const k = (H - top - 4 - gap * (Math.max(left.length, right.length) - 1)) / total;
  for (const nodes of [left, right]) {
    let y = top;
    for (const d of nodes) {
      d.y = y;
      d.h = d.n * k;
      y += d.h + gap;
    }
  }
  // ribbons stack inside each node in outcome order so they cross as little as possible
  for (const d of left) {
    let y = d.y;
    for (const l of links.filter((l) => l.from === d.o).sort((p, q) => order(p.to) - order(q.to))) {
      l.sy = y;
      y += l.ids.length * k;
    }
  }
  for (const d of right) {
    let y = d.y;
    for (const l of links.filter((l) => l.to === d.o).sort((p, q) => order(p.from) - order(q.from))) {
      l.ty = y;
      y += l.ids.length * k;
    }
  }
  const mid = (x0 + nodeW + x1) / 2;
  const ribbon = (l) => {
    const h = l.ids.length * k;
    return `M${x0 + nodeW},${l.sy}C${mid},${l.sy} ${mid},${l.ty} ${x1},${l.ty}V${l.ty + h}`
      + `C${mid},${l.ty + h} ${mid},${l.sy + h} ${x0 + nodeW},${l.sy + h}Z`;
  };
  const chosen = (l) => !state.flow || state.flow === l.key || state.flow === l.kind;
  svg.append('text').attr('x', x0).attr('y', 12).attr('font-weight', 700).text('A');
  svg.append('text').attr('x', x1).attr('y', 12).attr('font-weight', 700).text('B');
  hover(svg.append('g').selectAll('path').data(links).join('path').attr('class', 'clickable')
    .attr('d', ribbon).attr('fill', (l) => (l.kind === 'same' ? UNCHANGED : COLOR[l.to]))
    .attr('opacity', (l) => (chosen(l) ? 0.85 : 0.25))
    .on('click', (event, l) => set({ flow: state.flow === l.key ? null : l.key, query: null })),
  (l) => `${LABELS[l.from]} → ${LABELS[l.to]}: ${l.ids.length} quer${l.ids.length === 1 ? 'y' : 'ies'}`);
  for (const [nodes, x, anchor, dx] of [[left, x0, 'end', -6], [right, x1, 'start', nodeW + 6]]) {
    const g = svg.append('g');
    g.selectAll('rect').data(nodes).join('rect').attr('x', x).attr('y', (d) => d.y)
      .attr('width', nodeW).attr('height', (d) => d.h).attr('fill', (d) => COLOR[d.o]);
    g.selectAll('text').data(nodes).join('text').attr('x', x + dx).attr('y', (d) => d.y + d.h / 2 + 4)
      .attr('text-anchor', anchor).text((d) => `${LABELS[d.o]} ${d.n}`);
  }
}

function drawList(cells, a, slice) {
  const entries = [...cells].flatMap(([key, ids]) => {
    const [from, to] = key.split('>');
    return ids.map((id) => ({ id, key, from, to, kind: flipKind(from, to) }));
  });
  const shown = entries.filter((e) => !state.flow || e.key === state.flow || e.kind === state.flow)
    .sort((p, q) => (p.kind === 'same') - (q.kind === 'same') || OUTCOMES.indexOf(p.from) - OUTCOMES.indexOf(q.from)
      || OUTCOMES.indexOf(p.to) - OUTCOMES.indexOf(q.to) || d3.ascending(p.id, q.id));
  let what = 'all';
  if (state.flow in KIND_LABEL) what = KIND_LABEL[state.flow].toLowerCase();
  else if (state.flow) what = state.flow.split('>').map((o) => LABELS[o]).join(' → ');
  d3.select('#list-head').text(`${shown.length} queries (${what}) · ${slice.label}. Changed outcomes first; click one to open it.`);
  const li = d3.select('#v4-list .list').html('').selectAll('li').data(shown).join('li')
    .attr('class', (e) => (e.id === state.query ? 'on' : null))
    .on('click', (event, e) => set({ query: e.id }));
  li.append('span').attr('class', 'swatch').style('background', (e) => COLOR[e.from]).attr('title', (e) => `A: ${LABELS[e.from]}`);
  li.append('span').attr('class', 'swatch').style('background', (e) => COLOR[e.to]).attr('title', (e) => `B: ${LABELS[e.to]}`);
  li.append('span').attr('class', 'id').text((e) => e.id);
  li.append('span').attr('class', 'type').text((e) => a.get(e.id).features.chart_type);
  li.append('span').attr('class', 'text').text((e) => a.get(e.id).query);
}

function drawCase(a, b) {
  const root = d3.select('#case').html('');
  const ca = a.get(state.query);
  const cb = b.get(state.query);
  if (!ca || !cb) {
    root.append('p').attr('class', 'hint').text('Pick a query in the V4 list to see its ground truth, both charts and the code change.');
    return;
  }
  const truth = data.truth[ca.chart_id];
  const features = Object.entries(YES_NO).filter(([f]) => ca.features[f]).map(([, label]) => label.toLowerCase());
  root.append('h2').text(ca.query);
  root.append('p').attr('class', 'meta').text([ca.query_id, `database ${ca.db_id}`, ca.features.chart_type,
    ca.features.hardness, ...features, `tables given: ${ca.tables.map(fileName).join(', ')}`].join(' · '));
  if (!truth) {
    root.append('p').attr('class', 'flag').text('No ground truth exported for this chart; rerun scripts/export_ground_truth.py.');
    return;
  }
  if (truth.tables_not_given.length) {
    root.append('p').attr('class', 'flag').text(`The ground-truth SQL also reads ${truth.tables_not_given.join(', ')}, `
      + 'a table VisEval never gave the model.');
  }
  root.append('p').attr('class', 'vql').text(truth.vql);
  const panels = root.append('div').attr('class', 'panels');
  groundTruth(panels.append('figure'), truth.vis_obj);
  generated(panels.append('figure'), 'A', state.A, ca);
  generated(panels.append('figure'), 'B', state.B, cb);

  const codeA = ca.attempts.at(-1)?.code || '';
  const codeB = cb.attempts.at(-1)?.code || '';
  root.append('h3').text(codeA === codeB ? 'Code: the same in A and B' : 'Code: A → B (- removed, + added)');
  const pre = root.append('pre');
  for (const part of diffLines(codeA, codeB)) {
    const mark = part.added ? '+ ' : part.removed ? '- ' : '  ';
    const text = part.value.replace(/\n$/, '').split('\n').map((l) => mark + l).join('\n');
    pre.append('span').attr('class', part.added ? 'add' : part.removed ? 'del' : null).text(`${text}\n`);
  }
}

function generated(fig, tag, key, c) {
  const caption = fig.append('figcaption');
  caption.append('span').text(`${tag}: ${key.replace('|', ' ')}`);
  caption.append('span').attr('class', 'swatch').style('background', COLOR[c.outcome]);
  caption.append('span').text(LABELS[c.outcome]);
  if (c.png) {
    fig.append('img').attr('src', c.base + c.png).attr('alt', `Chart drawn by ${key.replace('|', ' ')}`);
  } else {
    const error = String(c.attempts.at(-1)?.execution?.error || 'No chart was saved.');
    fig.append('pre').attr('class', 'error').text(error.trim().split('\n').slice(-12).join('\n'));
  }
  const failed = failedCheck(c);
  let message = 'All VisEval checks passed.';
  if (failed) message = c.png ? `${failed.aspect} failed: ${failed.rationale}` : `${failed.aspect} failed (error above).`;
  fig.append('p').attr('class', 'check').text(message);
}

// redraw the expected chart from VisEval's vis_obj, in matplotlib's default colours
function groundTruth(fig, vo) {
  const series = vo.y_data.map((y, i) => ({ name: String(vo.classify[i] ?? vo.y_name), x: vo.x_data[i] ?? vo.x_data[0], y }));
  const points = d3.sum(series, (s) => s.y.length);
  fig.append('figcaption').text(`Ground truth: ${vo.chart}${vo.classify.length ? `, ${vo.classify.length} groups` : ''}, ${points} points`);
  const W = 420;
  const H = 315;
  const m = { top: 8, right: 10, bottom: 74, left: 52 };
  const svg = fig.append('svg').attr('viewBox', `0 0 ${W} ${H}`);
  const color = d3.scaleOrdinal(series.map((s) => s.name), d3.schemeCategory10);
  if (vo.chart === 'pie') {
    drawPie(svg, series[0], H);
    return;
  }
  // VisEval can store an unsorted line in y order, so x is sorted unless the query asked for an order
  const raw = [...new Map(series.flatMap((s) => s.x).map((v) => [String(v), v])).values()];
  const stored = vo.chart === 'bar' || vo.sort?.channel === 'x';
  const cats = (stored ? raw : [...raw].sort(d3.ascending)).map(String);
  const numericX = vo.chart === 'scatter' && series.every((s) => s.x.every((v) => typeof v === 'number'));
  let x;
  if (numericX) x = d3.scaleLinear(d3.extent(series.flatMap((s) => s.x)), [m.left, W - m.right]).nice();
  else if (vo.chart === 'bar') x = d3.scaleBand(cats, [m.left, W - m.right]).padding(0.2);
  else x = d3.scalePoint(cats, [m.left, W - m.right]).padding(0.5);
  const xOf = (v) => (numericX ? x(v) : x(String(v)));
  const values = series.flatMap((s) => s.y);
  let domain = d3.extent(values);
  if (vo.chart === 'bar') {
    domain = [Math.min(0, domain[0]), d3.max(cats, (cat) => d3.sum(series, (s) => s.y[s.x.map(String).indexOf(cat)] || 0))];
  }
  const y = d3.scaleLinear(domain, [H - m.bottom, m.top]).nice();

  const shorten = (t) => (String(t).length > 14 ? `${String(t).slice(0, 13)}…` : String(t));
  const step = Math.ceil(cats.length / 16);
  const xAxis = numericX ? d3.axisBottom(x).ticks(6)
    : d3.axisBottom(x).tickValues(cats.filter((c, i) => i % step === 0)).tickFormat(shorten);
  const ticks = svg.append('g').attr('class', 'axis').attr('transform', `translate(0,${H - m.bottom})`).call(xAxis).selectAll('text');
  if (!numericX) ticks.attr('transform', 'rotate(-35)').attr('text-anchor', 'end').attr('dx', '-0.5em').attr('dy', '0.2em');
  svg.append('g').attr('class', 'axis').attr('transform', `translate(${m.left},0)`).call(d3.axisLeft(y).ticks(5));
  svg.append('text').attr('class', 'muted').attr('x', (m.left + W - m.right) / 2).attr('y', H - 4)
    .attr('text-anchor', 'middle').text(String(vo.x_name).slice(0, 60));
  svg.append('text').attr('class', 'muted').attr('transform', `translate(11,${(H - m.bottom) / 2}) rotate(-90)`)
    .attr('text-anchor', 'middle').text(String(vo.y_name).slice(0, 50));

  const marks = svg.append('g');
  if (vo.chart === 'bar') {
    const base = new Map(cats.map((c) => [c, 0]));
    for (const s of series) {
      const rows = s.x.map((v, j) => {
        const cat = String(v);
        const row = { cat, value: s.y[j], from: base.get(cat), name: s.name };
        base.set(cat, row.from + s.y[j]);
        return row;
      });
      hover(marks.append('g').selectAll('rect').data(rows).join('rect')
        .attr('x', (r) => x(r.cat)).attr('width', x.bandwidth())
        .attr('y', (r) => y(Math.max(r.from, r.from + r.value))).attr('height', (r) => Math.abs(y(r.from) - y(r.from + r.value)))
        .attr('fill', color(s.name)),
      (r) => `${series.length > 1 ? `${r.name}, ` : ''}${r.cat}: ${r.value}`);
    }
  } else {
    for (const s of series) {
      const pts = s.x.map((v, j) => ({ x: v, y: s.y[j], name: s.name })).sort((p, q) => xOf(p.x) - xOf(q.x));
      if (vo.chart === 'line') {
        marks.append('path').attr('d', d3.line((p) => xOf(p.x), (p) => y(p.y))(pts))
          .attr('fill', 'none').attr('stroke', color(s.name)).attr('stroke-width', 2);
      }
      hover(marks.append('g').selectAll('circle').data(pts).join('circle')
        .attr('cx', (p) => xOf(p.x)).attr('cy', (p) => y(p.y)).attr('r', vo.chart === 'line' ? 3 : 4)
        .attr('fill', color(s.name)).attr('stroke', '#fff').attr('stroke-width', 1),
      (p) => `${series.length > 1 ? `${p.name}: ` : ''}(${p.x}, ${p.y})`);
    }
  }
  if (series.length > 1) {
    const keys = fig.append('div').attr('class', 'meta');
    for (const s of series) {
      const key = keys.append('span').attr('class', 'key').style('margin-right', '12px');
      key.append('span').attr('class', 'swatch').style('background', color(s.name));
      key.append('span').text(s.name);
    }
  }
}

function drawPie(svg, s, H) {
  const color = d3.scaleOrdinal(s.x.map(String), d3.schemeCategory10);
  const r = H / 2 - 32;
  const g = svg.append('g').attr('transform', `translate(${r + 8},${H / 2})`);
  hover(g.selectAll('path').data(d3.pie().sort(null)(s.y)).join('path')
    .attr('d', d3.arc().innerRadius(0).outerRadius(r)).attr('fill', (d) => color(String(s.x[d.index])))
    .attr('stroke', '#fff').attr('stroke-width', 1),
  (d) => `${s.x[d.index]}: ${s.y[d.index]}`);
  const shown = s.x.slice(0, 14);
  const legend = svg.append('g').attr('transform', `translate(${2 * r + 24},16)`);
  shown.forEach((label, i) => {
    const name = String(label).length > 16 ? `${String(label).slice(0, 15)}…` : String(label);
    legend.append('rect').attr('y', i * 18).attr('width', 10).attr('height', 10).attr('fill', color(String(label)));
    legend.append('text').attr('x', 15).attr('y', i * 18 + 9).text(`${name} (${s.y[i]})`);
  });
  if (s.x.length > shown.length) legend.append('text').attr('class', 'muted').attr('y', shown.length * 18 + 9).text(`and ${s.x.length - shown.length} more`);
}

try {
  data = await load();
  header();
  readHash();
  render();
  d3.select('#status').text('');
  window.addEventListener('hashchange', () => {
    readHash();
    render();
  });
} catch (error) {
  d3.select('#status').text(`Could not load the dashboard: ${error.message}. `
    + 'Serve the repository root with "python -m http.server" and open /web/.');
  throw error;
}
