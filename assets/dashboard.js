// The dashboard page. Figures that follow the filters are added up here from sums and counts per group.
// Everything else was calculated by the engine on all rows, and is marked "All rows".

// ---- small helpers
const ROWS = {name: 'Rows', agg: 'sum', rate: false, unit: ''};
const p1 = v => new Intl.NumberFormat('en', {maximumFractionDigits: 1}).format(v);
const label = m => m === ROWS ? 'Rows' : `${m.name} (${m.rate ? 'share' : m.agg === 'sum' ? 'total' : 'average'})`;
const share = v => v == null ? '-' : p1(100 * v) + '%';
const plus = (v, u) => v == null ? '-' : (v > 0 ? '+' : '') + full(v, u);
const press = (t, f, cls) => { const b = el('button', {type: 'button', class: cls}, t); b.addEventListener('click', f); return b; };
const pick = (text, opts, value, on) => { const s = el('select', {}, opts.map(([v, t]) => el('option', {value: v}, t))); s.value = value; s.addEventListener('change', () => on(s.value)); return {node: el('label', {}, text, s), s}; };
const allRows = () => el('span', {class: 'tag', title: 'Calculated by the engine on all rows. The filters do not change it.'}, 'All rows');
const title = (t, all) => el('h3', {dir: 'auto'}, t, all ? allRows() : null);
const facts = pairs => { const p = pairs.filter(x => x && x[1] != null && x[1] !== ''); return p.length ? el('dl', {class: 'facts'}, p.map(([k, v]) => el('div', {}, T('dt', k + ':'), T('dd', String(v))))) : null; };
const note = (...k) => el('p', {class: 'sub'}, ...k);

function download(blob, name) { const u = URL.createObjectURL(blob), a = el('a', {href: u, download: name.replace(/[\\/:*?"<>|]+/g, ' ').trim()}); a.click(); setTimeout(() => URL.revokeObjectURL(u), 5000); }
function csv(rows) {
  const c = v => { v = v == null ? '' : typeof v === 'string' && /^[=+\-@\t\r]/.test(v) && !/^[+-]?[\d.,]+%?$/.test(v) ? "'" + v : String(v); return /[",\n\r]/.test(v) ? '"' + v.replaceAll('"', '""') + '"' : v; };
  return new Blob(['\ufeff' + rows.map(r => r.map(c).join(',')).join('\r\n')], {type: 'text/csv'});
}
function picture(box, name, type) {                 // a chart as an image, with its title and without open color variables
  const svg = box.querySelector('svg'), css = getComputedStyle(document.documentElement), solve = t => t.replace(/var\((--[\w-]+)\)/g, (_, v) => css.getPropertyValue(v).trim());
  const [, , w, h] = svg.getAttribute('viewBox').split(' ').map(Number), P = 20, top = 44, W = w + 2 * P, H = h + top + P, copy = svg.cloneNode(true);
  for (const e of [copy, ...copy.querySelectorAll('*')]) for (const a of ['fill', 'stroke', 'style']) if (e.hasAttribute(a)) e.setAttribute(a, solve(e.getAttribute(a)));
  for (const [k, v] of Object.entries({x: P, y: top, width: w, height: h, overflow: 'visible'})) copy.setAttribute(k, v);
  const out = sv('svg', {xmlns: 'http://www.w3.org/2000/svg', width: W, height: H, viewBox: `0 0 ${W} ${H}`});
  out.append(sv('style', {}, solve('text{font:12px "Segoe UI",system-ui,sans-serif;fill:var(--ink2)}text.v{fill:var(--ink)}')), sv('rect', {width: W, height: H, style: solve('fill:var(--surface)')}),
    sv('text', {x: P, y: 28, style: solve('font-size:15px;font-weight:600;fill:var(--ink)')}, name), copy);
  const text = new XMLSerializer().serializeToString(out);
  if (type === 'svg') return download(new Blob([text], {type: 'image/svg+xml'}), name + '.svg');
  const img = new Image(); img.onload = () => { const c = el('canvas', {width: 2 * W, height: 2 * H}), g = c.getContext('2d'); g.scale(2, 2); g.drawImage(img, 0, 0); c.toBlob(b => b && download(b, name + '.png')); };
  img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(text);
}

// A table that is always fully open. Long ones scroll, and say how many rows they hold.
const numeric = v => typeof v === 'number' || /^(-|None|Missed|[<+-]?[\d.,]+ ?[%KMBT]?)$/.test(String(v ?? '-'));
function grid(cols, rows, o = {}) {
  const right = cols.map((_, i) => rows.length > 0 && rows.some(r => /\d/.test(String(r[i] ?? ''))) && rows.every(r => numeric(r[i])));
  const cell = (t, v, i) => el(t, {dir: 'auto', class: right[i] ? 'n' : null}, v == null ? '-' : typeof v === 'number' ? full(v) : v);
  const long = rows.length > 25, t = el('table', {}, el('thead', {}, el('tr', {}, cols.map((c, i) => o.head ? o.head(c, i, right[i]) : cell('th', c, i)))), el('tbody', {}, rows.map(r => el('tr', {}, r.map((v, i) => cell('td', v, i))))));
  return el('div', {}, el('div', {class: long ? 'scroll tall' : 'scroll', tabindex: 0, role: 'group', 'aria-label': o.name || 'Table'}, t),
    el('div', {class: 'tools'}, long ? el('span', {class: 'sub'}, `${full(rows.length)} rows${o.of > rows.length ? ` of ${full(o.of)}` : ''}. Scroll inside the table to see all.`) : null, o.name ? press('Download CSV', () => download(csv([cols, ...rows]), o.name + '.csv'), 'plain') : null));
}
const tableCard = (name, cols, rows, o = {}) => el('div', {class: 'card'}, title(name, o.all), o.text ? note(o.text) : null, grid(cols, rows, {name, ...o}));

// ---- charts
const quant = (a, p) => { const k = (a.length - 1) * p, f = Math.floor(k); return a[f] + (a[Math.min(f + 1, a.length - 1)] - a[f]) * (k - f); };
function corr(x, y) { const n = x.length, a = x.reduce((p, q) => p + q, 0) / n, b = y.reduce((p, q) => p + q, 0) / n; let xy = 0, xx = 0, yy = 0; for (let i = 0; i < n; i++) { const u = x[i] - a, v = y[i] - b; xy += u * v; xx += u * u; yy += v * v; } return xx && yy ? xy / Math.sqrt(xx * yy) : null; }
function keyStats(c) {
  const u = c.unit || '';
  if (c.type === 'bar') { const o = c.values.map((v, i) => [v, c.labels[i]]).filter(x => x[0] != null).sort((a, b) => b[0] - a[0]); return o.length > 1 ? [['Highest', `${o[0][1]}, ${short(o[0][0], u)}`], ['Lowest', `${o[o.length - 1][1]}, ${short(o[o.length - 1][0], u)}`]] : []; }
  if (c.type === 'pie') { const s = c.values.reduce((a, b) => a + b, 0), i = c.values.indexOf(Math.max(...c.values)); return [['Total', short(s, u)], ['Largest part', `${c.labels[i]}, ${share(c.values[i] / s)}`]]; }
  if (c.type === 'line') return c.series.filter(s => !s.ref).slice(0, 1).flatMap(s => { const v = s.values.map((y, i) => [y, c.x[i]]).filter(x => x[0] != null); if (!v.length) return []; const o = [...v].sort((a, b) => b[0] - a[0]), z = v[v.length - 1]; return [['Latest', `${short(z[0], u)} (${z[1]})`], ['Highest', `${short(o[0][0], u)} (${o[0][1]})`], ['Lowest', `${short(o[o.length - 1][0], u)} (${o[o.length - 1][1]})`]]; });
  if (c.type === 'box') { const o = c.boxes.map((b, i) => [b[2], c.labels[i]]).sort((a, b) => b[0] - a[0]); return o.length > 1 ? [['Highest median', `${o[0][1]}, ${short(o[0][0], u)}`], ['Lowest median', `${o[o.length - 1][1]}, ${short(o[o.length - 1][0], u)}`]] : [['Median', short(o[0][0], u)]]; }
  if (c.type === 'scatter') { const r = corr(c.x, c.y); return [['Points drawn', full(c.x.length)], ['Correlation of the points', r == null ? null : (Math.abs(r) < .005 ? 0 : r).toFixed(2)]]; }
  if (c.type === 'hist') return [['Rows drawn', full(c.counts.reduce((a, b) => a + b, 0))]];
  if (c.type === 'heatmap') { let best = null; c.labels.forEach((a, i) => c.labels.forEach((b, j) => { const v = c.matrix[i][j]; if (j < i && v != null && (!best || Math.abs(v) > Math.abs(best[0]))) best = [v, a, b]; })); return best ? [['Strongest pair', `${best[1]} and ${best[2]}, ${best[0].toFixed(2)}`]] : []; }
  if (c.type === 'matrix') { let hi = null, lo = null; c.matrix.forEach((r, i) => r.forEach((v, j) => { if (v == null) return; if (!hi || v > hi[0]) hi = [v, c.rows[i], c.cols[j]]; if (!lo || v < lo[0]) lo = [v, c.rows[i], c.cols[j]]; })); return hi ? [['Highest', `${hi[1]} · ${hi[2]}, ${short(hi[0], u)}`], ['Lowest', `${lo[1]} · ${lo[2]}, ${short(lo[0], u)}`]] : []; }
  return [];
}
let painters = [];
function card(c, o = {}) {
  const box = el('div', {class: 'chart'}), [head, rows] = rowsOf(c), k = el('div', {class: 'card', 'data-k': o.key || c.type + c.title}, title(c.title, o.all), c.subtitle ? T('p', c.subtitle, 'sub') : null, o.choose ? el('div', {class: 'bar choose'}, o.choose.map(x => x.node)) : null, box);
  if (c.type === 'line' && c.series.length > 1) k.append(el('div', {class: 'legend'}, c.series.map((s, i) => el('span', {}, el('i', {style: `border-color:${s.ref ? 'var(--ink2)' : `var(--s${i + 1})`};${s.ref ? 'border-top-style:dashed' : ''}`}), s.name))));
  const f = facts([...(o.facts || []), ...keyStats(c)]); if (f) k.append(f);
  k.append(el('div', {class: 'tools'}, press('Data (CSV)', () => download(csv([head, ...rows]), c.title + '.csv'), 'plain'), press('SVG', () => picture(box, c.title, 'svg'), 'plain'), press('PNG', () => picture(box, c.title, 'png'), 'plain')));
  if (c.type !== 'scatter') k.append(el('div', {class: 'quiet'}, table(head, rows)));      // the same values for screen readers
  painters.push([box, () => { const w = box.clientWidth; if (w > 50 && draw[c.type]) box.replaceChildren(draw[c.type](c, w)); }]);
  return k;
}
const paint = () => { painters = painters.filter(([b]) => b.isConnected); painters.forEach(([, f]) => f()); };
const pair = k => { k = k.flat().filter(Boolean); return k.length ? el('div', {class: 'two'}, k) : null; };

// ---- figures that follow the filters
const ranged = (S, q) => S.time && (q.from > 0 || q.to < S.time.periods.length - 1);
// Adds up the groups that pass the filters. Averages divide the summed values by the summed counts.
function sums(S, q, by, skip, from = q.from, to = q.to, all) {
  const c = S.cells, k = S.measures.length, o = new Map(), r = all ? false : from !== q.from || to !== q.to || ranged(S, q);
  for (let i = 0; i < c.n.length; i++) {
    if (!all) { if (r && (c.p[i] < from || c.p[i] > to)) continue; let bad = false; for (let d = 0; d < q.f.length; d++) if (d !== skip && q.f[d] >= 0 && c.d[d][i] !== q.f[d]) { bad = true; break; } if (bad) continue; }
    const g = by == null ? 0 : typeof by === 'function' ? by(i) : by === 'p' ? c.p[i] : c.d[by][i];
    let a = o.get(g); if (!a) o.set(g, a = {n: 0, s: Array(k).fill(0), c: Array(k).fill(0)});
    a.n += c.n[i]; for (let j = 0; j < k; j++) { a.s[j] += c.s[j][i]; a.c[j] += c.c[j][i]; }
  }
  return o;
}
function val(S, a, j) { if (!a) return null; if (j < 0 || j >= S.measures.length) return a.n; const m = S.measures[j]; return a.c[j] ? m.agg === 'sum' ? a.s[j] : a.s[j] / a.c[j] * (m.rate ? 100 : 1) : null; }
function trend(S, q, j) {
  const m = j < 0 ? ROWS : S.measures[j], o = sums(S, q, 'p', null), x = [], v = [], miss = [], P = new Set(S.time.partial);
  for (let i = q.from; i <= q.to; i++) if (!P.has(i)) { const y = val(S, o.get(i), j); x.push(S.time.periods[i]); v.push(y == null && m.agg === 'sum' && !o.has(i) ? 0 : y); if (y == null && o.has(i)) miss.push(S.time.periods[i]); }
  return {x, v, miss};
}
function kpi(S, q, j) {
  const m = j < 0 ? ROWS : S.measures[j], v = val(S, sums(S, q).get(0), j); let sub = '';
  if (v != null && ranged(S, q)) {
    const n = q.to - q.from + 1, P = S.time.partial, a = q.from - n, ok = a >= 0 && !P.some(i => i >= a && i <= q.to), b = ok ? val(S, sums(S, q, null, null, a, q.from - 1).get(0), j) : null;
    if (b) sub = (m.rate || m.unit === '%' ? `${v >= b ? '+' : ''}${p1(v - b)} points` : `${v >= b ? '+' : ''}${p1(100 * (v - b) / Math.abs(b))}%`) + ` vs the ${n > 1 ? n + ' ' + S.time.word + 's' : S.time.word} before`;
  }
  if (!sub && v != null && (ranged(S, q) || q.f.some(x => x >= 0))) { const t = val(S, sums(S, q, null, null, 0, 0, true).get(0), j); if (m.agg === 'sum' && t > 0 && v >= 0 && v <= t) sub = `${p1(100 * v / t)}% of all`; else if (t != null) sub = `${short(t, m.unit)} overall`; }
  return tile(label(m), v == null ? 'Missed' : short(v, m.unit), sub, full(v, m.unit));
}
const tile = (name, value, sub, hint) => el('div', {class: 'card', title: hint}, T('span', name, 'sub'), T('b', String(value)), el('span', {class: 'sub', dir: 'auto'}, sub || '\u00a0'));
// Single values behind the distribution charts, for the rows that pass the filters.
function pts(S, q) { const P = S.points, o = []; if (!P) return o; const r = ranged(S, q); for (let i = 0; i < (P.v.find(Boolean) || []).length; i++) if (!(r && (P.p[i] < q.from || P.p[i] > q.to)) && q.f.every((v, d) => v < 0 || P.d[d][i] === v)) o.push(i); return o; }
function boxOf(v) { v.sort((a, b) => a - b); const a = quant(v, .25), m = quant(v, .5), b = quant(v, .75), w = 1.5 * (b - a), c = v.filter(x => x >= a - w && x <= b + w); return [c[0], a, m, b, c[c.length - 1], v.length, v.length - c.length]; }
const based = (S, n) => S.points.of > S.points.v.find(Boolean).length ? `Based on ${full(n)} randomly chosen rows, rounded. ` : `Based on ${full(n)} rows, rounded values. `;
function histOf(S, v, m) {
  v.sort((a, b) => a - b); const a = quant(v, .25), b = quant(v, .75), w = 3 * (b - a), lo = w ? Math.max(v[0], a - w) : v[0], hi = w ? Math.min(v[v.length - 1], b + w) : v[v.length - 1], e = ticks(lo, hi, 16), n = Array(e.length - 1).fill(0); let out = 0;
  for (const x of v) { const i = e.findIndex((_, k) => k < n.length && x >= e[k] && (x < e[k + 1] || (k === n.length - 1 && x === e[k + 1]))); if (i < 0) out++; else n[i]++; }
  return {type: 'hist', title: `How ${m.name} is spread`, subtitle: based(S, v.length) + (out ? `${full(out)} unusual value(s) lie outside this chart.` : ''), edges: e, counts: n, xlabel: m.name, unit: m.unit};
}
const few = t => el('div', {class: 'card'}, el('h3', {}, t), el('p', {class: 'sub'}, 'Fewer than 5 rows match the filters, so this chart is not drawn.'));

// ---- findings, and reasons why something is not shown
const at = id => 'f-' + id;
const strength = {high: 'Strong evidence', medium: 'Moderate evidence', low: 'Weak evidence: a lead, not a conclusion'};
const finding = (f, tag = 'li', cls) => el(tag, {id: at(f.id), dir: 'auto', class: cls}, f.statement, el('span', {class: 'sub'}, ` ${f.caveat || ''} ${strength[f.strength] || ''} (${f.id}).`.replace(/\s+/g, ' ')));
const KIND = {impossible: 'Not possible with this data', not_requested: 'Not requested', failed: 'This analysis failed'};
const HELP = {impossible: '', not_requested: ' Add it to the plan and run the analysis again to see it here.', failed: ' The full error is in the results folder of this run.'};
function reasons(S, blocks) {                       // [[state key, name], ...] with the same reason are told once
  const by = new Map(); for (const [k, n] of blocks) { const s = S.state[k]; if (!s.ok) { const key = s.kind + s.why; by.set(key, [s, [...(by.get(key)?.[1] || []), n]]); } }
  return [...by.values()].map(([s, n]) => el('div', {class: 'none', 'data-kind': s.kind}, el('p', {}, el('strong', {}, `${n.join(', ')}: ${KIND[s.kind].toLowerCase()}.`)), T('p', s.why + HELP[s.kind], 'sub')));
}
function verdictBox(v) {
  return el('div', {class: 'verdict v-' + v.level}, el('b', {}, ({ready: '✓ ', caveats: '! ', revise: '✗ '})[v.level] + v.label), v.level === 'ready' ? null : list([...v.fix, ...v.caveats]));
}

// ---- page frame
const view = el('div', {id: 'view'}), side = el('nav', {id: 'side', 'aria-label': 'Sections'});
let S, q;
function sect(id, name, question) {
  const s = el('section', {id}, el('h2', {}, name), question ? el('p', {class: 'sub'}, question) : null);
  view.append(s); side.append(el('a', {href: '#' + id}, name)); return s;
}
// One broken part shows its error and leaves the rest of the page working. In print mode it stops the page, so the export notices.
function part(parent, f) { try { parent.append(...[f()].flat().filter(Boolean)); } catch (e) { if (PRINT) { setTimeout(() => { throw e; }); throw e; } console.error(e); parent.append(el('div', {class: 'none broken'}, el('p', {}, 'This part could not be shown.'), T('p', String(e), 'sub'))); } }
function follow(parent, f) { const zone = el('div', {}); parent.append(zone); live.push(() => { zone.replaceChildren(); part(zone, f); }); }
let status = () => {};
function refresh() {
  const a = document.activeElement, k = a?.closest('[data-k]')?.dataset.k, i = k ? [...a.closest('[data-k]').querySelectorAll('[tabindex],button,select')].indexOf(a) : -1;
  status(); live.forEach(f => f()); paint();
  if (i >= 0) [...document.querySelectorAll('[data-k]')].find(e => e.dataset.k === k)?.querySelectorAll('[tabindex],button,select')[i]?.focus();
}
function frame(name, sub) {
  app.append(side, view); side.append(T('b', name), el('p', {class: 'sub'}, sub));
}
function others(current) {
  if (!D.nav.length) return;
  side.append(el('p', {class: 'group'}, 'Dashboards'), el('a', {href: 'dashboard.html', 'aria-current': current ? null : 'page'}, 'All datasets'), D.nav.map(n => el('a', {href: encodeURIComponent(n.href), 'aria-current': n.name === current ? 'page' : null}, n.title)));
}
function spy() {
  const links = [...side.querySelectorAll('a[href^="#"]')], secs = links.map(a => document.getElementById(a.hash.slice(1)));
  const mark = () => { let i = secs.findIndex(s => s.getBoundingClientRect().bottom > 140); if (i < 0) i = secs.length - 1; links.forEach((a, k) => { if (k === i) { if (!a.hasAttribute('aria-current')) { a.setAttribute('aria-current', 'true'); if (side.scrollWidth > side.clientWidth) side.scrollLeft = a.offsetLeft - 40; } } else a.removeAttribute('aria-current'); }); };
  addEventListener('scroll', mark, {passive: true}); mark();
}

// ---- one dataset
const STAGES = {descriptive: 1, diagnostic: 1, predictive: 1, prescriptive: 1};
const stageOf = (r, f) => f && f.evidence && f.evidence.correlation != null ? 'diagnostic' : STAGES[f && f.stage] ? f.stage : f && f.stage === 'quality' ? 'quality' : STAGES[r.stage] ? r.stage : 'descriptive';
const LINKS = /^(Statistical tests|Correlations|Cross-tabulation|Pairwise)/;
const findingsOf = stage => S.results.flatMap(r => r.findings.filter(f => stageOf(r, f) === stage));
const tablesOf = stage => S.results.flatMap(r => r.tables.filter(t => (LINKS.test(t.title) ? 'diagnostic' : stageOf(r)) === stage));
const caveatsOf = (stage, shown) => S.results.filter(r => stageOf(r) === stage).flatMap(r => r.caveats).filter(c => !shown.includes(c.replace(/\.+$/, '.')));
function keyFindings(stage, blocks = []) {
  const f = findingsOf(stage), c = caveatsOf(stage, blocks.map(k => S.state[k].why));
  return [f.length ? finding(f[0], 'p', 'lead') : null, f.length > 1 ? el('ul', {class: 'f'}, f.slice(1).map(x => finding(x))) : null, c.length ? el('div', {class: 'note'}, list(c)) : null];
}
const tables = stage => pair(tablesOf(stage).map(t => tableCard(t.title, t.columns, t.rows, {all: true})));

function overview() {
  const Q = S.quality, types = {}; for (const c of Q.columns) types[c.type] = (types[c.type] || 0) + 1;
  const s = sect('overview', 'Overview', '');
  part(s, () => [verdictBox(S.verdict), el('div', {class: 'tiles'}, tile('Records', full(S.rows), Q.rows !== S.rows ? `${full(Q.rows)} before cleaning` : 'All kept in cleaning'),
    tile('Columns', full(Q.columns.length), Object.entries(types).map(([k, n]) => `${n} ${k}`).join(', ')), tile('Missing values', full(Q.missing), `${share(Q.missing / Q.cells)} of all cells`),
    tile('Duplicate records', full(Q.duplicates), `${share(Q.duplicates / Q.rows)} of rows`), tile('Data quality score', Q.score == null ? 'No score' : p1(100 * Q.score) + ' / 100', Q.score == null ? Q.why : 'Average of three shares, see Data Quality'))]);
  part(s, () => {
    const I = S.insights, strong = S.results.flatMap(r => r.findings).filter(f => f.strength === 'high' && f.stage !== 'quality').sort((a, b) => (a.stage === 'descriptive') - (b.stage === 'descriptive')).slice(0, 5);
    if (I) return el('div', {class: 'card'}, title('Summary', true), T('p', I.headline, 'lead'), T('p', I.summary), el('p', {class: 'kind'}, 'AI interpretation, checked against the figures.'));
    return strong.length ? el('div', {class: 'card'}, title('Summary', true), list(strong.map(f => f.statement)), el('p', {class: 'kind'}, 'Automatic: the strongest statistical findings. No written summary exists yet.')) : null;
  });
  s.append(el('h3', {class: 'top'}, 'Key performance indicators'));
  follow(s, () => sums(S, q).get(0) ? el('div', {class: 'tiles'}, [...new Set([q.m, ...S.measures.map((_, i) => i), -1])].slice(0, 6).map(i => kpi(S, q, i))) : nothing());
}
const nothing = () => el('p', {class: 'note'}, 'No rows match these filters. Clear one of them to see figures again.');

function descriptive() {
  const s = sect('descriptive', 'Descriptive Analysis', 'What happened?');
  part(s, () => keyFindings('descriptive', ['trend']));
  follow(s, () => {
    const j = q.m, m = j < 0 ? ROWS : S.measures[j], out = []; if (!sums(S, q).get(0)) return nothing();
    if (S.time) {
      const t = trend(S, q, j), P = S.time.partial.filter(i => i >= q.from && i <= q.to).map(i => S.time.periods[i]);
      out.push(t.x.length > 1 ? card({type: 'line', title: `${label(m)} by ${S.time.word}`, subtitle: ['How the measure moved over time.', P.length ? `Incomplete ${S.time.word}s are counted in the figures but not drawn: ${P.join(', ')}.` : '', t.miss.length ? `Gap: every value is Missed in ${t.miss.join(', ')}.` : ''].filter(Boolean).join(' '), x: t.x, unit: m.unit, series: [{name: m.name, values: t.v}]}, {key: 'trend'})
        : el('p', {class: 'sub'}, `Fewer than two complete ${S.time.word}s are selected, so there is no line to draw.`));
    }
    let pie = false; const bars = S.dims.map((d, k) => {
      const o = sums(S, q, k, k), a = [...o].map(([g, x]) => [g, val(S, x, j)]).filter(x => x[1] != null).sort((x, y) => d.ordered ? x[0] - y[0] : y[1] - x[1]), n = a.length; let b = a.slice(0, 12);
      if (q.f[k] >= 0 && !b.some(x => x[0] === q.f[k])) { const h = a.find(x => x[0] === q.f[k]); if (h) b = [...b.slice(0, 11), h]; }
      if (!b.length) return null;
      const sel = b.findIndex(x => x[0] === q.f[k]), whole = !pie && !d.ordered && m.agg === 'sum' && !m.rate && n >= 2 && n <= 6 && b.every(x => x[1] >= 0) && b.some(x => x[1] > 0); if (whole) pie = true;
      return card({type: whole ? 'pie' : 'bar', title: `${label(m)} by ${d.name}`, subtitle: (whole ? 'Parts of the whole. ' : n > 12 ? `${d.ordered ? 'First' : 'Top'} 12 of ${n} groups. ` : 'All groups compared. ') + `Select a ${whole ? 'part' : 'bar'} to filter the page.`, labels: b.map(x => d.values[x[0]]), values: b.map(x => x[1]), unit: m.unit, sel: sel < 0 ? null : sel, pick: i => { q.f[k] = q.f[k] === b[i][0] ? -1 : b[i][0]; refresh(); }}, {key: 'by' + k});
    });
    const v = S.points && m !== ROWS && !m.rate ? pts(S, q).map(i => S.points.v[j][i]).filter(x => x != null) : null, spread = [];
    if (v) { if (v.length < 5) spread.push(few(`How ${m.name} is spread`)); else {
      const h = histOf(S, v, m), n = v.length, avg = v.reduce((a, b) => a + b, 0) / n;
      spread.push(card(h, {facts: [['Mean', full(avg, m.unit)], ['Median', full(quant(v, .5), m.unit)], ['Middle half', `${full(quant(v, .25), m.unit)} to ${full(quant(v, .75), m.unit)}`]]}));
      const d = S.dims[q.b], at = pts(S, q), g = d ? d.values.map(() => []) : []; if (d) for (const i of at) { const x = S.points.v[j][i]; if (x != null) g[S.points.d[q.b][i]].push(x); }
      let k = d ? d.values.map((n, i) => [n, g[i]]).filter(x => x[1].length >= 5).map(([n, v]) => [n, boxOf(v)]) : [[m.name, boxOf(v)]]; if (d && !d.ordered) k.sort((a, b) => b[1][2] - a[1][2]); const all = k.length; k = k.slice(0, 12);
      if (k.length) spread.push(card({type: 'box', title: d ? `Spread of ${m.name} by ${d.name}` : `Spread of ${m.name}`, subtitle: based(S, k.reduce((a, x) => a + x[1][5], 0)) + 'Box: middle half. Line: median.' + (all > 12 ? ` Top 12 of ${all}.` : ''), labels: k.map(x => x[0]), boxes: k.map(x => x[1]), unit: m.unit}, {key: 'box', choose: S.dims.length > 1 ? [pick('Group by', S.dims.map((d, i) => [i, d.name]), q.b, v => { q.b = +v; refresh(); })] : null}));
    } }
    return [...out, pair(bars), pair(spread), v ? null : m !== ROWS && !m.rate ? note('Histogram and box plot are left out, because this file was built without single values (--no-points).') : null];
  });
  part(s, () => S.numeric.length ? tableCard('Statistical summary', ['Column', 'Rows', 'Missing', 'Total', 'Mean', 'Median', 'Mode', 'Minimum', 'Maximum', 'Std deviation', ...S.more],
    S.numeric.map(n => { const f = v => full(v, n.unit); return [n.name, n.rows, n.missing, n.total == null ? '-' : f(n.total), f(n.mean), f(n.median), n.mode.values.length ? n.mode.values.map(f).join('; ') + (n.mode.tied > 3 ? `; and ${n.mode.tied - 3} more` : '') + ` (${full(n.mode.count)} times each)`.replace(n.mode.tied > 1 ? '' : ' each', '') : 'None', f(n.min), f(n.max), f(n.std), ...(n.more || [])]; }), {all: true, text: 'A total appears only where adding the values up makes sense. The mode is "None" when no value repeats.'})
    : el('div', {class: 'none'}, el('p', {}, 'This dataset has no numeric column, so there are no means, medians or spreads.')));
  part(s, () => pair(S.frequencies.map(f => tableCard(`Frequency of ${f.name}`, ['Value', 'Rows', 'Share'], f.values.map(([v, n, p]) => [v, full(n), share(p)]), {all: true}))));
  part(s, () => { const own = new Set(S.dims.map(d => d.name)), c = S.results.filter(r => !['explorer', 'timeseries'].includes(r.agent)).flatMap(r => stageOf(r) === 'descriptive' ? r.charts : []); return [pair(c.map(x => card(x, {all: true}))), tables('descriptive'), ...reasons(S, [['trend', 'Trend']])]; });
}

function diagnostic() {
  const s = sect('diagnostic', 'Diagnostic Analysis', 'Why did it happen?'), chartsOf = a => S.results.find(r => r.agent === a)?.charts || [];
  s.append(el('p', {class: 'sub'}, 'These results show what is linked to the outcome. A link alone does not prove a cause.'));
  part(s, () => keyFindings('diagnostic', ['why', 'change']));
  part(s, () => [pair([...S.results.filter(r => stageOf(r) === 'diagnostic').flatMap(r => r.charts).map(c => card(c, {all: true})), ...chartsOf('explorer').filter(c => c.type === 'heatmap').map(c => card(c, {all: true})),
    ...chartsOf('timeseries').filter(c => (c.marks || []).length).map(c => card({...c, title: `Unusual periods: ${c.title}`}, {all: true}))]), ...reasons(S, [['why', 'Causes and factors'], ...(S.state.why.ok ? [['change', 'Change over time']] : []), ['corr', 'Correlation map']])]);
  follow(s, () => {
    const j = q.m, m = j < 0 ? ROWS : S.measures[j], out = []; if (!sums(S, q).get(0)) return nothing();
    if (S.points && m !== ROWS && !m.rate) {
      const V = k => S.points.v[k], o = S.measures.map((x, i) => [i, x.name]).filter(([i]) => i !== j && V(i));
      if (o.length) { if (!o.some(x => x[0] === q.x)) q.x = o[0][0]; const a = pts(S, q).filter(i => V(j)[i] != null && V(q.x)[i] != null), p = a.slice(0, 600);
        out.push(p.length < 5 ? few(`${m.name} against ${S.measures[q.x].name}`) : card({type: 'scatter', title: `${m.name} against ${S.measures[q.x].name}`, subtitle: `Each point is one row. ${full(p.length)} of ${full(sums(S, q).get(0).n)} matching rows drawn, rounded values.`, x: p.map(i => V(q.x)[i]), y: p.map(i => V(j)[i]), xlabel: S.measures[q.x].name, ylabel: m.name, unit: m.unit, xunit: S.measures[q.x].unit}, {key: 'scatter', choose: o.length > 1 ? [pick('Compare with', o, q.x, v => { q.x = +v; refresh(); })] : null})); }
    }
    if (S.dims.length > 1) {
      const [a, b] = q.h, A = S.dims[a], B = S.dims[b], n = B.values.length, o = sums(S, q, i => S.cells.d[a][i] * n + S.cells.d[b][i]), R = [...A.values.keys()].filter(i => B.values.some((_, k) => o.has(i * n + k))).slice(0, 15), K = [...B.values.keys()].filter(k => R.some(i => o.has(i * n + k))).slice(0, 12), dims = S.dims.map((d, i) => [i, d.name]);
      out.push(card({type: 'matrix', title: `${label(m)} by ${A.name} and ${B.name}`, subtitle: 'Groups compared two ways at once. Stronger color means higher.' + (A.values.length > 15 || B.values.length > 12 ? ' Only the first groups are shown.' : ''), rows: R.map(i => A.values[i]), cols: K.map(k => B.values[k]), matrix: R.map(i => K.map(k => val(S, o.get(i * n + k), j))), unit: m.unit}, {key: 'matrix', choose: S.dims.length > 2 ? [
        pick('Rows', dims, a, v => { if (+v === q.h[1]) q.h[1] = q.h[0]; q.h[0] = +v; refresh(); }), pick('Columns', dims, b, v => { if (+v === q.h[0]) q.h[0] = q.h[1]; q.h[1] = +v; refresh(); })] : null}));
    }
    return pair(out);
  });
  part(s, () => tables('diagnostic'));
}

function predictive() {
  const s = sect('predictive', 'Predictive Analysis', 'What might happen?'), F = S.forecast, M = S.model, X = S.test, unit = S.measures.find(m => m.col === S.target)?.unit || '';
  part(s, () => keyFindings('predictive', ['forecast', 'model']));
  part(s, () => {
    const out = [], own = S.results.filter(r => stageOf(r) === 'predictive' && r.agent !== 'modeler').flatMap(r => r.charts);
    if (S.state.forecast.ok) {
      const word = {D: 'day', W: 'week', M: 'month', Q: 'quarter', Y: 'year'}[F.freq], weak = F.skill_vs_last_value <= 0;
      out.push(...own.map(c => card(c, {all: true, facts: [['Method', F.method], ['Typical error', share(F.relative_error)], ['Compared with repeating the last value', weak ? 'no better, so read this as a reference line and not a forecast' : share(F.skill_vs_last_value) + ' smaller error']]})));
      if (S.past.length > 1) { const e = S.past.reduce((a, p) => a + Math.abs(p[1] - p[2]), 0) / S.past.length; out.push(card({type: 'line', title: `Actual against predicted, one ${word} ahead`, subtitle: `Each prediction used only the ${word}s before it. The method was chosen on an overlapping stretch, so real errors may be somewhat larger.`, x: S.past.map(p => p[0]), unit, series: [{name: 'Actual', values: S.past.map(p => p[1])}, {name: 'Predicted', values: S.past.map(p => p[2])}]}, {all: true, facts: [['Average miss', full(e, unit)]]})); }
    } else out.push(...own.map(c => card(c, {all: true})));
    if (S.state.model.ok) {
      const how = S.time ? 'the most recent 20% of rows' : 'a random 20% of rows', weak = M.useful ? [] : [['Result', 'no better than a simple guess, so do not use it for decisions']];
      if (X.kind === 'yesno') out.push(card({type: 'line', title: `Predicted and actual rate of ${S.target}`, subtitle: `Tested on ${how}, which the model never saw. Rows are sorted from least to most likely and cut into tenths.`, x: X.tenths.map((_, i) => `Tenth ${i + 1}`), unit: '%', series: [{name: 'Actual', values: X.tenths.map(t => t[1])}, {name: 'Predicted', values: X.tenths.map(t => t[0])}]}, {all: true, facts: [...weak, ['Rows tested', full(X.of)], ['AUC (0.5 is guessing)', M.auc?.toFixed(2)]]}));
      else if (X.actual) out.push(card({type: 'scatter', title: `Actual against predicted ${S.target}`, subtitle: `Tested on ${how}, which the model never saw. On the line, prediction and reality agree.`, x: X.predicted, y: X.actual, xlabel: 'Predicted', ylabel: 'Actual', unit, xunit: unit, fit: [1, 0]}, {all: true, facts: [...weak, ['Rows tested', full(X.of)], ['Typical miss', full(M.mae, unit)], ['When always guessing the average', full(M.baseline_mae, unit)]]}));
      out.push(card({type: 'hist', title: X.kind === 'yesno' ? `Distribution of predicted chances of ${S.target}` : `Distribution of prediction errors for ${S.target}`, subtitle: X.kind === 'yesno' ? 'How many tested rows received each predicted chance.' : 'Actual minus predicted. Values near zero are good predictions.', edges: X.spread.edges, counts: X.spread.counts, unit: X.kind === 'yesno' ? '%' : unit, xlabel: X.kind === 'yesno' ? 'Predicted chance' : 'Error'}, {all: true, facts: [X.spread.outside ? ['Most extreme rows not drawn', full(X.spread.outside)] : null, X.bias != null ? ['Average error', plus(X.bias, unit)] : null]}));
    }
    const L = S.line; if (S.state.line.ok && L.px) out.push(card({type: 'scatter', title: `Regression of ${S.target} on ${L.x}`, subtitle: `Straight line fitted to ${full(L.rows)} rows; ${full(L.px.length)} drawn. ${L.x} is the numeric column with the strongest link.`, x: L.px, y: L.py, xlabel: L.x, ylabel: S.target, unit, xunit: L.xunit, fit: [L.slope, L.intercept]}, {all: true, facts: [['R²', L.r2.toFixed(3)], ['Change per extra unit', plus(L.slope, unit)]]}));
    return [pair(out), ...reasons(S, [['forecast', 'Forecast'], ['model', 'Predictive model'], ...(S.state.why.ok ? [['line', 'Regression plot']] : [])]), S.state.line.ok && !L.px ? note('Regression and actual-against-predicted points are left out, because this file was built without single values (--no-points).') : null, tables('predictive')];
  });
}

function prescriptive() {
  const s = sect('prescriptive', 'Prescriptive Analysis', 'What should we do?');
  s.append(el('p', {class: 'sub'}, 'Sizes are upper limits under the stated assumptions. They are not guaranteed outcomes.'));
  part(s, () => keyFindings('prescriptive', ['actions']));
  part(s, () => S.actions.length ? tableCard('Recommended actions to consider', ['Action', 'Why', 'Possible size', 'Assumes', 'How to check', 'Evidence'], S.actions.map(a => [a.action, a.why, a.size, a.assumes, a.how_to_check, a.based_on.join(', ')]), {all: true}) : null);
  part(s, () => {
    if (!S.options.length) return null;
    const O = S.options, U = S.measures.find(m => m.col === S.target)?.unit || '', name = o => `${o.segment} (${o.dim})`, zone = el('div', {}), slide = el('input', {type: 'range', min: 0, max: 100, step: 5, value: 25, 'aria-label': 'Part of the gap closed, in percent'}), say = el('p', {class: 'lead', 'aria-live': 'polite'});
    let k = 0; const text = () => { const o = O[k], g = o.gap * slide.value / 100; say.textContent = `Closing ${slide.value}% of the gap of ${name(o)} would add up to ${full(g, U)}, taking total ${S.target} from ${full(S.total, U)} to ${full(S.total + g, U)} (+${p1(100 * g / S.total)}%).`; };
    const show = () => { const o = O[k], R = [.25, .5, 1]; zone.replaceChildren(pair([card({type: 'bar', title: `Scenarios for ${name(o)}`, subtitle: `Extra ${S.target} if part of the gap to the average is closed.`, labels: R.map(x => `Close ${100 * x}%`), values: R.map(x => x * o.gap), unit: U}, {all: true}),
      tableCard('Scenario comparison', ['Scenario', `Extra ${S.target}`, 'New total', 'Change', `Average per row in ${o.segment}`], [['As now', full(0), full(S.total, U), '0%', full(o.mean, U)], ...R.map(x => [`Close ${100 * x}% of the gap`, full(x * o.gap, U), full(S.total + x * o.gap, U), '+' + p1(100 * x * o.gap / S.total) + '%', full(o.mean + x * (o.overall - o.mean), U)])], {all: true, text: `Trade-off: closing more of the gap is worth more but asks for a larger change. ${o.segment} may be below average for a good reason, such as a different product or customer mix.`})])); text(); if (zone.isConnected) paint(); };
    slide.addEventListener('input', text);
    const box = el('div', {class: 'card'}, title('What if?', true), el('div', {class: 'whatif'}, O.length > 1 ? pick('Group to improve', O.map((o, i) => [i, name(o)]), 0, v => { k = +v; show(); }).node : null, slide), say, note('Assumes the same number of rows and that the gap can be influenced.'));
    const alt = O.length > 1 ? card({type: 'bar', title: 'Decision alternatives by size of the gap', subtitle: 'The largest gap to the average in each breakdown. They overlap, because the same rows count in several breakdowns, so do not add them up.', labels: O.map(name), values: O.map(o => o.gap), unit: U}, {all: true}) : null;
    show(); return [zone, pair([box, alt])];
  });
  part(s, () => [pair(S.results.filter(r => stageOf(r) === 'prescriptive').flatMap(r => r.charts).map(c => card(c, {all: true}))), tables('prescriptive'), ...reasons(S, [['actions', 'Recommended actions'], ['options', 'Scenarios and what-if analysis']])]);
}

// Category ranking: which groups may be ranked, in what order, and why others are left out.
function rankGroups(k, j, desc) {
  const d = S.dims[k], m = j < 0 ? ROWS : S.measures[j], o = sums(S, q, k), tot = sums(S, q).get(0), out = [], left = [];
  for (const [g, a] of o) { const n = j < 0 ? a.n : a.c[j], name = d.values[g]; if (/^Other \(\d+\)$/.test(name) || name === 'Missed') left.push(`${name} is not a single group`); else if (n < 5) left.push(`${name} has only ${n} row(s)`); else out.push({name, n, v: val(S, a, j)}); }
  out.sort((a, b) => (desc ? b.v - a.v : a.v - b.v) || a.name.localeCompare(b.name));
  out.forEach((x, i) => x.rank = i && out[i - 1].v === x.v ? out[i - 1].rank : i + 1);
  const whole = tot ? val(S, tot, j) : null, sum = m.agg === 'sum' && !m.rate, base = sum ? out.reduce((a, x) => a + x.v, 0) / (out.length || 1) : whole;
  return {d, m, out, left, whole, sum, base};
}
function ranking() {
  const s = sect('ranking', 'Ranking & Performance', 'Who and what stands out?'), R = S.ranks;
  s.append(el('p', {class: 'sub'}, 'Rank 1 is the first in the chosen order. "Top" means the highest value; whether high is good depends on the measure. Equal values share a rank.'));
  if (S.dims.length) follow(s, () => {
    const c = q.r, {d, m, out, left, whole, sum, base} = rankGroups(c.k, c.j, c.desc), ms = [...S.measures.map((m, i) => [i, label(m)]), [-1, 'Rows']];
    const box = el('div', {class: 'card', 'data-k': 'ranking', id: 'category-ranking'}, title('Category ranking'), el('div', {class: 'bar'}, [pick('Rank', S.dims.map((d, i) => [i, d.name]), c.k, v => { c.k = +v; refresh(); }), pick('By', ms, c.j, v => { c.j = +v; refresh(); }), pick('Order', [['1', 'Highest first'], ['', 'Lowest first']], c.desc ? '1' : '', v => { c.desc = !!v; refresh(); })].map(x => x.node)));
    if (out.length < 3) { box.append(el('p', {}, `No ranking: only ${out.length} group(s) of ${d.name} have at least 5 rows, and 3 are needed.`)); return box; }
    box.append(note(`How it is calculated: ${m === ROWS ? 'number of rows' : `${m.rate ? 'share' : sum ? 'total' : 'average'} of ${m.name}`} per ${d.name}, ${c.desc ? 'highest' : 'lowest'} first, for the filtered rows. ${sum ? 'The last column compares with the average group.' : 'The last column compares with the overall figure.'}` + (left.length ? ` Left out: ${left.join('; ')}.` : '')),
      grid(['Rank', d.name, label(m), 'Rows', ...(sum ? ['Share of total'] : []), sum ? 'Against the average group' : 'Against overall'], out.map(x => [x.rank, x.name, full(x.v, m.unit), full(x.n), ...(sum ? [whole > 0 && out.every(y => y.v >= 0) ? share(x.v / whole) : '-'] : []), m.unit === '%' ? `${x.v > base ? '+' : ''}${p1(x.v - base)} points` : base ? `${x.v > base ? '+' : ''}${p1(100 * (x.v - base) / Math.abs(base))}%` : '-']), {name: `Ranking of ${d.name}`}));
    return box;
  });
  else s.append(el('div', {class: 'none'}, el('p', {}, 'There is no column with groups to rank.')));
  follow(s, compare);
  part(s, () => {
    if (R.why) return el('div', {class: 'none'}, el('p', {}, el('strong', {}, 'Record ranking: not shown.')), T('p', R.why, 'sub'));
    const zone = el('div', {}); let k = 0;
    const show = () => { const r = R.records[k]; if (r.why) return zone.replaceChildren(el('div', {class: 'none'}, T('p', r.why))), undefined;
      const one = (x, word, up) => tableCard(`${word} 10 records by ${r.measure}`, ['Rank', 'Data row', ...R.ids, r.measure, 'Against average', ...R.dims], x.items.map(i => [i[0], i[1], ...i[5], full(i[2], r.unit), plus(i[3], r.unit), ...i[4]]), {all: true, text: `${up} value first.` + (x.tied_more ? ` ${full(x.tied_more)} more record(s) share the last value shown.` : '')});
      zone.replaceChildren(pair([one(r.top, 'Top', 'Highest'), one(r.bottom, 'Lowest', 'Lowest')]), note(`How it is calculated: single values of ${r.measure} on all ${full(r.rows)} rows that have one` + (r.missing ? `; ${full(r.missing)} rows without a value are left out` : '') + `. The average is ${full(r.average, r.unit)}. A data row is the position in the source file, where 1 is the first row below the header.` + (R.ids.length ? '' : ' Names and IDs are left out for privacy.'))); };
    show(); return [el('h3', {class: 'top'}, 'Record ranking', allRows()), R.records.length > 1 ? el('div', {class: 'bar choose'}, pick('Rank records by', R.records.map((r, i) => [i, r.measure]), 0, v => { k = +v; show(); }).node) : null, zone];
  });
  part(s, () => S.state.features.ok ? pair([(() => { const I = Object.entries(S.model.importance); return tableCard('Feature importance ranking', ['Rank', 'Column', 'Share of predictive power'], I.map(([n, v], i) => [i + 1, n, share(v)]), {all: true, text: `How it is calculated: each column is shuffled in the test rows, and the accuracy the model for ${S.target} loses is compared. It shows what helps prediction, not what causes the outcome.`}); })(), ...(S.results.find(r => r.agent === 'modeler')?.charts || []).map(c => card(c, {all: true}))]) : reasons(S, [['features', 'Feature importance']]));
}
function compare() {                                  // every measure side by side for one breakdown or period
  const by = [...S.dims.map((d, k) => [String(k), d.name]), ...(S.time ? [['p', S.time.word[0].toUpperCase() + S.time.word.slice(1)]] : [])]; if (!by.length || !sums(S, q).get(0)) return null;
  const p = q.group === 'p', M = [ROWS, ...S.measures], rows = [...sums(S, q, p ? 'p' : +q.group)].map(([g, a]) => [p ? g < 0 ? 'Missed' : S.time.periods[g] : S.dims[+q.group].values[g], ...M.map((m, i) => val(S, a, i - 1))]);
  rows.sort((a, b) => { const x = a[q.sort], y = b[q.sort]; if (x == null || y == null) return (x == null) - (y == null); return (typeof x === 'string' ? x.localeCompare(y, undefined, {numeric: true}) : x - y) * (q.desc ? -1 : 1); });
  const cols = [by.find(x => x[0] === q.group)[1], ...M.map(label)], head = (h, i, right) => el('th', {scope: 'col', class: right ? 'n' : null, 'aria-sort': q.sort === i ? q.desc ? 'descending' : 'ascending' : 'none'}, press(h + (q.sort === i ? q.desc ? ' ▼' : ' ▲' : ''), () => { q.desc = q.sort === i ? !q.desc : i > 0; q.sort = i; refresh(); }));
  return el('div', {class: 'card', 'data-k': 'compare'}, title('Performance comparison'), el('div', {class: 'bar choose'}, pick('Group by', by, q.group, v => { q.group = v; q.sort = v === 'p' ? 0 : 1; q.desc = true; refresh(); }).node), note('Every measure side by side for the filtered rows. Select a column heading to sort by it, and again to reverse the order.'),
    grid(cols, rows.slice(0, 500).map(r => r.map((v, i) => i ? v == null ? 'Missed' : full(v, M[i - 1].unit) : v)), {head, name: S.name + ' comparison', of: rows.length}), S.notes.length ? list(S.notes) : null);
}

function quality() {
  const s = sect('quality', 'Data Quality', 'How far can the figures be trusted?'), Q = S.quality, mark = c => c.unreadable || c.invalid || c.variants || c.missing > .05 * Q.rows ? '! Check' : '✓ OK';
  part(s, () => [el('div', {class: 'tiles'}, tile('Missing values', full(Q.missing), share(Q.missing / Q.cells) + ' of cells'), tile('Duplicate records', full(Q.duplicates), share(Q.duplicates / Q.rows) + ' of rows'), tile('Possibly invalid values', full(Q.invalid), 'Cannot be right, or look like filler'), tile('Type inconsistencies', full(Q.unreadable), 'Did not fit their column'), tile('Spelling variants', full(Q.variants), 'Same label written differently'), tile('Outliers', full(Q.outliers), 'Far from the other values')),
    Q.score == null ? el('div', {class: 'none'}, el('p', {}, el('strong', {}, 'Data quality score: not shown.')), T('p', Q.why, 'sub')) : el('div', {class: 'card'}, title(`Data quality score: ${p1(100 * Q.score)} out of 100`), note('The plain average of the three shares below, for the file as it was received. Outliers do not lower it, because an extreme value can be right.'), facts([['Completeness, cells that are filled', share(Q.parts.Completeness)], ['Uniqueness, rows that are not copies', share(Q.parts.Uniqueness)], ['Validity, values that can be read and are plausible', share(Q.parts.Validity)]]))]);
  part(s, () => { const bar = (k, t, d, of) => { const c = Q.columns.filter(x => x[k]).sort((a, b) => b[k] - a[k]); return c.length ? card({type: 'bar', title: t, subtitle: d + (c.length > 12 ? ` Top 12 of ${c.length} columns.` : ''), labels: c.slice(0, 12).map(x => x.name), values: c.slice(0, 12).map(x => of ? 100 * x[k] / Q.rows : x[k]), unit: of ? '%' : ''}, {all: true}) : null; };
    return pair([bar('missing', 'Missing values by column', 'Share of rows without a value.', true), bar('outliers', 'Outliers by column', 'Number of values far outside the usual range.')]); });
  part(s, () => tableCard('Quality by column', ['Column', 'Status', 'Type', 'Role', 'Different values', 'Missing', 'Missing share', 'Unreadable', 'Possibly invalid', 'Spelling variants', 'Outliers'], Q.columns.map(c => [c.name, mark(c), c.type, c.role, c.unique, c.missing, share(c.missing / Q.rows), c.unreadable, c.invalid, c.variants, c.outliers]), {all: true, text: 'The file as it was received. "Check" means more than 5% missing, or any unreadable, possibly invalid or differently spelled value.'}));
  part(s, () => { const f = [...Q.findings, ...findingsOf('quality')], C = Q.clean; return [f.length ? el('div', {}, el('h3', {class: 'top'}, 'What to know about the data'), el('ul', {class: 'f'}, f.map(x => finding(x)))) : null, Q.notes.length ? el('div', {class: 'note'}, list(Q.notes)) : null, Q.questions.length ? el('div', {class: 'note'}, el('strong', {}, 'Open questions'), list(Q.questions)) : null,
    tableCard('Data cleaning summary', ['Action', 'Values', 'Detail'], Q.log.length ? Q.log.map(x => [x.action, x.count, x.detail]) : [['No values needed cleaning', '-', '']], {all: true, text: C.clean_rows != null ? `${full(C.raw_rows)} rows loaded, ${full(C.removed)} removed, ${full(C.clean_rows)} analysed. The original file was not changed.` : ''}),
    ...Q.tables.map(t => tableCard(t.title, t.columns, t.rows, {all: true})), Q.checks.length ? tableCard('Automatic checks of the results', ['Result', 'Check', 'Detail'], Q.checks.map(c => [{pass: '✓ Pass', warn: '! Warning', fail: '✗ Fail'}[c.status], c.check, c.detail]), {all: true}) : null]; });
}

const cite = ids => ids && ids.length ? el('p', {class: 'sub'}, 'Evidence: ', ids.flatMap((x, i) => { const [ds, f] = x.includes('/') ? x.split(/\/(.*)/) : ['', x], n = ds && D.nav.find(n => n.name === ds); return [i ? ', ' : null, el('a', {href: (n ? encodeURIComponent(n.href) : '') + '#' + at(f)}, x)]; })) : null;
const written = I => [el('div', {class: 'two'}, I.insights.map(x => el('div', {class: 'card insight'}, el('p', {class: 'kind'}, 'AI interpretation'), T('h3', x.title), T('p', x.text), x.so_what ? T('p', 'What it means: ' + x.so_what) : null, x.confidence ? T('p', 'Confidence: ' + x.confidence, 'sub') : null, cite(x.finding_ids)))),
  I.recommendations?.length ? el('h3', {class: 'top'}, 'Actionable recommendations') : null, I.recommendations?.length ? el('div', {class: 'two'}, I.recommendations.map((x, i) => el('div', {class: 'card'}, el('p', {class: 'kind'}, 'AI recommendation, not a guaranteed outcome'), T('h3', `${i + 1}. ${x.action}`), x.why ? T('p', x.why) : null, x.expected_impact ? T('p', 'Expected impact: ' + x.expected_impact) : null, x.risk ? T('p', 'Risk: ' + x.risk) : null, cite(x.finding_ids)))) : null,
  I.limitations?.length || I.next_questions?.length ? el('div', {class: 'two'}, [['Limits', I.limitations], ['Questions to look at next', I.next_questions]].filter(x => x[1]?.length).map(([t, x]) => el('div', {class: 'card'}, el('h3', {}, t), list(x)))) : null];
function insights() {
  const s = sect('insights', 'AI Insights & Recommendations', 'What does it mean?');
  part(s, () => {
    const all = [...S.results.flatMap(r => r.findings.map(f => [f, stageOf(r, f)])), ...S.quality.findings.map(f => [f, 'quality'])], odd = ([f, g]) => g === 'quality' || f.evidence?.period != null, rank = {high: 0, medium: 1, low: 2};
    const groups = [['Important patterns', all.filter(x => !odd(x) && x[1] !== 'prescriptive' && x[0].strength === 'high')], ['Significant anomalies', all.filter(odd)], ['Potential opportunities', all.filter(x => x[1] === 'prescriptive')]].map(([t, f]) => [t, f.sort((a, b) => rank[a[0].strength] - rank[b[0].strength]).slice(0, 6)]).filter(x => x[1].length);
    return [el('h3', {class: 'top'}, 'Statistical findings', el('span', {class: 'tag'}, 'Calculated')), groups.length ? el('div', {class: 'two'}, groups.map(([t, f]) => el('div', {class: 'card'}, el('h3', {}, t), el('ul', {class: 'f'}, f.map(([x]) => el('li', {dir: 'auto'}, x.statement, ' ', el('a', {href: '#' + at(x.id)}, x.id))))))) : note('No finding was strong enough to list here.'),
      el('h3', {class: 'top'}, 'Interpretation', el('span', {class: 'tag'}, 'Written by AI')), ...(S.insights ? written(S.insights) : [el('div', {class: 'none'}, el('p', {}, 'No interpretation has been written for this dataset yet. The findings above are calculated results only.'))])];
  });
}

function exporting() {
  const s = sect('export', 'Export & Reports', 'Take the results with you');
  const stats = () => { const o = [['Statistical summary'], ['Column', 'Rows', 'Missing', 'Total', 'Mean', 'Median', 'Mode', 'Minimum', 'Maximum', 'Std deviation', ...S.more], ...S.numeric.map(n => [n.name, n.rows, n.missing, n.total, n.mean, n.median, n.mode.values.join('; ') || 'None', n.min, n.max, n.std, ...(n.more || [])])]; for (const f of S.frequencies) o.push([], [`Frequency of ${f.name}`], ['Value', 'Rows', 'Share'], ...f.values); for (const t of S.results.flatMap(r => r.tables)) o.push([], [t.title], t.columns, ...t.rows); return csv(o); };
  const results = () => { const {cells, points, line, test, results: R, ...rest} = S; return new Blob([JSON.stringify({...rest, findings: R.flatMap(r => r.findings), tables: R.flatMap(r => r.tables)}, null, 1)], {type: 'application/json'}); };
  s.append(el('div', {class: 'card'}, el('div', {class: 'bar'}, press('Statistical summary (CSV)', () => download(stats(), S.name + ' statistics.csv')), press('All results (JSON)', () => download(results(), S.name + ' results.json')), press('Print or save as PDF', () => print()), el('a', {href: encodeURIComponent(S.report)}, 'Open the comprehensive report')),
    note('Every chart can be saved as SVG or PNG, and every table as CSV, with the links below it. For Excel and PDF files of everything, ask for an export of this analysis.')));
}

function filters() {
  const c = [[pick('Measure', [...S.measures.map((m, i) => [i, label(m)]), [-1, 'Rows']], q.m, v => { q.m = +v; refresh(); }), () => q.m]];
  if (S.time) { const P = S.time.periods.map((p, i) => [i, p + (S.time.partial.includes(i) ? ' (incomplete)' : '')]); c.push([pick('From', P, q.from, v => { q.from = +v; if (q.to < q.from) q.to = q.from; refresh(); }), () => q.from], [pick('To', P, q.to, v => { q.to = +v; if (q.from > q.to) q.from = q.to; refresh(); }), () => q.to]); }
  S.dims.forEach((d, k) => c.push([pick(d.name, [[-1, 'All'], ...d.values.map((v, i) => [i, v])], q.f[k], v => { q.f[k] = +v; refresh(); }), () => q.f[k]]));
  const reset = press('Clear filters', () => { q.f.fill(-1); q.from = 0; q.to = S.time ? S.time.periods.length - 1 : 0; refresh(); }), line = el('p', {class: 'sub', 'aria-live': 'polite'});
  status = () => { c.forEach(([w, g]) => w.s.value = g()); const tot = sums(S, q).get(0); reset.disabled = !(ranged(S, q) || q.f.some(x => x >= 0));
    line.textContent = `${full(tot ? tot.n : 0)} of ${full(S.rows)} rows shown` + (ranged(S, q) ? `, ${S.time.periods[q.from]} to ${S.time.periods[q.to]}` : '') + q.f.map((v, k) => v >= 0 ? `, ${S.dims[k].name}: ${S.dims[k].values[v]}` : '').join('') + '. Results marked "All rows" do not change with the filters.'; };
  view.append(el('div', {id: 'filters'}, el('div', {class: 'bar'}, c.map(x => x[0].node), reset), line));
}
function page() {
  S = D.set; const main = S.main ? 0 : -1;
  q = {m: main, from: 0, to: S.time ? S.time.periods.length - 1 : 0, f: S.dims.map(() => -1), group: S.dims.length ? '0' : 'p', sort: S.dims.length ? 1 : 0, desc: true, x: -1, b: 0, h: [0, 1], r: {k: 0, j: main, desc: true}};
  frame(S.title, S.file || '');
  view.append(el('div', {class: 'head'}, T('h1', S.title), el('div', {class: 'bar'}, el('a', {href: encodeURIComponent(S.report)}, 'Full report'), press('Print or save as PDF', () => print()))), T('p', [S.file, `Analysed ${D.date}`, D.question].filter(Boolean).join(' · '), 'sub'));
  filters(); overview(); descriptive(); diagnostic(); predictive(); prescriptive(); ranking(); quality(); insights(); exporting(); others(S.name);
}

// ---- several datasets: links, and the comparison when one was run
function hub() {
  frame('Dashboards', `${D.hub.length} datasets`);
  view.append(el('div', {class: 'head'}, T('h1', 'Dashboards'), press('Print or save as PDF', () => print())), T('p', [`Analysed ${D.date}`, D.question].filter(Boolean).join(' · '), 'sub'));
  const s = sect('datasets', 'Datasets', 'Each dataset has its own complete page.');
  s.append(el('div', {class: 'two'}, D.hub.map(p => el('div', {class: 'card'}, el('h3', {}, el('a', {href: encodeURIComponent(p.href), dir: 'auto'}, p.title)), verdictBox(p.verdict), p.headline ? T('p', p.headline) : null, facts(p.kpis.map(k => [k.label, short(k.value, k.unit)]))))));
  if (D.cmp) versus(); else sect('comparison', 'Comparison', '').append(el('div', {class: 'none'}, el('p', {}, 'No comparison was run for these datasets, so none is shown.')));
  others('');
}
function versus() {
  const X = D.cmp, SS = X.sets.map(i => D.sets[i]), N = SS.map(s => s.title), cq = {m: X.measures.length ? 0 : -1, f: X.dims.map(() => '')}, s = sect('comparison', 'Comparison', N.join(' vs '));
  const vals = k => [...new Set(SS.flatMap((d, i) => d.dims[X.dims[k].at[i]].values))].filter(v => !/^Other \(\d+\)$/.test(v));
  if (X.caveats.length) s.append(el('div', {class: 'note'}, list(X.caveats)));
  const c = [pick('Measure', [...X.measures.map((m, i) => [i, label({...SS[0].measures[m.at[0]], name: m.name})]), [-1, 'Rows']], cq.m, v => { cq.m = +v; refresh(); }), ...X.dims.map((d, k) => pick(d.name, [['', 'All'], ...vals(k).map(v => [v, v])], '', v => { cq.f[k] = v; refresh(); }))];
  s.append(el('div', {id: 'filters'}, el('div', {class: 'bar'}, c.map(x => x.node), press('Clear filters', () => { cq.f.fill(''); c.slice(1).forEach(x => x.s.value = ''); refresh(); }))));
  follow(s, () => {
    const mm = X.measures[cq.m], js = SS.map((_, i) => mm ? mm.at[i] : -1), m = mm ? SS[0].measures[js[0]] : ROWS, name = label(m === ROWS ? ROWS : {...m, name: mm.name}), kids = [];
    const Q = SS.map((d, i) => { const f = d.dims.map(() => -1); X.dims.forEach((x, k) => { if (cq.f[k] !== '') { const v = d.dims[x.at[i]].values.indexOf(cq.f[k]); f[x.at[i]] = v < 0 ? 9999 : v; } }); return {f, from: 0, to: d.time ? d.time.periods.length - 1 : 0}; });
    const lost = X.dims.flatMap((d, k) => cq.f[k] === '' ? [] : SS.filter((x, i) => !x.dims[d.at[i]].values.includes(cq.f[k])).map(x => `${x.title} has no separate figures for ${cq.f[k]}.`)); if (lost.length) kids.push(el('div', {class: 'note'}, list(lost)));
    kids.push(el('div', {class: 'tiles'}, SS.map((d, i) => { const a = sums(d, Q[i]).get(0); return tile(N[i], short(val(d, a, js[i]), m.unit), `${name}, ${full(a ? a.n : 0)} rows`); })));
    const words = new Set(SS.map(d => d.time && d.time.word));
    if (words.size === 1 && SS[0].time) {
      const t = SS.map((d, i) => trend(d, Q[i], js[i])), x = [...new Set(t.flatMap(a => a.x))].sort(), L = t.map((a, i) => ({name: N[i], values: x.map(p => { const k = a.x.indexOf(p); return k < 0 ? null : a.v[k]; })})), ti = `${name} by ${SS[0].time.word}`;
      if (x.length) kids.push(...(L.length <= 3 ? [card({type: 'line', title: ti, subtitle: 'Incomplete periods are not drawn.', x, unit: m.unit, series: L})] : [pair(L.map(l => card({type: 'line', title: l.name, subtitle: ti + '. Each chart has its own scale.', x, unit: m.unit, series: [l]})))]));
    } else if (words.size > 1) kids.push(el('p', {class: 'note'}, 'The datasets are not dated in the same steps, so there is no shared line chart.'));
    const g = []; if (mm && !m.rate && SS.every(d => d.points)) { const b = SS.map((d, i) => [N[i], pts(d, Q[i]).map(k => d.points.v[js[i]][k]).filter(v => v != null)]).filter(x => x[1].length >= 5); if (b.length > 1) g.push(card({type: 'box', title: `How ${mm.name} is spread`, subtitle: 'Box: middle half of the rows. Line: median. Rounded values.', labels: b.map(x => x[0]), boxes: b.map(x => boxOf(x[1])), unit: m.unit})); }
    X.dims.forEach((d, k) => { const o = SS.map((x, i) => sums(x, Q[i], d.at[i])), R = vals(k).map(v => [v, SS.map((x, i) => { const n = x.dims[d.at[i]].values.indexOf(v); return n < 0 ? null : val(x, o[i].get(n), js[i]); })]).filter(r => r[1].some(v => v != null)).slice(0, 15); if (R.length) g.push(card({type: 'matrix', title: `${name} by ${d.name}`, subtitle: 'Stronger color means higher.', rows: R.map(r => r[0]), cols: N, matrix: R.map(r => r[1]), unit: m.unit})); });
    return [...kids, pair(g)];
  });
  part(s, () => [X.findings.length ? el('div', {}, el('h3', {class: 'top'}, 'What the comparison found', allRows()), el('ul', {class: 'f'}, X.findings.map(f => finding(f)))) : null, ...(X.insights ? [el('h3', {class: 'top'}, 'Interpretation', el('span', {class: 'tag'}, 'Written by AI')), T('p', X.insights.headline, 'lead'), T('p', X.insights.summary), ...written(X.insights)] : [])]);
}

if (PRINT) document.body.classList.add('print');
if (D.hub) hub(); else page();
refresh(); spy();
if (!PRINT && location.hash) document.getElementById(decodeURIComponent(location.hash.slice(1)))?.scrollIntoView();   // charts change the height after loading
let tm, wide = innerWidth; addEventListener('resize', () => { if (innerWidth === wide) return; wide = innerWidth; clearTimeout(tm); if (!PRINT) tm = setTimeout(paint, 120); });
