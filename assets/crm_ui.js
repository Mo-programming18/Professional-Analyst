// Pages of the CRM dashboard. Figures come from crm_core.js; this file only shows them.
// Text from the data is always added as text, never as HTML.
(() => {
const C = CRM(D), S = C.S, $ = (t, a, ...k) => { const on = {}, at = {}; for (const [n, v] of Object.entries(a || {})) n.startsWith('on') ? on[n.slice(2)] = v : at[n] = v === true ? '' : v === false ? null : v; const e = el(t, at, ...k.flat(9)); for (const [n, f] of Object.entries(on)) e.addEventListener(n, f); return e; };
const PRINT = location.hash === '#print', iso = t => { const s = new Date(t).toISOString(); return s.slice(11, 19) === '00:00:00' ? s.slice(0, 10) : s.slice(0, 16).replace('T', ' '); };
const n0 = v => full(v), plural = (n, w) => `${n0(n)} ${w}${n === 1 ? '' : 's'}`, first = s => s[0].toUpperCase() + s.slice(1), title = s => S[s].title, attr = a => D.attrs[a];
const say = t => { const b = document.getElementById('say'); b.textContent = t; b.style.opacity = 1; clearTimeout(say.t); say.t = setTimeout(() => b.style.opacity = 0, 2600); };

// ---- what the browser remembers
const KEY = 'pa-crm-dashboard', store = {ok: true, v: {layouts: {}, current: '', reports: {}}};
const tidy = v => ({layouts: v && typeof v.layouts === 'object' && v.layouts || {}, current: String(v?.current || ''), reports: v && typeof v.reports === 'object' && v.reports || {}});
try { localStorage.setItem(KEY + '-test', '1'); localStorage.removeItem(KEY + '-test'); store.v = tidy(JSON.parse(localStorage.getItem(KEY) || '{}')); } catch (e) { store.ok = false; }
const keep = () => { try { localStorage.setItem(KEY, JSON.stringify(store.v)); } catch (e) { store.ok = false; say('This browser does not allow saving. Download a backup instead.'); } };
let edit = false, draft = null;
const layout = () => store.v.layouts[store.v.current] || (draft ??= {hide: [], order: {}});
const touch = f => { const l = layout(); f(l); if (store.v.current) keep(); render(); };

// ---- the page address holds the page, the filters and the record that is open
let st = {p: 'overview', f: {}};
const read = () => { try { const x = JSON.parse(decodeURIComponent(location.hash.slice(1))); if (x && typeof x === 'object') st = {...x, p: PAGES[x.p] ? x.p : 'overview', f: x.f && typeof x.f === 'object' ? x.f : {}}; } catch (e) { st = {p: 'overview', f: {}}; } };
const link = x => '#' + encodeURIComponent(JSON.stringify(x));
const go = x => { const h = link({f: st.f, ...x}); if (location.hash === h) render(); else location.hash = h; };
const drill = d => go({p: 'records', d}), record = (s, k) => go({p: 'records', r: [s, k]});
const setF = f => { const x = {...st, f: Object.fromEntries(Object.entries(f).filter(([, v]) => v && v.length))}; delete x.pg; location.hash = link(x); };

// ---- files
const save = (blob, name) => { const a = $('a', {href: URL.createObjectURL(blob), download: name}); document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 4000); say(`Saved ${name}`); };
const file = s => String(s).replace(/[^\p{L}\p{N}]+/gu, '-').replace(/^-|-$/g, '').slice(0, 60) || 'crm';
const csvCell = v => { let t = v == null ? MISSED : String(v); if (/^[=@\t\r]/.test(t) || (/^[+-]/.test(t) && !/^[+-]?[\d\s().,%-]+$/.test(t))) t = "'" + t; return /[",\n\r]/.test(t) ? `"${t.replaceAll('"', '""')}"` : t; };
const csv = (rows, name) => save(new Blob(['\ufeff' + rows.map(r => r.map(csvCell).join(',')).join('\r\n')], {type: 'text/csv'}), file(name) + '.csv');
const CRC = [...Array(256).keys()].map(n => { for (let k = 0; k < 8; k++) n = n & 1 ? 0xEDB88320 ^ (n >>> 1) : n >>> 1; return n >>> 0; });
function zip(files) {                              // plain, uncompressed ZIP: enough for an Excel file
  const enc = new TextEncoder(), out = [], dir = []; let at = 0;
  const pack = (...v) => { const b = new DataView(new ArrayBuffer(v.reduce((a, x) => a + x[1], 0))); let p = 0; for (const [x, n] of v) { n === 2 ? b.setUint16(p, x, true) : b.setUint32(p, x, true); p += n; } return new Uint8Array(b.buffer); };
  for (const [name, text] of files) {
    const n = enc.encode(name), d = enc.encode(text); let c = 0xFFFFFFFF; for (const x of d) c = CRC[(c ^ x) & 255] ^ (c >>> 8); c = (c ^ 0xFFFFFFFF) >>> 0;
    const h = [[20, 2], [0x800, 2], [0, 2], [0, 2], [33, 2], [c, 4], [d.length, 4], [d.length, 4], [n.length, 2], [0, 2]];
    out.push(pack([0x04034b50, 4], ...h), n, d); dir.push(pack([0x02014b50, 4], [20, 2], ...h, [0, 2], [0, 2], [0, 2], [0, 4], [at, 4]), n); at += 30 + n.length + d.length;
  }
  const size = dir.reduce((a, x) => a + x.length, 0);
  return new Blob([...out, ...dir, pack([0x06054b50, 4], [0, 2], [0, 2], [files.length, 2], [files.length, 2], [size, 4], [at, 4], [0, 2])], {type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'});
}
function xlsx(sheets, name) {
  const x = s => String(s).replace(/[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]/g, '').slice(0, 32000).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'})[c]), head = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>', used = new Set();
  const names = sheets.map(([n]) => { let a = String(n).replace(/[[\]:*?/\\']/g, ' ').slice(0, 28).trim() || 'Sheet', b = a, k = 2; while (used.has(b.toLowerCase())) b = `${a} ${k++}`; used.add(b.toLowerCase()); return b; });
  const cell = v => typeof v === 'number' && isFinite(v) ? `<c><v>${v}</v></c>` : `<c t="inlineStr"><is><t xml:space="preserve">${x(v == null ? MISSED : v)}</t></is></c>`;
  const O = 'http://schemas.openxmlformats.org/', M = `${O}spreadsheetml/2006/main`, R = `${O}officeDocument/2006/relationships`;
  save(zip([
    ['[Content_Types].xml', `${head}<Types xmlns="${O}package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>${names.map((_, i) => `<Override PartName="/xl/worksheets/sheet${i + 1}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>`).join('')}</Types>`],
    ['_rels/.rels', `${head}<Relationships xmlns="${O}package/2006/relationships"><Relationship Id="rId1" Type="${R}/officeDocument" Target="xl/workbook.xml"/></Relationships>`],
    ['xl/workbook.xml', `${head}<workbook xmlns="${M}" xmlns:r="${R}"><sheets>${names.map((n, i) => `<sheet name="${x(n)}" sheetId="${i + 1}" r:id="rId${i + 1}"/>`).join('')}</sheets></workbook>`],
    ['xl/_rels/workbook.xml.rels', `${head}<Relationships xmlns="${O}package/2006/relationships">${names.map((_, i) => `<Relationship Id="rId${i + 1}" Type="${R}/worksheet" Target="worksheets/sheet${i + 1}.xml"/>`).join('')}</Relationships>`],
    ...sheets.map(([, rows], i) => [`xl/worksheets/sheet${i + 1}.xml`, `${head}<worksheet xmlns="${M}"><sheetData>${rows.map(r => `<row>${r.map(cell).join('')}</row>`).join('')}</sheetData></worksheet>`])]), file(name) + '.xlsx');
}
function picture(box, name, type) {                 // chart as an image, with its title and the active filters
  const svg = box.querySelector('svg'); if (!svg) return say('There is no chart to save');
  const css = getComputedStyle(document.documentElement), solve = t => t.replace(/var\((--[\w-]+)\)/g, (_, v) => css.getPropertyValue(v).trim()), [, , w, h] = svg.getAttribute('viewBox').split(' ').map(Number), top = 58, P = 20, W = w + 2 * P, H = h + top + P;
  const copy = svg.cloneNode(true); for (const e of [copy, ...copy.querySelectorAll('*')]) for (const a of ['fill', 'stroke', 'style']) if (e.hasAttribute(a)) e.setAttribute(a, solve(e.getAttribute(a)));
  copy.setAttribute('x', P); copy.setAttribute('y', top); copy.setAttribute('width', w); copy.setAttribute('height', h); copy.setAttribute('overflow', 'visible');
  const f = filterText(), out = sv('svg', {xmlns: 'http://www.w3.org/2000/svg', width: W, height: H, viewBox: `0 0 ${W} ${H}`});
  out.append(sv('style', {}, solve('text{font:12px "Segoe UI",system-ui,sans-serif;fill:var(--ink2)}text.v{fill:var(--ink)}')), sv('rect', {width: W, height: H, fill: solve('var(--surface)')}), sv('text', {x: P, y: 26, style: solve('font-size:16px;font-weight:600;fill:var(--ink)')}, name), sv('text', {x: P, y: 44}, cut(`Report date ${D.date}. ${f ? 'Filters: ' + f : 'All records'}`, Math.floor(w / 6.5))), copy);
  const text = new XMLSerializer().serializeToString(out), blob = new Blob([text], {type: 'image/svg+xml'});
  if (type === 'svg') return save(blob, file(name) + '.svg');
  const img = new Image(); img.onload = () => { const c = document.createElement('canvas'); c.width = 2 * W; c.height = 2 * H; const g = c.getContext('2d'); g.scale(2, 2); g.drawImage(img, 0, 0); c.toBlob(b => b ? save(b, file(name) + '.png') : say('The image could not be made')); };
  img.onerror = () => say('The image could not be made'); img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(text);
}

// ---- more chart forms, in the style of the shared ones
const press = (e, f) => { e.style.cursor = 'pointer'; e.setAttribute('role', 'button'); e.addEventListener('click', () => { tip.style.opacity = 0; f(); }); e.addEventListener('keydown', v => { if (v.key === 'Enter' || v.key === ' ') { v.preventDefault(); f(); } }); };
const line0 = draw.line, scatter0 = draw.scatter;
draw.line = (c, W) => { const s = line0(c, W); if (c.pick) s.querySelectorAll('rect[fill=transparent]').forEach((r, i) => press(r, () => c.pick(i))); return s; };
draw.scatter = (c, W) => { const s = scatter0(c, W); if (c.pick) s.querySelectorAll('circle').forEach((r, i) => press(r, () => c.pick(i))); return s; };
draw.donut = (c, W) => {
  const total = c.values.reduce((a, b) => a + b, 0) || 1, R = 78, r = 50, side = W >= 330, row = 25, n = c.labels.length, H = side ? Math.max(2 * R + 12, n * row + 8) : 2 * R + 22 + n * row, cx = side ? R + 6 : W / 2, cy = side ? H / 2 : R + 6, s = sv('svg', {viewBox: `0 0 ${W} ${H}`, height: H});
  let a = -Math.PI / 2; const at = (q, t) => `${cx + q * Math.cos(t)} ${cy + q * Math.sin(t)}`;
  c.values.forEach((v, i) => {
    const b = a + v / total * 2 * Math.PI, big = b - a > Math.PI ? 1 : 0, z = Math.min(b, a + 2 * Math.PI - 1e-4), t = `${c.labels[i]}\n${full(v)} (${(100 * v / total).toFixed(1)}%)`;
    if (v > 0) { const p = sv('path', {d: `M${at(R, a)}A${R} ${R} 0 ${big} 1 ${at(R, z)}L${at(r, z)}A${r} ${r} 0 ${big} 0 ${at(r, a)}Z`, fill: c.colors[i], stroke: 'var(--surface)', 'stroke-width': 2}); hover(p, t); if (c.pick) press(p, () => c.pick(i)); s.append(p); }
    a = b; const x = side ? 2 * R + 34 : 8, y = side ? (H - n * row) / 2 + i * row : 2 * R + 18 + i * row;
    s.append(sv('rect', {x, y: y + 6, width: 11, height: 11, rx: 2, fill: c.colors[i]}), sv('text', {x: x + 18, y: y + 16, class: 'v'}, cut(c.labels[i], Math.max(6, Math.floor((W - x - 112) / 7)))), sv('text', {x: W - 4, y: y + 16, 'text-anchor': 'end'}, `${full(v)} · ${(100 * v / total).toFixed(0)}%`));
    const hit = sv('rect', {x, y, width: Math.max(1, W - x), height: row, fill: 'transparent'}); if (c.pick) { hover(hit, t); press(hit, () => c.pick(i)); } s.append(hit);
  });
  s.append(sv('text', {x: cx, y: cy + 2, 'text-anchor': 'middle', class: 'v', style: 'font-size:20px;font-weight:600'}, short(total)), sv('text', {x: cx, y: cy + 18, 'text-anchor': 'middle'}, c.center || 'records')); return s;
};
draw.funnel = (c, W) => {
  const row = 54, H = c.labels.length * row, top = c.values[0] || 1, s = sv('svg', {viewBox: `0 0 ${W} ${H}`, height: H});
  c.values.forEach((v, i) => {
    const w = Math.max(2, (W - 8) * v / top), y = i * row, t = `${c.labels[i]}: ${full(v)}${i ? `, ${(100 * v / top).toFixed(0)}% of all` : ''}`;
    s.append(sv('text', {x: 0, y: y + 13, class: 'v'}, t)); s.append(sv('rect', {x: 0, y: y + 19, width: w, height: 22, rx: 4, fill: 'var(--s1)', 'fill-opacity': 1 - .22 * i}));
    const h = sv('rect', {x: 0, y, width: W, height: row, fill: 'transparent'}); hover(h, t + (i && c.values[i - 1] ? `\n${(100 * v / c.values[i - 1]).toFixed(0)}% of the step before` : '')); if (c.pick) press(h, () => c.pick(i)); s.append(h);
  }); return s;
};
const rows0 = c => c.type === 'donut' || c.type === 'funnel' ? [['', 'Records'], c.labels.map((l, i) => [l, full(c.values[i])])] : rowsOf(c);
function plot(c, o = {}) {                          // a chart card with its table and its exports
  if (!c || (c.values && !c.values.length) || (c.x && !c.x.length)) return $('div', {class: 'card'}, T('h3', c?.title || o.title), T('p', o.empty || 'No records match the active filters.', 'sub'));
  const k = $('div', {class: 'card'}, T('h3', c.title), c.subtitle ? T('p', c.subtitle, 'sub') : null), box = $('div', {class: 'chart'}); k.append(box);
  if (c.type === 'line' && c.series.length > 1) k.append($('div', {class: 'legend'}, c.series.map((s, i) => $('span', {}, $('i', {style: `border-color:var(--s${i + 1})`}), s.name))));
  const [h, r] = rows0(c); k.append($('details', {class: 'astable'}, $('summary', {}, 'Show as table'), table(h, r)));
  k.append($('div', {class: 'tools'}, ...[['PNG', () => picture(box, c.title, 'png')], ['SVG', () => picture(box, c.title, 'svg')], ['CSV', () => csv([h, ...r], c.title)], ['Excel', () => xlsx([[c.title, [h, ...r.map(x => x.map(num))]]], c.title)]].map(([t, f]) => $('button', {class: 'plain', onclick: f, 'aria-label': `Save ${c.title} as ${t}`}, t))));
  live.push(() => { const w = box.clientWidth; if (w > 50) box.replaceChildren(draw[c.type](c, w)); }); return k;
}
const num = v => typeof v === 'string' && /^-?(\d{1,3}(,\d{3})+|\d+)(\.\d+)?$/.test(v) && !/^0\d/.test(v) ? +v.replaceAll(',', '') : v;
const COLORS = ['var(--s1)', 'var(--s2)', 'var(--s3)', 'var(--s4)', 'var(--s5)', 'var(--s6)'];
function donut(ttl, sub, s, f, groups, o = {}) {    // colours belong to the value, so a filter never repaints it
  const all = C.tally(S[s].all, i => S[s].c[f][i]).map(g => g.label).filter(l => l !== MISSED).slice(0, 5), main = groups.filter(g => all.includes(g.label)), name = o.name || (x => x), miss = groups.find(g => g.label === MISSED), rest = groups.filter(g => !all.includes(g.label) && g !== miss);
  const parts = [...main.map(g => [name(g.label), g.count, COLORS[all.indexOf(g.label)], [g.label]]), ...(rest.length ? [[rest.length === 1 ? rest[0].label : `Other (${rest.length})`, rest.reduce((a, g) => a + g.count, 0), COLORS[5], rest.map(g => g.label)]] : []), ...(miss ? [[MISSED, miss.count, 'var(--axis)', [MISSED]]] : [])];
  return plot({type: 'donut', title: ttl, subtitle: sub, labels: parts.map(p => p[0]), values: parts.map(p => p[1]), colors: parts.map(p => p[2]), center: o.center, pick: i => drill({s, eq: {[f]: parts[i][3]}})});
}
const bars = (ttl, sub, s, f, groups) => plot({type: 'bar', title: ttl, subtitle: sub, labels: groups.slice(0, 12).map(g => g.label), values: groups.slice(0, 12).map(g => g.count), unit: '', pick: i => drill({s, eq: {[f]: [groups[i].label]}})});

// ---- figures as text
const kv = k => k.value == null ? 'Not calculable' : k.unit === '%' ? `${k.value.toFixed(1)}%` : full(k.value, k.unit) + (k.currency ? ` ${k.currency}` : ''), kname = k => k.name + (k.group ? `: ${k.group}` : '') + (k.currency && k.unit === '%' ? ` (${k.currency})` : '');
const cell = (s, f, i) => { const x = S[s].fields.find(y => y.f === f), v = f === '_key' ? S[s].key[i] : S[s].c[f][i]; if (v == null) return MISSED; if (x?.kind === 'date') return iso(v); if (x?.kind === 'percent') return `${full(100 * v)}%`; if (x?.kind === 'amount') return `${full(v)} ${S[s].c[f + '_cur']?.[i] ?? `(currency ${MISSED})`}`; return x?.kind === 'number' ? full(v) : C.label(v); };
const raw = (s, f, i) => { const x = S[s].fields.find(y => y.f === f), v = f === '_key' ? S[s].key[i] : S[s].c[f][i]; return v == null ? MISSED : x?.kind === 'date' ? iso(v) : v; };
const td = t => $('td', {dir: 'auto', class: t === MISSED ? 'miss' : null}, t);
const colsOf = s => [{f: '_key', label: 'ID'}, ...S[s].fields.filter(x => !(x.kind === 'id'))];
let scope, W;
const kp = id => C.kpi(id, scope);
function tile(k) {
  const no = k.value == null, sub = no ? k.reason : [k.period !== 'all records' ? k.period : '', k.denominator != null && k.unit === '%' && !/growth/.test(k.id) ? `${n0(k.numerator)} of ${n0(k.denominator)}` : '', k.left_out ? `${n0(k.left_out)} left out` : '', k.note ? 'few records' : ''].filter(Boolean).join(' · ');
  return $('button', {class: 'tile', title: `${k.formula}${k.left_out ? `\n${k.left_out} record(s) left out, because a needed value is ${MISSED}` : ''}`, onclick: () => drill({k: k.id, c: k.currency, g: k.group})}, T('span', kname(k)), $('b', {class: no ? 'no' : null}, no ? 'Not calculable' : k.unit === '%' ? kv(k) : short(k.value, k.unit) + (k.currency ? ` ${k.currency}` : '')), T('span', sub || '\u00a0'));
}
function recTable(s, ids, o = {}) {
  const cs = (o.cols || colsOf(s).slice(0, 9)), per = o.per || 25, box = $('div', {}); let page = 0, by = o.sort || null, up = o.up ?? true;
  const show = () => {
    let r = ids; if (by) { const v = i => by === '_key' ? S[s].key[i] : S[s].c[by][i]; r = [...ids].sort((a, b) => { const x = v(a), y = v(b); return x == null ? y == null ? 0 : 1 : y == null ? -1 : (x < y ? -1 : x > y ? 1 : 0) * (up ? 1 : -1); }); }
    const part = r.slice(page * per, (page + 1) * per), last = Math.ceil(r.length / per);
    box.replaceChildren($('div', {class: 'scroll', tabindex: 0}, $('table', {}, $('thead', {}, $('tr', {}, cs.map(c => $('th', {'aria-sort': by === c.f ? up ? 'ascending' : 'descending' : null}, $('button', {onclick: () => { up = by === c.f ? !up : true; by = c.f; page = 0; show(); }}, c.label + (by === c.f ? up ? ' ▲' : ' ▼' : '')))))),
      $('tbody', {}, part.map(i => $('tr', {class: 'go', onclick: () => record(s, S[s].key[i])}, cs.map((c, n) => n ? td(cell(s, c.f, i)) : $('td', {}, $('a', {href: link({p: 'records', f: st.f, r: [s, S[s].key[i]]})}, cell(s, c.f, i))))))))),
      last > 1 ? $('div', {class: 'bar no-print'}, $('button', {disabled: page === 0, onclick: () => { page--; show(); }}, 'Previous'), T('span', `${n0(page * per + 1)} to ${n0(Math.min(r.length, (page + 1) * per))} of ${n0(r.length)}`, 'sub'), $('button', {disabled: page >= last - 1, onclick: () => { page++; show(); }}, 'Next')) : '');
  }; show(); return box;
}
const sheet = (s, ids, cs = colsOf(s)) => [cs.map(c => c.label + (S[s].fields.find(x => x.f === c.f)?.kind === 'amount' ? ' amount' : '')).flatMap((l, n) => S[s].c[cs[n].f + '_cur'] ? [l, 'Currency'] : [l]), ...ids.map(i => cs.flatMap(c => S[s].c[c.f + '_cur'] ? [raw(s, c.f, i), S[s].c[c.f + '_cur'][i] ?? MISSED] : [raw(s, c.f, i)]))];

// ---- filters
const filterText = () => [...Object.keys(D.attrs).filter(a => st.f[a]?.length).map(a => `${attr(a)}: ${st.f[a].join(', ')}`), st.f.from ? `from ${st.f.from}` : '', st.f.to ? `to ${st.f.to}` : '', st.f.sec ? `section: ${title(st.f.sec)}` : ''].filter(Boolean).join('; ');
const options = a => [...new Set(Object.values(D.sections).flatMap(x => x.attrs[a] ? x.attrs[a].d : []))].sort((x, y) => x === MISSED ? 1 : y === MISSED ? -1 : String(x).localeCompare(String(y)));
function picker(name, values, chosen, change) {
  return $('details', {class: 'pick', 'data-on': chosen.length ? '' : null, ontoggle: e => { if (e.target.open) document.querySelectorAll('.pick[open]').forEach(d => d !== e.target && (d.open = false)); }}, $('summary', {}, name + (chosen.length ? ` (${chosen.length})` : '')),
    $('div', {}, values.map(v => $('label', {}, $('input', {type: 'checkbox', checked: chosen.includes(v), onchange: e => change(e.target.checked ? [...chosen, v] : chosen.filter(x => x !== v))}), $('span', {dir: 'auto'}, v)))));
}
function filterBar() {
  const f = st.f, on = Object.keys(D.attrs).filter(a => f[a]?.length), any = filterText(), shown = Object.keys(D.attrs).filter(a => a !== 'product');
  const day = (k, l) => $('label', {}, l, $('input', {type: 'date', value: f[k] || '', onchange: e => setF({...f, [k]: e.target.value})}));
  const y = +D.date.slice(0, 4), mo = D.date.slice(0, 7), prev = new Date(Date.UTC(y, +D.date.slice(5, 7) - 2, 1)).toISOString().slice(0, 7), quick = {'': 'Any time', month: 'Last month', year: 'This year', last: 'Last year', y12: 'Last 12 months'};
  const last = m => new Date(Date.UTC(+m.slice(0, 4), +m.slice(5, 7), 0)).toISOString().slice(0, 10), range = {'': ['', ''], month: [prev + '-01', last(prev)], year: [`${y}-01-01`, D.date], last: [`${y - 1}-01-01`, `${y - 1}-12-31`], y12: [new Date(Date.UTC(y - 1, +D.date.slice(5, 7) - 1, +D.date.slice(8, 10) + 1)).toISOString().slice(0, 10), D.date]};
  const now = Object.keys(range).find(k => range[k][0] === (f.from || '') && range[k][1] === (f.to || ''));
  const notes = Object.entries(scope.skipped).filter(([a]) => a === 'date' || on.includes(a)).map(([a, ss]) => `${a === 'date' ? 'The date range' : attr(a)} does not filter ${ss.map(title).join(', ')}: ${ss.length > 1 ? 'these have' : 'this has'} no ${a === 'date' ? 'date' : 'link to it'}.`);
  for (const a of on) if (!f[a].includes(MISSED)) { const part = Object.keys(S).filter(s => S[s].a[a] && C.known(s, a) < ENOUGH); if (part.length) notes.push(`${attr(a)} is known for only ${part.map(s => `${(100 * C.known(s, a)).toFixed(0)}% of ${title(s).toLowerCase()}`).join(', ')}, so rates there may mislead.`); }
  if (Object.keys(scope.undated).length) notes.push(`Left out, because their date is ${MISSED}: ${Object.entries(scope.undated).map(([s, n]) => `${n0(n)} in ${title(s)}`).join(', ')}.`);
  if (f.from || f.to) notes.push(`Dates used: ${Object.keys(S).filter(s => S[s].date).map(s => `${title(s)} by ${S[s].fields.find(x => x.f === S[s].date)?.label ?? S[s].date}`).join(', ')}. New records, growth and retention look at the last complete period in the range.`);
  return $('div', {id: 'filters'}, $('div', {class: 'bar'},
    $('label', {}, 'Dates', $('select', {onchange: e => { const [a, b] = range[e.target.value] || [f.from, f.to]; setF({...f, from: a, to: b}); }}, Object.entries(quick).map(([k, t]) => $('option', {value: k, selected: now === k}, t)), now === undefined ? $('option', {selected: true, value: 'own'}, 'Own range') : null)), day('from', 'From'), day('to', 'To'),
    $('label', {}, 'Section', $('select', {onchange: e => setF({...f, sec: e.target.value})}, $('option', {value: ''}, 'All'), Object.keys(S).map(s => $('option', {value: s, selected: f.sec === s}, title(s))))),
    shown.map(a => picker(attr(a), options(a), f[a] || [], v => setF({...f, [a]: v})))),
    any ? $('div', {class: 'bar', style: 'margin-top:8px'}, T('span', 'Active filters:', 'sub'), on.map(a => f[a].map(v => $('button', {class: 'chip', 'aria-label': `Remove filter ${attr(a)} ${v}`, onclick: () => setF({...f, [a]: f[a].filter(x => x !== v)})}, `${attr(a)}: ${v} ×`))),
      f.from || f.to ? $('button', {class: 'chip', onclick: () => setF({...f, from: '', to: ''})}, `${f.from || 'Start'} to ${f.to || 'today'} ×`) : null, f.sec ? $('button', {class: 'chip', onclick: () => setF({...f, sec: ''})}, `${title(f.sec)} ×`) : null, $('button', {onclick: () => setF({})}, 'Reset filters')) : T('p', 'No filters are active. All records are shown.', 'note2'),
    notes.length ? T('p', notes.join(' '), 'note2') : null);
}

// ---- parts used by several pages
const tiles = (sec, ...ids) => ids.flatMap(id => { const m = D.meta.find(x => x.id === id); return S[m.section] ? [{id: 'k:' + id, t: m.name, s: m.section, size: 'tile', many: () => kp(id).map(tile)}] : []; });
const by = (id, ttl, sub, f, form) => { const m = D.meta.find(x => x.id === id); return S[m.section]?.c[f] || (id === 'customers_by_status' || id === 'customers_by_age') && S.customers ? [{id: 'c:' + id, t: ttl, s: m.section, node: () => { const k = kp(id)[0]; return k.value == null ? $('div', {class: 'card'}, T('h3', ttl), T('p', `Not calculable. ${k.reason}.`, 'sub')) : !k.groups.length ? plot(null, {title: ttl}) : id === 'customers_by_status' || id === 'customers_by_age' ? plot({type: 'bar', title: ttl, subtitle: sub, labels: k.groups.map(g => g.label), values: k.groups.map(g => g.count), unit: '', pick: i => drill({k: id, gl: k.groups[i].label})}) : (form === 'donut' ? donut : bars)(ttl, sub, m.section, f, k.groups); }}] : []; };
const trend = (id, ttl, sub, area = true) => D.series.filter(s => s.id === id || s.id.startsWith(id + ':')).map(s => ({id: 't:' + s.id, t: ttl + (s.currency ? ` (${s.currency})` : ''), s: s.section, node: () => {
  const x = C.series(s.id, scope, st.f), gone = x.periods.filter((_, i) => x.values[i] == null), t = ttl + (s.currency ? ` (${s.currency})` : '');
  return x.values.some(v => v != null) ? plot({type: 'line', area, title: t, subtitle: `${sub} Complete ${s.freq === 'M' ? 'months' : 'weeks'} only.${gone.length ? ` Gap: every amount is ${MISSED} in ${gone.join(', ')}.` : ''}`, x: x.periods, unit: '', series: [{name: s.name, values: x.values}], pick: i => drill({m: s.id, at: x.periods[i]})}) : plot(null, {title: t, empty: 'No complete period lies in the chosen dates.'}); }}));
function rateBy(id, sec, a, ttl, sub) {             // a rate for every group, largest groups first
  if (!S[sec]?.a[a]) return [];
  return [{id: `r:${id}:${a}`, t: ttl, s: sec, node: () => {
    const sure = C.known(sec, a); if (sure < ENOUGH) return $('div', {class: 'card'}, T('h3', ttl), T('p', `Not shown. The ${attr(a).toLowerCase()} is known for only ${(100 * sure).toFixed(0)}% of ${title(sec).toLowerCase()}, so these rates would mislead.`, 'sub'));
    const m = new Map(); for (const i of scope.rows[sec]) for (const v of S[sec].a[a][i]) m.set(v, [...(m.get(v) || []), i]);
    const g = [...m].map(([v, r]) => [v, C.kpi(id, {...scope, rows: {...scope.rows, [sec]: r}})[0]]).filter(x => x[1].value != null).sort((x, y) => y[1].denominator - x[1].denominator).slice(0, 12).sort((x, y) => y[1].value - x[1].value);
    return plot({type: 'bar', title: ttl, subtitle: sub, labels: g.map(x => `${x[0]} (${x[1].denominator}${x[1].denominator < FEW ? ', few' : ''})`), values: g.map(x => x[1].value), unit: '%', pick: i => drill({k: id, a: [a, g[i][0]]})}, {title: ttl, empty: 'No group has records with a known result.'}); }}];
}
function sums(id, ttl, sub, s, rows, f, get) {      // money per group, one card per currency
  if (!S[s]?.c.amount) return [];
  const curs = [...new Set(S[s].c.amount_cur.filter(v => v != null))].sort();
  return curs.map(cur => ({id: `m:${id}:${cur}`, t: `${ttl} (${cur})`, s, node: () => {
    const c = S[s].c, m = new Map(); for (const i of rows()) if (c.amount[i] != null && c.amount_cur[i] === cur) { const k = C.label(get(i)); m.set(k, (m.get(k) || 0) + c.amount[i]); }
    const g = [...m].sort((a, b) => b[1] - a[1]).slice(0, 12); return plot({type: 'bar', title: `${ttl} (${cur})`, subtitle: sub + (m.size > 12 ? ` The 12 largest of ${m.size}.` : ''), labels: g.map(x => x[0]), values: g.map(x => x[1]), unit: '', pick: f ? i => drill({s, eq: {[f]: [g[i][0]], ...(s === 'sales' ? {status: ['confirmed']} : s === 'opportunities' ? {status: ['open']} : {})}}) : null}, {title: `${ttl} (${cur})`}); }}));
}
const people = () => {                              // one row per employee
  const o = 'owner'; if (!D.attrs[o]) return [];
  return [{id: 'owners', t: 'Employee performance', s: null, size: 'wide', node: () => {
    const ids = ['total_leads', 'lead_conversion', 'win_rate', 'actual_revenue', 'completed', 'overdue', 'follow_up_rate'].filter(id => { const m = D.meta.find(x => x.id === id); return S[m.section]?.a[o]; }), names = options(o).filter(v => !st.f.owner?.length || st.f.owner.includes(v)).slice(0, 40);
    const rows = names.map(v => { const sc = C.scope({...st.f, owner: [v]}); return [v, ...ids.map(id => C.kpi(id, sc).map(k => (k.value == null ? 'Not calculable' : kv(k)) + (k.note ? ' *' : '')).join('; '))]; }), head = [attr(o), ...ids.map(id => D.meta.find(m => m.id === id).name)];
    return $('div', {class: 'card'}, T('h3', 'Employee performance'), T('p', 'Read the figures together: employees may handle different kinds of cases. * rests on fewer than 30 records.', 'sub'), table(head, rows), $('div', {class: 'tools'}, $('button', {class: 'plain', onclick: () => csv([head, ...rows], 'Employee performance')}, 'CSV'))); }}];
};
const recent = () => [{id: 'overall', t: 'Overall performance', s: null, node: () => {
  const r = D.series.map(s => C.series(s.id, scope, st.f)).filter(x => x.values.length > 1).map(x => { const [a, b] = x.values.slice(-2), p = a && b != null ? 100 * (b - a) / a : null; return [x.name, `${b == null ? MISSED : full(b)}`, a == null ? MISSED : full(a), p == null ? '-' : `${p > 0 ? '▲ +' : p < 0 ? '▼ ' : ''}${p.toFixed(0)}%`]; });
  const s = D.series[0], x = s && C.series(s.id, scope, st.f); return $('div', {class: 'card'}, T('h3', 'Overall performance'), x?.periods.length > 1 ? T('p', `The last complete ${s.freq === 'M' ? 'month' : 'week'} against the one before. Small numbers move a lot by chance.`, 'sub') : null, r.length ? table(['', 'Last', 'Before', 'Change'], r) : T('p', 'There are not two complete periods to compare.', 'sub')); }}];
const funnel = () => S.leads && C.linked('opportunities', 'lead') ? [{id: 'funnel', t: 'Sales funnel', s: 'leads', node: () => {
  const k = C.linked('opportunities', 'lead'), o = S.opportunities.c.status, any = new Set(k.filter(Boolean)), won = new Set(k.filter((x, i) => x && o?.[i] === 'won')), L = scope.rows.leads, v = [L, L.filter(i => any.has(S.leads.key[i])), L.filter(i => won.has(S.leads.key[i]))];
  return L.length ? plot({type: 'funnel', title: 'Sales funnel', subtitle: 'How far the leads came, by their linked opportunities', labels: ['Leads', 'With an opportunity', 'With a won deal'], values: v.map(x => x.length), pick: i => drill({fn: i})}) : plot(null, {title: 'Sales funnel'}); }}] : [];
const lists = (id, ttl, sub, s, pick, cols) => S[s] ? [{id: 'l:' + id, t: ttl, s, size: 'wide', node: () => { const r = scope.rows[s].filter(pick), cs = colsOf(s).filter(c => cols.includes(c.f)); return $('div', {class: 'card'}, T('h3', `${ttl} (${n0(r.length)})`), T('p', sub, 'sub'), r.length ? recTable(s, r, {cols: cs, per: 8, sort: cols.at(-1)}) : T('p', 'Nothing here.', 'sub'), r.length ? $('div', {class: 'tools'}, $('button', {class: 'plain', onclick: () => csv(sheet(s, r), ttl)}, 'CSV'), $('button', {class: 'plain', onclick: () => xlsx([[ttl, sheet(s, r)]], ttl)}, 'Excel')) : null); }}] : [];
const forecasts = sec => D.forecasts.filter(f => sec.includes(f.section)).map(f => ({id: 'f:' + f.metric, t: `Forecast: ${f.name}`, s: f.section, node: () => {
  const s = D.series.find(x => x.id === f.metric), past = s.values.slice(-18), pad = Array(past.length - 1).fill(null), k = plot({type: 'line', title: `Forecast: ${f.name}`, subtitle: `Not guaranteed. Shaded: where about 80% of past errors would fall. Method: ${f.method}, tested ${f.tests} times on past data, missed by ${(100 * f.error).toFixed(0)}% on average.${f.skill <= 0 ? ' It is no better than repeating the last value.' : ''}`, x: [...s.periods.slice(-18), ...f.periods], unit: '', series: [{name: 'Actual', values: [...past, ...f.periods.map(() => null)]}, {name: 'Forecast', values: [...pad, past.at(-1), ...f.forecast]}], band: {lo: [...pad, past.at(-1), ...f.low], hi: [...pad, past.at(-1), ...f.high]}});
  if (filterText()) k.append(T('p', 'Based on all records. Filters do not change it.', 'note2')); return k; }}));

// ---- insights
const KINDS = {finding: 'Important findings', problem: 'Problems', trend: 'Trends', unusual: 'Unusual changes', cause: 'Possible causes', opportunity: 'Growth opportunities', prediction: 'Predictions', recommendation: 'Recommended actions'};
function insight(x, open) {
  return $('details', {class: 'ins', open: open || PRINT}, $('summary', {}, $('b', {dir: 'auto'}, x.title), ' ', $('span', {class: 'badge'}, x.status_text), $('span', {class: 'badge'}, S[x.section]?.title || x.section)),
    $('div', {}, T('p', x.text), T('p', `Why it matters: ${x.why}`), $('dl', {}, Object.entries(x.evidence).flatMap(([k, v]) => [T('dt', k), T('dd', String(v))])), x.limits ? T('p', `Limits: ${x.limits}`, 'sub') : null,
      x.parts ? $('div', {}, T('p', 'All groups:', 'sub'), table(['Group', 'Part'], x.parts.map(([k, v]) => [k, full(v)]))) : null, $('p', {class: 'sub'}, `Evidence: ${x.finding_ids.join(', ')} in the report. `, x.records.length ? $('button', {class: 'no-print', onclick: () => drill({i: x.id})}, `Show ${plural(x.records.length, 'record')}`) : null)));
}
const topInsights = () => [{id: 'top', t: 'Most important insights', s: null, size: 'wide', node: () => { const r = D.insights.filter(x => x.top); return $('div', {class: 'card'}, T('h3', 'Most important insights'), D.written ? T('p', D.written.headline, 'headline') : null, r.length ? r.map(x => insight(x)) : T('p', 'No finding stands out in these data.', 'sub'), T('p', 'From all records. Filters do not change the insights. ', 'sub'), $('a', {href: link({p: 'insights', f: st.f})}, 'All insights')); }}];

// ---- statistics and rankings: C.ranks says what these data can rank and does the ranking; this part shows it
const K = C.ranks, FREQ = {W: 'week', M: 'month', Q: 'quarter', Y: 'year'}, LIMITS = [3, 5, 10, 20, 50];
let rk = {m: '', by: '', least: 1, n: 5, show: 'both', v: '', vn: 5, vshow: 'both', names: [], base: 'all', cols: [], q: '', tn: 5, tshow: 'both'};
const mname = m => m.name + (m.currency ? ` (${m.currency})` : ''), mval = (m, v) => v == null ? 'Not calculable' : kv({value: v, unit: m.unit, currency: m.currency}), dname = k => K.dims.find(d => d.key === k)?.title || k;
const gname = (dim, v) => { const i = dim === 'customer' ? S.customers?.at.get(v) : null, n = i == null ? null : S.customers.c.name?.[i]; return n && n !== v ? `${n} (${v})` : v; };
const choose = (name, opts, value, set) => $('label', {}, name, $('select', {'aria-label': name, onchange: e => { set(e.target.value); render(); }}, opts.map(([v, t]) => $('option', {value: v, selected: String(v) === String(value)}, t))));
const SHOWN = [['both', 'Highest and lowest'], ['top', 'Highest only'], ['low', 'Lowest only']];
function setting() {                                // the chosen measure, group and period, or the nearest that these data offer
  const all = K.measures.filter(m => !st.f.sec || m.section === st.f.sec), can = all.filter(m => m.dims.length), pref = ['actual_revenue', 'win_rate', 'total_sales', 'lead_conversion'];
  const m = all.find(m => m.key === rk.m) || pref.map(id => can.find(m => m.id === id)).find(Boolean) || can[0] || all[0]; if (!m) return null;
  const by = m.dims.includes(rk.by) ? rk.by : (d => d.find(x => K.rank(m, x, scope).list.length > 1) || d[0])([...new Set(['owner', 'source', 'product', 'customer', ...m.dims])].filter(d => m.dims.includes(d) && K.sure(m, d))) || m.dims[0] || '', qs = Object.keys(K.periods[m.section] || {}), q = qs.includes(rk.q) ? rk.q : qs.includes('M') ? 'M' : qs[0] || '';
  return {all, m, by, qs, q, sure: !by || K.sure(m, by)};
}
function rankHead() {
  const s = setting(); if (!s) return null; const secs = [...new Set(s.all.map(m => m.section))];
  return $('div', {class: 'card no-print'}, $('div', {class: 'bar'}, $('label', {}, 'Measure', $('select', {'aria-label': 'Measure', onchange: e => { rk.m = e.target.value; rk.names = []; render(); }}, secs.map(x => $('optgroup', {label: title(x)}, s.all.filter(m => m.section === x).map(m => $('option', {value: m.key, selected: m === s.m}, mname(m))))))),
    s.by ? choose('Rank by', s.m.dims.map(d => [d, dname(d)]), s.by, v => { rk.by = v; rk.names = []; }) : null, choose('Fewest records per group', [1, 5, 10, 30, 100].map(n => [n, n === 1 ? 'Any number' : `${n} or more`]), rk.least, v => { rk.least = +v; })),
    T('p', `${s.m.formula}.${s.m.low ? ' A low value is usually the better one here.' : ''} The filters above apply.`, 'note2'));
}
function grid(cols, rows, name, o = {}) {           // a table that sorts by any column. cell: text, or [value to sort by, text, function on click]
  const box = $('div', {}), per = o.per || 25, val = c => Array.isArray(c) ? c[0] : c, txt = c => Array.isArray(c) ? c[1] : c; let by = -1, up = true, page = 0;
  const show = () => {
    const r = by < 0 ? rows : [...rows].sort((a, b) => { const x = val(a[by]), y = val(b[by]); return x == null ? y == null ? 0 : 1 : y == null ? -1 : (typeof x === 'string' ? x.localeCompare(y, undefined, {numeric: true}) : x - y) * (up ? 1 : -1); }), last = Math.ceil(r.length / per);
    box.replaceChildren($('div', {class: 'scroll', tabindex: 0}, $('table', {}, $('thead', {}, $('tr', {}, cols.map((c, n) => $('th', {'aria-sort': by === n ? up ? 'ascending' : 'descending' : null}, $('button', {onclick: () => { up = by === n ? !up : typeof val(rows.find(r => val(r[n]) != null)?.[n]) === 'string' || c === 'Rank'; by = n; page = 0; show(); box.querySelectorAll('th button')[n].focus(); }}, c + (by === n ? up ? ' ▲' : ' ▼' : '')))))),
      $('tbody', {}, r.slice(page * per, (page + 1) * per).map(x => $('tr', {}, x.map(c => Array.isArray(c) && c[2] ? $('td', {dir: 'auto'}, $('a', {href: c[2]}, c[1])) : td(String(txt(c))))))))),
      last > 1 ? $('div', {class: 'bar no-print'}, $('button', {disabled: page === 0, onclick: () => { page--; show(); }}, 'Previous'), T('span', `${n0(page * per + 1)} to ${n0(Math.min(r.length, (page + 1) * per))} of ${n0(r.length)}`, 'sub'), $('button', {disabled: page >= last - 1, onclick: () => { page++; show(); }}, 'Next')) : '');
  }; show(); const out = f => [cols, ...rows.map(r => r.map(f))];
  return $('div', {class: 'card'}, T('h3', name), o.note ? T('p', o.note, 'sub') : null, box, $('div', {class: 'tools'}, $('button', {class: 'plain', 'aria-label': `Save ${name} as CSV`, onclick: () => csv(out(txt), name)}, 'CSV'), $('button', {class: 'plain', 'aria-label': `Save ${name} as Excel`, onclick: () => xlsx([[name, out(c => typeof val(c) === 'number' ? val(c) : txt(c))]], name)}, 'Excel')));
}
function ends(list, n, show, unit, what, sub, pick) { // charts of the highest and the lowest. Nothing is shown in both
  const a = show === 'both' ? Math.min(n, Math.ceil(list.length / 2)) : n, b = show === 'both' ? Math.min(n, Math.floor(list.length / 2)) : n, hi = list.slice(0, a), lo = list.slice(-b).reverse(), out = [];
  const one = (word, r) => { const next = word === 'Highest' ? list[r.length] : list[list.length - r.length - 1], tie = next && r.length && next.rank === r.at(-1).rank; return plot({type: 'bar', title: `${word} ${n0(r.length)}: ${what}`, subtitle: `${sub} ${n0(list.length)} ranked.${tie ? ' Others share the last value shown; see the table.' : ''}`, labels: r.map(x => `${x.rank}. ${x.name ?? x.label}${x.few ? ' *' : ''}`), values: r.map(x => x.value), max: list[0]?.value, unit, pick: i => pick(r[i])}); };
  if (show !== 'low') out.push(one('Highest', hi)); if (show !== 'top' && (lo.length && b || show === 'low')) out.push(one('Lowest', lo));
  return $('div', {class: 'cards'}, out.map(x => $('div', {class: 'w'}, x)));
}
const few = (m, x) => m.how !== 'count' && m.how !== 'sum' && x.n < FEW, part = (ttl, sub, ...k) => $('section', {}, $('h3', {class: 'part'}, ttl), sub ? T('p', sub, 'sub') : null, ...k), bar2 = (...k) => $('div', {class: 'bar no-print', style: 'margin:10px 0'}, ...k), note = t => T('p', t, 'note');
const limit = (name, value, set) => choose(name, LIMITS.map(n => [n, n]), value, v => set(+v)), opens = (m, by, k) => link({p: 'records', f: st.f, d: {rk: [m.key, by, k]}});
const unfair = s => `Not shown. ${dname(s.by)} is known for only ${(100 * C.known(s.m.section, s.by)).toFixed(0)}% of ${title(s.m.section).toLowerCase()}, so these rates would mislead. Choose another group or measure.`;
const ranked = (s, sc = scope, rows, m = s.m) => { const r = K.rank(m, s.by, sc, rows, rk.least); r.list.forEach(x => { x.name = gname(s.by, x.label); x.few = few(m, x); }); return r; };
const gap = (m, rows) => { const n = K.measure(m, scope, rows).left; return n ? `${plural(n, 'record')} left out of ${mname(m)}, because a needed value is ${MISSED}.` : ''; };
function rankNotes(s, r) {
  const g = dname(s.by).toLowerCase(), names = x => x.slice(0, 4).map(y => gname(s.by, y.label)).join(', ') + (x.length > 4 ? ` and ${n0(x.length - 4)} more` : '');
  return [gap(s.m, scope.rows[s.m.section]), r.missed ? `${plural(r.missed, 'record')} not ranked, because the ${g} is ${MISSED}.` : '', r.none.length ? `Without a result, so not ranked: ${names(r.none)}.` : '', r.few.length ? `Under ${rk.least} records, so not ranked: ${names(r.few)}.` : '', r.several ? 'A record linked to several groups counts in each of them.' : '', r.list.some(x => x.few) ? `* rests on fewer than ${FEW} records, so its place may be chance.` : ''].filter(Boolean).join(' ');
}
function rankGroups() {
  const s = setting(), ttl = 'Top and bottom rankings'; if (!s?.by) return part(ttl, '', note('These data have no column to group this measure by.')); if (!s.sure) return part(ttl, '', note(unfair(s)));
  const r = ranked(s), L = r.list, m = s.m, adds = (m.how === 'count' || m.how === 'sum') && !r.several && L.every(x => x.value >= 0), total = L.reduce((a, x) => a + x.value, 0);
  const controls = bar2(choose('Show groups', SHOWN, rk.show, v => { rk.show = v; }), limit('How many groups', rk.n, v => { rk.n = v; }));
  if (!L.length) return part(ttl, '', controls, note(`No ${dname(s.by).toLowerCase()} can be ranked with these filters. ${rankNotes(s, r)}`));
  return part(ttl, rankNotes(s, r), controls, ends(L, rk.n, rk.show, m.unit, `${mname(m)} by ${dname(s.by).toLowerCase()}`, 'Select a bar to see its records.', x => drill({rk: [m.key, s.by, x.label]})),
    grid(['Rank', dname(s.by), mname(m), 'Records', ...(adds && total ? ['Share of ranked total'] : [])], L.map(x => [x.rank, [x.name, x.name, opens(m, s.by, x.label)], [x.value, mval(m, x.value) + (x.few ? ' *' : '')], [x.n, n0(x.n)], ...(adds && total ? [[100 * x.value / total, `${(100 * x.value / total).toFixed(1)}%`]] : [])]), `Full ranking: ${mname(m)} by ${dname(s.by).toLowerCase()}`, {note: 'Select a column heading to sort. Equal values share a rank.', per: 10}));
}
function rankValues() {
  const ttl = 'Highest and lowest values', V = K.values.filter(v => !st.f.sec || v.section === st.f.sec), v = V.find(x => x.key === rk.v) || V.find(x => x.kind === 'amount' && x.section === 'sales') || V.find(x => x.kind === 'amount') || V[0]; if (!v) return part(ttl, '', note('These data hold no amounts or other numbers to rank.'));
  const s = v.section, c = S[s].c, k = v.kind === 'percent' ? 100 : 1, rows = scope.rows[s], base = rows.filter(i => !v.only || c.status[i] === v.only), own = S[s].fields.find(x => x.f === v.field)?.label || v.name, nm = mname({...v, name: own}), lost = base.filter(i => c[v.field][i] == null).length, bare = v.currency ? base.filter(i => c[v.field][i] != null && c[v.field + '_cur'][i] == null).length : 0;
  const L = K.order(K.usable(v, rows).map(i => ({i, label: S[s].key[i], name: c.name?.[i] ? `${c.name[i]} (${S[s].key[i]})` : S[s].key[i], value: k * c[v.field][i]}))), at = L.map(x => x.value), mid = at.length ? at.length % 2 ? at[(at.length - 1) / 2] : (at[at.length / 2 - 1] + at[at.length / 2]) / 2 : null;
  const controls = bar2(choose('Value', V.map(x => [x.key, `${title(x.section)}: ${mname({...x, name: S[x.section].fields.find(y => y.f === x.field)?.label || x.name})}`]), v.key, x => { rk.v = x; }), choose('Show values', SHOWN, rk.vshow, x => { rk.vshow = x; }), limit('How many values', rk.vn, x => { rk.vn = x; }));
  const why = [v.only ? `Only ${v.only} ${title(s).toLowerCase()} count.` : s === 'sales' ? `Every sale counts, because the status is ${MISSED} or not understood.` : '', lost ? `${plural(lost, 'record')} left out, because the value is ${MISSED}.` : '', bare ? `${plural(bare, 'record')} left out, because the currency is ${MISSED}.` : ''].filter(Boolean).join(' ');
  if (!L.length) return part(ttl, why, controls, note('No record has this value with these filters.'));
  const cs = colsOf(s).filter(x => ['status_text', 'owner', 'type', S[s].date].includes(x.f));
  return part(ttl, `Single records of ${title(s).toLowerCase()}. ${why}`, controls, $('div', {class: 'card'}, kpis([['Highest', at[0]], ['Lowest', at.at(-1)], ['Average', at.reduce((a, b) => a + b, 0) / at.length], ['Median', mid]].map(([l, x]) => ({label: l + (v.currency ? ` (${v.currency})` : ''), value: x, unit: v.unit})).concat({label: 'Records', value: at.length, unit: ''}))),
    ends(L, rk.vn, rk.vshow, v.unit, nm, 'Select a bar to open its record.', x => record(s, x.label)), grid(['Rank', first(S[s].one), nm, ...cs.map(x => x.label)], L.map(x => [x.rank, [x.name, x.name, link({p: 'records', f: st.f, r: [s, x.label]})], [x.value, mval(v, x.value)], ...cs.map(y => [y.kind === 'date' ? c[y.f][x.i] : cell(s, y.f, x.i), cell(s, y.f, x.i)])]), `All values: ${title(s)}, ${nm}`, {per: 10}));
}
function rankCompare() {
  const s = setting(), ttl = 'Performance comparison'; if (!s?.by) return part(ttl, '', note('These data have no column to compare this measure by.')); if (!s.sure) return part(ttl, '', note(unfair(s)));
  const r = ranked(s), L = r.list, m = s.m, sums = m.how === 'count' || m.how === 'sum', whole = sums ? (L.length ? L.reduce((a, x) => a + x.value, 0) / L.length : null) : K.measure(m, scope, scope.rows[m.section]).value;
  const chosen = L.filter(x => rk.names.includes(x.label)), G = chosen.length ? chosen : L.slice(0, 5), way = [['all', sums ? 'Average of all groups' : 'All records together'], ['best', 'Highest group'], ...L.map(x => ['g:' + x.label, x.name])], to = way.find(x => x[0] === rk.base) || way[0], ref = to[0] === 'all' ? whole : to[0] === 'best' ? L[0]?.value : L.find(x => 'g:' + x.label === to[0]).value;
  const byName = new Map(L.map(x => [x.name, x.label])), controls = bar2(picker('Compare groups', L.map(x => x.name), G.map(x => x.name), v => { rk.names = v.map(n => byName.get(n)); render(); }), choose('Against', way, to[0], v => { rk.base = v; }));
  if (L.length < 2) return part(ttl, '', note(`At least two groups with a result are needed. ${rankNotes(s, r)}`));
  const pct = m.unit === '%', D2 = G.map(x => ({...x, d: x.value - ref})), sign = d => (d > 0 ? '+' : '') + (pct ? `${d.toFixed(1)} points` : full(d));
  const same = K.measures.filter(x => x.dims.includes(s.by) && (!st.f.sec || x.section === st.f.sec)), cols = same.filter(x => rk.cols.length ? rk.cols.includes(x.key) : ['total_leads', 'lead_conversion', 'win_rate', 'total_sales', 'actual_revenue', 'average_sale', 'follow_up_rate', 'overdue'].includes(x.id)), use = cols.length ? cols : same.slice(0, 6), names = new Map(same.map(x => [mname(x), x.key]));
  const score = use.map(x => K.sure(x, s.by) ? new Map(ranked(s, scope, scope.rows[x.section], x).list.map(y => [y.label, y])) : null), hidden = use.filter((_, i) => !score[i]);
  return part(ttl, `${mname(m)} by ${dname(s.by).toLowerCase()}, against ${to[0] === 'all' ? sums ? 'the average of all groups' : 'all records together' : to[0] === 'best' ? `the highest group, ${L[0]?.name}` : to[1]}: ${mval(m, ref)}. A difference does not show its cause.`, controls,
    $('div', {class: 'cards'}, $('div', {class: 'w'}, plot({type: 'bar', signed: true, title: `Difference: ${mname(m)}`, subtitle: `${pct ? 'In percentage points. ' : ''}Above or below ${mval(m, ref)}.`, labels: D2.map(x => x.name + (x.few ? ' *' : '')), values: D2.map(x => x.d), unit: '', pick: i => drill({rk: [m.key, s.by, D2[i].label]})})),
      $('div', {class: 'w'}, grid([dname(s.by), 'Rank', mname(m), 'Difference', ...(pct ? [] : ['Relative'])], D2.map(x => [[x.name, x.name, opens(m, s.by, x.label)], x.rank, [x.value, mval(m, x.value) + (x.few ? ' *' : '')], [x.d, sign(x.d)], ...(pct ? [] : [[ref ? 100 * x.d / Math.abs(ref) : null, ref ? `${x.d > 0 ? '+' : ''}${(100 * x.d / Math.abs(ref)).toFixed(0)}%` : '-']])]), 'Comparison', {note: 'Select a column heading to sort.'}))),
    bar2(picker('Scorecard figures', [...names.keys()], use.map(mname), v => { rk.cols = v.map(n => names.get(n)); render(); })),
    grid([dname(s.by), ...use.filter((_, i) => score[i]).map(mname)], G.map(x => [x.name, ...use.flatMap((y, i) => { if (!score[i]) return []; const z = score[i].get(x.label); return [z ? [z.value, `${mval(y, z.value)} (#${z.rank})${z.few ? ' *' : ''}`] : [null, 'Not calculable']]; })]), 'Scorecard', {note: `The rank among all groups is in brackets; #1 is the highest value, which is not always the best.${G.some(x => use.some((_, i) => score[i]?.get(x.label)?.few)) ? ` * rests on fewer than ${FEW} records.` : ''}${hidden.length ? ` Not shown, because the group is known for too few records: ${hidden.map(mname).join(', ')}.` : ''}`}));
}
function rankTime() {
  const s = setting(), ttl = 'Rankings over time'; if (!s?.q) return part(ttl, '', note(s ? `${title(s.m.section)} have no dates with two complete periods.` : 'Nothing can be ranked over time.'));
  const m = s.m, sec = m.section, w = FREQ[s.q], ps = K.spans(sec, s.q, st.f), all = K.overTime(m, ps, scope), have = all.filter(x => x.value != null), gone = all.filter(x => x.value == null), when = p => p.split('/')[0], field = S[sec].fields.find(x => x.f === S[sec].date)?.label ?? S[sec].date;
  const controls = bar2(choose('Period', s.qs.map(q => [q, first(FREQ[q]) + 's']), s.q, v => { rk.q = v; }), choose('Show periods', SHOWN, rk.tshow, v => { rk.tshow = v; }), limit('How many periods', rk.tn, v => { rk.tn = v; }));
  const lost = gap(m, ps.flatMap(p => K.inside(sec, p, scope))), why = `Complete ${w}s only, by ${field}.${lost ? ' ' + lost : ''}${m.how !== 'count' && m.how !== 'sum' || ['won', 'lost', 'accepted', 'rejected'].includes(m.id) ? ` Records of the newest ${w}s have had less time to reach a result.` : ''}${gone.length ? ` Without a result, so not ranked: ${gone.slice(0, 6).map(x => when(x.label)).join(', ')}${gone.length > 6 ? ` and ${gone.length - 6} more` : ''}.` : ''}`;
  if (!have.length) return part(ttl, why, controls, note(`No complete ${w} in the chosen dates has a result.`));
  const to = x => ({rp: [m.key, s.q, x.label]}), R0 = K.order(have.map(x => ({...x, name: when(x.label), few: few(m, x)}))), place = new Map(R0.map(x => [x.label, x]));
  const out = [ends(R0, rk.tn, rk.tshow, m.unit, `${mname(m)} by ${w}`, `Select a bar to see its records.${R0.some(x => x.few) ? ` * under ${FEW} records.` : ''}`, x => drill(to(x))),
    $('div', {class: 'cards', style: 'margin:14px 0'}, $('div', {class: 'w'}, plot({type: 'line', area: ['count', 'sum'].includes(m.how), title: `${mname(m)} in order of time`, subtitle: 'A gap means there is no result.', x: all.map(x => x.label), unit: m.unit, series: [{name: mname(m), values: all.map(x => x.value)}], pick: i => drill(to(all[i]))})),
      $('div', {class: 'w'}, grid([first(w), 'Rank', mname(m), `Change from the ${w} before`], all.map((x, i) => { const a = all[i - 1]?.value, d = x.value == null || a == null ? null : x.value - a; return [[x.label, when(x.label), link({p: 'records', f: st.f, d: to(x)})], [place.get(x.label)?.rank ?? null, String(place.get(x.label)?.rank ?? '-')], [x.value, mval(m, x.value)], [d, d == null ? '-' : (d > 0 ? '+' : '') + (m.unit === '%' ? `${d.toFixed(1)} points` : full(d))]]; }).reverse(), `Every ${w}`, {per: 8})))];
  if (s.by && !s.sure) out.push(note(`Places of groups: ${unfair(s)}`));
  else if (s.by && ps.length > 1) {
    const [p0, p1] = ps.slice(-2), A = ranked(s, scope, K.inside(sec, p0, scope)), B = ranked(s, scope, K.inside(sec, p1, scope)), was = new Map(A.list.map(x => [x.label, x])), now = new Map(B.list.map(x => [x.label, x])), ids = [...new Set([...now.keys(), ...was.keys()])], last = ps.slice(-8), lead = ranked(s).list.slice(0, rk.tn);
    out.push($('div', {class: 'cards'}, $('div', {class: 'w'}, ids.length ? grid([dname(s.by), `Rank ${when(p1.label)}`, `Rank ${when(p0.label)}`, 'Places', when(p1.label), when(p0.label)], ids.map(k => { const b = now.get(k), a = was.get(k), d = a && b ? a.rank - b.rank : null; return [gname(s.by, k), [b?.rank ?? null, b ? String(b.rank) : '-'], [a?.rank ?? null, a ? String(a.rank) : '-'], [d, d == null ? '-' : d > 0 ? `▲ ${d}` : d < 0 ? `▼ ${-d}` : '='], [b?.value ?? null, b ? mval(m, b.value) + (b.few ? ' *' : '') : '-'], [a?.value ?? null, a ? mval(m, a.value) + (a.few ? ' *' : '') : '-']]; }), `How places changed: ${dname(s.by).toLowerCase()}`, {note: `${mname(m)} in the last two complete ${w}s. - means no result in that ${w}. Places move easily when few records stand behind them.`, per: 8}) : note(`No group has a result in the last two complete ${w}s.`)),
      lead.length ? $('div', {class: 'w'}, plot({type: 'matrix', title: `${mname(m)} by ${dname(s.by).toLowerCase()} and ${w}`, subtitle: `Highest groups first, the last ${last.length} complete ${w}s. Stronger colour means higher.`, rows: lead.map(x => x.name), cols: last.map(p => when(p.label)), matrix: (() => { const cells = last.map(p => new Map(K.rank(m, s.by, scope, K.inside(sec, p, scope)).list.map(x => [x.label, x.value]))); return lead.map(x => cells.map(c => c.get(x.label) ?? null)); })(), unit: m.unit})) : null));
  }
  return part(ttl, why, controls, ...out);
}
const rankPage = () => K.measures.length || K.values.length ? [{id: 'groups', t: 'Top and bottom rankings', node: rankGroups}, {id: 'values', t: 'Highest and lowest values', node: rankValues}, {id: 'compare', t: 'Performance comparison', node: rankCompare}, {id: 'time', t: 'Rankings over time', node: rankTime},
  ...(K.gone.some(x => !st.f.sec || x.section === st.f.sec) ? [{id: 'gone', t: 'What cannot be ranked', node: () => $('div', {class: 'card'}, T('h3', 'What cannot be ranked'), T('p', 'These figures lack data, so they are not offered above.', 'sub'), table(['Figure', 'Section', 'Reason'], K.gone.filter(x => !st.f.sec || x.section === st.f.sec).map(x => [x.name, title(x.section), x.reason])))}] : [])].map(w => ({...w, s: null, size: 'wide'})) : null;

// ---- pages
const open = i => S.opportunities.c.status?.[i] === 'open', due = d => d != null && d < C.NOW, soon = (d, n) => d != null && d >= C.NOW && d <= C.NOW + n * DAY, yes = i => S.sales.c.status?.[i] === 'confirmed';
const money = (s, st) => S[s].c.status ? scope.rows[s].filter(st) : [];
const sub = (g, list) => list.map(w => ({...w, g}));      // a named part of a page
const PAGES = {
  overview: ['Overview Dashboard', () => [
    ...sub('Key figures', [...tiles('', 'total_leads', 'total_customers', 'total_opportunities', 'total_sales', 'actual_revenue', 'expected_revenue', 'lead_conversion', 'win_rate')]),
    ...sub('Top insights', [...topInsights()]),
    ...sub('Revenue and sales trends', [...trend('revenue', 'Actual revenue', 'From confirmed sales.'),
      ...trend('sales', 'Confirmed sales', 'Number of sales.')]),
    ...sub('Overall performance', [...funnel(),
      ...recent()])]],
  leads: ['Lead Analytics', () => S.leads ? [
    ...sub('Key figures', [...tiles('', 'total_leads', 'new_leads', 'lead_growth', 'lead_conversion', 'qualification_rate', 'lead_to_opportunity')]),
    ...sub('Sources and qualification', [...by('leads_by_source', 'Lead sources', 'Number of leads', 'source'),
      ...by('leads_by_status', 'Lead status', 'Share of leads', 'status_text', 'donut'),
      ...(S.leads.c.rating ? [{id: 'rating', t: 'Lead quality', s: 'leads', node: () => bars('Lead quality', 'Leads by rating', 'leads', 'rating', C.tally(scope.rows.leads, i => S.leads.c.rating[i]))}] : [])]),
    ...sub('Conversion and performance', [...rateBy('lead_conversion', 'leads', 'source', 'Conversion by lead source', 'Converted leads as a share of judged leads. Number of leads in brackets.'),
      ...funnel(),
      ...rateBy('lead_conversion', 'leads', 'owner', 'Conversion by employee', 'Number of leads in brackets.')]),
    ...sub('Growth and forecast', [...trend('new_leads', 'Lead growth', 'New leads by creation date.'),
      ...forecasts(['leads'])]),
    ...sub('Follow-ups', [...(S.leads.c.follow_up ? lists('lf', 'Lead follow-ups that are late', `Follow-up date before ${D.date}, lead still open`, 'leads', i => due(S.leads.c.follow_up[i]) && !['converted', 'unqualified'].includes(S.leads.c.status?.[i]), ['_key', 'name', 'status_text', 'owner', 'follow_up']) : [])])] : null],
  opportunities: ['Opportunity Analytics', () => S.opportunities ? [
    ...sub('Key figures', [...tiles('', 'total_opportunities', 'won', 'lost', 'win_rate', 'loss_rate', 'expected_revenue', 'average_deal')]),
    ...sub('Pipeline and expected revenue', [...by('opportunities_by_stage', 'Opportunities by stage', 'Number of opportunities', 'status_text'),
      ...sums('pipe', 'Open pipeline by stage', 'Amounts of open deals, not weighted.', 'opportunities', () => money('opportunities', open), 'status_text', i => S.opportunities.c.status_text[i]),
      ...(S.opportunities.c.amount && S.opportunities.c.probability ? [...new Set(S.opportunities.c.amount_cur.filter(Boolean))].sort().map(cur => ({id: 'sc:' + cur, t: `Open deals: size and probability (${cur})`, s: 'opportunities', node: () => {
      const c = S.opportunities.c, r = money('opportunities', open).filter(i => c.amount[i] != null && c.probability[i] != null && c.amount_cur[i] === cur), tt = `Open deals: size and probability (${cur})`; return r.length > 2 && new Set(r.map(i => c.probability[i])).size > 1 ? plot({type: 'scatter', title: tt, subtitle: 'Each dot is a deal. Large deals with a low probability need attention.', x: r.map(i => 100 * c.probability[i]), y: r.map(i => c.amount[i]), xlabel: 'Probability', ylabel: `Amount (${cur})`, xunit: '%', unit: '', pick: n => record('opportunities', S.opportunities.key[r[n]])}) : plot(null, {title: tt, empty: 'There are too few open deals with different probabilities to compare.'}); }})) : [])]),
    ...sub('Won and lost deals', [...(S.opportunities.c.status ? [{id: 'wonlost', t: 'Won and lost', s: 'opportunities', node: () => donut('Won and lost', 'Closed deals', 'opportunities', 'status', C.tally(scope.rows.opportunities.filter(i => ['won', 'lost'].includes(S.opportunities.c.status[i])), i => S.opportunities.c.status[i]), {center: 'closed', name: first})}] : []),
      ...(S.opportunities.c.reason ? [{id: 'reasons', t: 'Reasons for lost deals', s: 'opportunities', node: () => bars('Reasons for lost deals', 'As written in the CRM', 'opportunities', 'reason', C.tally(scope.rows.opportunities.filter(i => S.opportunities.c.status?.[i] === 'lost'), i => S.opportunities.c.reason[i]))}] : [])]),
    ...sub('Deal performance', [...rateBy('win_rate', 'opportunities', 'source', 'Win rate by lead source', 'Closed deals in brackets.'),
      ...rateBy('win_rate', 'opportunities', 'owner', 'Win rate by employee', 'Closed deals in brackets.')]),
    ...sub('Overdue deals', [...lists('stale', 'Open deals past their closing date', `Expected before ${D.date}`, 'opportunities', i => open(i) && due(S.opportunities.c.close?.[i]), ['_key', 'name', 'status_text', 'amount', 'owner', 'close'])])] : null],
  customers: ['Customer Analytics', () => S.customers ? [
    ...sub('Key figures', [...tiles('', 'total_customers', 'new_customers', 'customer_growth', 'retention', 'acquisition')]),
    ...sub('Growth and forecast', [...trend('new_customers', 'Customer growth', 'New customers by start date.'),
      ...forecasts(['customers'])]),
    ...sub('Segments', [...by('customers_by_type', 'Customers by type', 'Share of customers', 'type', 'donut'),
      ...by('customers_by_age', 'Customers by age', 'Number of customers', 'age'),
      ...by('customers_by_industry', 'Customers by industry', 'Number of customers', 'industry')]),
    ...sub('Retention and behaviour', [...by('customers_by_status', 'Active, idle and lost customers', D.options.idle_days ? `Idle after ${D.options.idle_days} days, lost after ${D.options.lost_days} days` : 'From the status column'),
      ...(C.linked('activities', 'customer') ? [{id: 'cact', t: 'Customer activity', s: 'customers', node: () => { const n = new Map(), k = S.activities.c.customer_key; for (const i of scope.rows.activities) if (k[i]) n.set(k[i], (n.get(k[i]) || 0) + 1); const who = scope.rows.customers, g = who.map(i => [i, n.get(S.customers.key[i]) || 0]).sort((a, b) => b[1] - a[1]).slice(0, 10), z = who.filter(i => !n.get(S.customers.key[i])).length; return plot({type: 'bar', title: 'Customer activity', subtitle: `Activities per customer, the 10 most active. ${n0(z)} of ${n0(who.length)} have none.`, labels: g.map(x => S.customers.c.name?.[x[0]] ?? S.customers.key[x[0]]), values: g.map(x => x[1]), unit: '', pick: i => record('customers', S.customers.key[g[i][0]])}); }}] : [])]),
    ...sub('Subscriptions', [...tiles('', 'price_by_plan'),
      ...by('subscriptions_by_plan', 'Subscriptions by plan', 'Number of subscriptions', 'plan'),
      ...by('subscriptions_by_status', 'Subscription status', 'Share of subscriptions', 'status_text', 'donut'),
      ...(S.subscriptions?.c.end ? lists('renew', 'Subscriptions ending soon', 'Within 30 days', 'subscriptions', i => soon(S.subscriptions.c.end[i], 30) && S.subscriptions.c.status?.[i] !== 'ended', ['_key', 'customer', 'plan', 'status_text', 'amount', 'end']) : [])]),
    ...sub('Support', [...tiles('', 'resolution_time', 'satisfaction'),
      ...trend('support', 'Support requests over time', 'New requests by opening date.'),
      ...(S.support?.c.status_text ? [{id: 'support', t: 'Support requests by status', s: 'support', node: () => donut('Support requests by status', 'Share of requests', 'support', 'status_text', C.tally(scope.rows.support, i => S.support.c.status_text[i]))}] : []),
      ...(S.support?.c.type ? [{id: 'suptype', t: 'Support requests by type', s: 'support', node: () => bars('Support requests by type', 'Number of requests', 'support', 'type', C.tally(scope.rows.support, i => S.support.c.type[i]))}] : [])])] : null],
  activities: ['Activities Analytics', () => S.activities || S.usage ? [
    ...sub('Key figures', [...(S.activities ? [...tiles('', 'total_activities', 'completed', 'pending', 'overdue', 'follow_up_rate', 'activity_time')] : [])]),
    ...sub('Status and trends', [...(S.activities ? [...(S.activities.c.status_text ? [{id: 'astat', t: 'Activities by status', s: 'activities', node: () => donut('Activities by status', 'Share of activities', 'activities', 'status_text', C.tally(scope.rows.activities, i => S.activities.c.status_text[i]))}] : []), ...trend('activities_done', 'Completed activities', 'By completion date.'), ...(S.activities.c.type && S.activities.date ? [{id: 'heat', t: 'When activities happen', s: 'activities', node: () => { const d = S.activities.c[S.activities.date], ty = S.activities.c.type, days = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'], g = C.tally(scope.rows.activities, i => ty[i]).slice(0, 7).map(x => x.label), M = days.map(() => g.map(() => 0)); for (const i of scope.rows.activities) if (d[i] != null) { const c = g.indexOf(C.label(ty[i])); if (c >= 0) M[(new Date(d[i]).getUTCDay() + 6) % 7][c]++; } return g.length ? plot({type: 'matrix', title: 'When activities happen', subtitle: `Number of activities by weekday (${S.activities.fields.find(x => x.f === S.activities.date).label}) and type`, rows: days, cols: g, matrix: M, unit: ''}) : plot(null, {title: 'When activities happen'}); }}] : [])] : [])]),
    ...sub('Follow-ups and reminders', [...(S.activities ? [...(S.activities.c.due ? [...lists('over', 'Overdue reminders', `Pending and due before ${D.date}`, 'activities', i => S.activities.c.status?.[i] === 'pending' && due(S.activities.c.due[i]), ['_key', 'type', 'name', 'status_text', 'owner', 'priority', 'due']), ...lists('next', 'Upcoming reminders', 'Pending and due within 14 days', 'activities', i => S.activities.c.status?.[i] === 'pending' && soon(S.activities.c.due[i], 14), ['_key', 'type', 'name', 'status_text', 'owner', 'priority', 'due'])] : [])] : [])]),
    ...sub('Employee performance', [...rateBy('follow_up_rate', 'activities', 'owner', 'Follow-up completion by employee', 'Activities due by the report date in brackets.'),
      ...people()]),
    ...sub('Use of features', [...by('usage_by_feature', 'Use of features', 'Log entries per feature', 'feature'),
      ...tiles('', 'time_by_feature')])] : null],
  sales: ['Sales Analytics', () => S.sales || S.quotations ? [
    ...sub('Key figures', [...tiles('', 'total_sales', 'actual_revenue', 'average_sale', 'sales_growth')]),
    ...sub('Revenue trends and forecast', [...trend('revenue', 'Actual revenue', 'Confirmed sales by order date.'),
      ...trend('sales', 'Confirmed sales', 'Number of sales by order date.'),
      ...forecasts(['sales'])]),
    ...sub('Products and customers', [...(S.sales?.c.product ? sums('prod', 'Revenue by product', 'Confirmed sales. A sale with several products counts as its own group.', 'sales', () => money('sales', yes), 'product', i => S.sales.c.product[i]) : []),
      ...(C.linked('sales', 'customer') ? sums('cust', 'Revenue by customer', 'Confirmed sales.', 'sales', () => money('sales', yes), 'customer_key', i => S.sales.c.customer_key[i]) : [])]),
    ...sub('Quotations', [...tiles('', 'total_quotations', 'accepted', 'rejected', 'acceptance_rate'),
      ...(S.quotations?.c.status_text ? [{id: 'qstat', t: 'Quotations by status', s: 'quotations', node: () => donut('Quotations by status', 'Share of quotations', 'quotations', 'status_text', C.tally(scope.rows.quotations, i => S.quotations.c.status_text[i]))}] : []),
      ...trend('quotations', 'Quotations over time', 'Number of quotations by creation date.'),
      ...rateBy('acceptance_rate', 'quotations', 'owner', 'Quotation acceptance by employee', 'Decided quotations in brackets.'),
      ...(S.quotations?.c.valid_until ? lists('exp', 'Pending quotations past their date', `Valid until before ${D.date}`, 'quotations', i => S.quotations.c.status?.[i] === 'pending' && due(S.quotations.c.valid_until[i]), ['_key', 'customer', 'status_text', 'amount', 'valid_until']) : [])])] : null],
  rankings: ['Statistics & Rankings', rankPage, rankHead],
  insights: ['AI Insights', null], records: ['Records', null], compare: ['Compare', null], builder: ['Report builder', null], quality: ['Data quality', null], history: ['History', null]};
const COVERS = {leads: ['leads'], opportunities: ['opportunities'], customers: ['customers', 'subscriptions', 'support'], activities: ['activities', 'usage'], sales: ['sales', 'quotations']};
const about = p => D.insights.filter(x => (!COVERS[p] || COVERS[p].includes(x.section)) && (!st.f.sec || x.section === st.f.sec));      // the insights of a page
const MISSING = {leads: 'leads', opportunities: 'opportunities or deals', customers: 'customers', activities: 'activities or a user log', sales: 'quotations or sales', rankings: D.rankings ? 'figures that can be ranked' : 'rankings yet, because they were analysed by an earlier version (run the crm step again)'};
function widgets(p) {
  const list = PAGES[p][1]?.(); if (!list) return null; const l = layout(), order = l.order[p] || [], place = w => { const i = order.indexOf(w.id); return i < 0 ? 1e6 : i; };
  const parts = [...new Set(list.map(w => w.g))], part = w => parts.indexOf(w.g);
  return list.map((w, n) => ({...w, n})).sort((a, b) => part(a) - part(b) || place(a) - place(b) || a.n - b.n);
}
function jumps(names) {                             // buttons, because the page address already holds the filters
  const to = n => { const e = [...document.querySelectorAll('.grp,.part')].find(h => h.textContent === n) || [...document.querySelectorAll('#view .card>h3')].find(h => h.textContent === n), bar = document.getElementById('filters'); if (!e) return; e.tabIndex = -1; e.focus({preventScroll: true}); scrollTo(0, scrollY + e.getBoundingClientRect().top - (getComputedStyle(bar).position === 'sticky' ? bar.offsetHeight : 0) - 12); };
  return $('nav', {class: 'jumps no-print', 'aria-label': 'On this page'}, T('span', 'On this page:', 'sub'), names.map(n => $('button', {class: 'plain', onclick: () => to(n)}, n)));
}
function board(p) {
  const all = widgets(p); if (!all) return [T('p', `These data hold no ${MISSING[p]}, so there is nothing to show here.`, 'note')];
  const l = layout(), hid = w => l.hide.includes(`${p}/${w.id}`), shown = all.filter(w => !hid(w) && (!st.f.sec || !w.s || w.s === st.f.sec)), ids = all.map(w => w.id), out = []; let group = null, kind = '', box = null;
  const move = (w, d) => touch(l => { const o = [...ids], vis = shown.filter(x => x.g === w.g && (x.size === 'tile') === (w.size === 'tile')).map(x => x.id), to = vis[vis.indexOf(w.id) + d]; if (!to) return; const a = o.indexOf(w.id); o.splice(a, 1); o.splice(o.indexOf(to) + (d > 0 ? 1 : 0), 0, w.id); l.order[p] = o; });
  const tools = w => edit ? $('div', {class: 'edit no-print'}, $('button', {class: 'plain', 'aria-label': `Move ${w.t} earlier`, onclick: () => move(w, -1)}, '◀'), $('button', {class: 'plain', 'aria-label': `Move ${w.t} later`, onclick: () => move(w, 1)}, '▶'), $('button', {class: 'plain', 'aria-label': `Hide ${w.t}`, onclick: () => touch(l => l.hide.push(`${p}/${w.id}`))}, 'Hide')) : null;
  for (const w of shown) {
    if (w.g && box?.dataset.g !== w.g) { out.push(box = $('section', {'data-g': w.g}, T('h3', w.g, 'grp'))); kind = ''; }
    const k = w.size === 'tile' ? 'tiles' : 'cards'; if (k !== kind) { (box || {append: x => out.push(x)}).append(group = $('div', {class: k, style: k === 'cards' ? 'margin:14px 0' : null})); kind = k; }
    try { if (w.many) w.many().forEach((t, n) => group.append($('div', {class: 'w'}, n ? null : tools(w), t))); else group.append($('div', {class: 'w' + (w.size === 'wide' ? ' wide' : ''), 'data-w': w.id}, tools(w), w.node())); }
    catch (e) { console.error(e); FAILED.push(`${w.t}: ${e.message}`); group.append($('div', {class: 'w'}, $('div', {class: 'card'}, T('h3', w.t), T('p', 'This card could not be drawn.', 'sub')))); }
  }
  const top = PAGES[p][2]?.(); if (top) out.unshift(top);
  const stops = [...new Set(shown.map(w => w.g || w.t))]; if (stops.length > 1) out.unshift(jumps(stops));
  if (COVERS[p] && about(p).length) out.unshift($('p', {class: 'no-print', style: 'margin:0 0 6px'}, $('a', {href: link({p: 'insights', f: st.f, of: p}), onclick: () => { kind = ''; }}, `${plural(about(p).length, 'AI insight')} for this page`), $('span', {class: 'sub'}, `: ${Object.keys(KINDS).filter(k => about(p).some(x => x.kind === k)).map(k => `${KINDS[k].toLowerCase()} (${about(p).filter(x => x.kind === k).length})`).join(', ')}`)));
  if (edit) out.unshift(customize(p, all.filter(hid)));
  if (!shown.length) out.push(T('p', st.f.sec ? `Nothing on this page belongs to ${title(st.f.sec)}. Reset the section filter to see it.` : 'Every card on this page is hidden. Choose Customize to show them again.', 'note'));
  return out;
}
const FAILED = [];
function customize(p, hidden) {
  const names = Object.keys(store.v.layouts), blank = () => ({hide: [], order: {}});
  return $('div', {class: 'card no-print'}, T('h3', 'Customize this dashboard'), T('p', store.v.current ? `Changes are saved in the layout "${store.v.current}".` : 'Changes are lost when you close the page, unless you save them as a layout.', 'sub'),
    $('div', {class: 'bar'}, $('button', {onclick: () => { const n = prompt('Name of the new layout')?.trim(); if (!n) return; if (Object.hasOwn(store.v.layouts, n) && !confirm(`Replace the layout "${n}"?`)) return; store.v.layouts[n] = structuredClone(layout()); store.v.current = n; draft = null; keep(); render(); say(`Layout "${n}" saved`); }}, 'Save as a layout'),
      $('button', {onclick: () => touch(l => { l.hide = l.hide.filter(x => !x.startsWith(p + '/')); delete l.order[p]; })}, 'Reset this page'), store.v.current ? $('button', {onclick: () => { if (confirm(`Delete the layout "${store.v.current}"?`)) { delete store.v.layouts[store.v.current]; store.v.current = ''; draft = blank(); keep(); render(); } }}, 'Delete this layout') : null,
      $('button', {onclick: () => save(new Blob([JSON.stringify({kind: KEY, ...store.v}, null, 1)], {type: 'application/json'}), 'crm-dashboard-backup.json')}, 'Download backup'), $('label', {}, 'Load backup', $('input', {type: 'file', accept: '.json', onchange: async e => { try { const v = JSON.parse(await e.target.files[0].text()); if (v.kind !== KEY) throw 0; const t = tidy(v); store.v = {layouts: {...store.v.layouts, ...t.layouts}, reports: {...store.v.reports, ...t.reports}, current: t.current in t.layouts ? t.current : store.v.current}; keep(); render(); say('Backup loaded'); } catch (x) { say('This is not a backup of a CRM dashboard'); } }}))),
    store.ok ? null : T('p', 'This browser does not allow the page to save. Use Download backup before you close it.', 'note'),
    hidden.length ? $('div', {class: 'bar', style: 'margin-top:10px'}, T('span', 'Hidden:', 'sub'), hidden.map(w => $('button', {onclick: () => touch(l => { l.hide = l.hide.filter(x => x !== `${p}/${w.id}`); })}, `Show ${w.t}`))) : null);
}

// ---- records
function members() {                                // which records the open view stands for: [section, rows, heading, explanation]
  const d = st.d || {}, ok = s => S[s] ? s : Object.keys(S)[0];
  const within = (s, eq) => scope.rows[s].filter(i => Object.entries(eq).every(([f, v]) => v.map(String).includes(C.label(S[s].c[f]?.[i]))));
  if (d.k) { const m = D.meta.find(x => x.id === d.k); if (m && S[m.section]) { let sc = scope; if (d.a) { const [a, v] = d.a; sc = {...scope, rows: {...scope.rows, [m.section]: scope.rows[m.section].filter(i => S[m.section].a[a]?.[i].includes(v))}}; } const k = C.kpi(d.k, sc).find(x => (x.currency ?? null) === (d.c ?? null) && (x.group ?? null) === (d.g ?? null)) || C.kpi(d.k, sc)[0], g = d.gl && k.groups?.find(x => x.label === d.gl);
    return [m.section, g ? g.recs : k.recs, `${kname(k)}${d.gl ? `: ${d.gl}` : ''}${d.a ? ` for ${d.a[1]}` : ''}`, `${kv(k)}. ${k.formula}. ${k.value == null ? k.reason + '.' : ''}${k.numerator != null && k.unit === '%' && k.good ? ` ${n0(k.numerator)} of these ${n0(k.denominator)} records succeeded.` : ''}${k.left_out ? ` ${plural(k.left_out, 'record')} left out, because a needed value is ${MISSED}.` : ''} Period: ${k.period}.`]; } }
  if (d.i) { const x = D.insights.find(y => y.id === d.i); if (x && S[x.section]) { const set = new Set(scope.rows[x.section]); return [x.section, x.records.map(k => S[x.section].at.get(k)).filter(i => set.has(i)), x.title, `${x.text}${filterText() ? ' The active filters limit the records below.' : ''}`]; } }
  if (d.m) { const s = C.series(d.m, scope, st.f), n = s?.periods.indexOf(d.at); if (s && n >= 0) return [s.section, s.recs[n], `${s.name}: ${d.at}`, `${s.values[n] == null ? MISSED : full(s.values[n])}. Records in this period.`]; }
  if (d.rk || d.rp) {                                // a place in a ranking of groups or of periods
    const [key, by, at] = d.rk || d.rp, m = K.measures.find(x => x.key === key), p = d.rp && m && K.spans(m.section, by, st.f).find(x => x.label === at);
    const x = m && (d.rk ? (r => [...r.list, ...r.none].find(y => y.label === at))(K.rank(m, by, scope)) : p && K.overTime(m, [p], scope)[0]);
    if (m) return [m.section, x?.recs || [], `${mname(m)} for ${d.rk ? gname(by, at) : at}`, `${mval(m, x?.value ?? null)}. ${m.formula}. These are the records behind it.`];
  }
  if (d.fn != null && S.leads) { const k = C.linked('opportunities', 'lead'), o = S.opportunities?.c.status, t = d.fn === 0 ? null : new Set((k || []).filter((x, i) => x && (d.fn === 1 || o?.[i] === 'won'))); return ['leads', scope.rows.leads.filter(i => !t || t.has(S.leads.key[i])), ['Leads', 'Leads with an opportunity', 'Leads with a won deal'][d.fn], '']; }
  if (d.q != null) { const x = D.quality.problems[d.q]; if (x && S[x.section]) return [x.section, x.ids.map(k => S[x.section].at.get(k)).filter(i => i != null), `${title(x.section)}: ${x.check}`, x.affects.length ? `Affects ${x.affects.join(', ')}.` : '']; }
  const s = ok(d.s || st.f.sec), eq = d.eq || {}; return [s, within(s, eq), title(s) + (Object.keys(eq).length ? `: ${Object.values(eq).flat().join(', ')}` : ''), ''];
}
function records() {
  if (st.r) return detail(...st.r);
  const [s, all, head, why] = members(), box = $('div', {}), chosen = new Set(colsOf(s).slice(0, 9).map(c => c.f)); let q = '';
  const cs = () => colsOf(s).filter(c => chosen.has(c.f)), hit = () => { const t = q.trim().toLowerCase(); return t ? all.filter(i => colsOf(s).some(c => String(cell(s, c.f, i)).toLowerCase().includes(t))) : all; }, n = $('p', {class: 'sub'});
  const show = () => { const r = hit(); n.textContent = `${plural(r.length, 'record')}. Select a row to open it.`; box.replaceChildren(r.length ? recTable(s, r, {cols: cs()}) : T('p', 'No records match.', 'note')); };
  show();
  return [st.d ? $('p', {class: 'no-print'}, $('button', {onclick: () => history.back()}, '← Back')) : null, T('h3', head), why ? T('p', why) : null,
    $('div', {class: 'bar no-print'}, $('label', {}, 'Section', $('select', {onchange: e => go({p: 'records', d: {s: e.target.value}})}, Object.keys(S).map(x => $('option', {value: x, selected: x === s}, title(x))))), $('label', {}, 'Search', $('input', {type: 'search', oninput: e => { q = e.target.value; show(); }})),
      $('details', {class: 'pick'}, $('summary', {}, 'Columns'), $('div', {}, colsOf(s).map(c => $('label', {}, $('input', {type: 'checkbox', checked: chosen.has(c.f), onchange: e => { e.target.checked ? chosen.add(c.f) : chosen.delete(c.f); show(); }}), c.label)))), $('button', {onclick: () => csv(sheet(s, hit(), cs()), head)}, 'CSV'), $('button', {onclick: () => xlsx([[head, sheet(s, hit(), cs())]], head)}, 'Excel')),
    S[s].hidden.length ? T('p', `Not included in this file: ${S[s].hidden.join(', ')}.`, 'note2') : null, n, box];
}
function detail(s, k) {
  const i = S[s]?.at.get(k); if (i == null) return [T('p', 'This record is not in the data.', 'note')];
  const name = S[s].c.name?.[i], back = Object.entries(S).flatMap(([t, x]) => Object.entries(x.refs).filter(([, to]) => to === s).map(([ref]) => [t, x.c[ref + '_key'] ? x.all.filter(j => x.c[ref + '_key'][j] === k) : []])).filter(x => x[1].length);
  const refs = Object.entries(S[s].refs).map(([r, to]) => [r, to, S[s].c[r + '_key']?.[i]]).filter(x => x[2]);
  return [$('p', {class: 'no-print'}, $('button', {onclick: () => history.back()}, '← Back')), $('div', {class: 'card'}, T('h3', `${first(S[s].one)} ${k}${name ? `: ${name}` : ''}`), T('p', `From ${D.sections[s].from.d[D.sections[s].from.i[i]]}. Values are shown as in the source.`, 'sub'), $('dl', {}, S[s].fields.flatMap(x => { const v = cell(s, x.f, i); return [T('dt', x.label), $('dd', {dir: 'auto', class: v === MISSED ? 'miss' : null}, v)]; })), S[s].hidden.length ? T('p', `Not included in this file: ${S[s].hidden.join(', ')}.`, 'note2') : null),
    refs.length ? $('div', {class: 'card'}, T('h3', 'Belongs to'), refs.map(([, to, v]) => $('p', {}, `${first(S[to].one)}: `, $('a', {href: link({p: 'records', f: st.f, r: [to, v]})}, v + (S[to].c.name?.[S[to].at.get(v)] ? `, ${S[to].c.name[S[to].at.get(v)]}` : ''))))) : null,
    back.map(([t, r]) => $('div', {class: 'card'}, T('h3', `${title(t)} (${n0(r.length)})`), recTable(t, r, {per: 10}))), !refs.length && !back.length ? T('p', 'No linked records were found.', 'sub') : T('p', 'Linked records are shown in full. Filters do not hide them.', 'note2')];
}

// ---- insights, compare, builder, quality, history
let kind = '';
function insights() {
  const of = COVERS[st.of] ? st.of : '', w = of ? null : D.written, own = of ? about(of) : D.insights, r = about(of).filter(x => !kind || x.kind === kind), have = Object.keys(KINDS).filter(k => own.some(x => x.kind === k)), miss = [['diagnostic', 'causes'], ['predictive', 'predictions'], ['prescriptive', 'recommendations']].filter(([g]) => !D.goals.includes(g)).map(x => x[1]);
  return [T('p', 'Interpretation of the analyses, from all records. Filters do not change it, except the section. Each point shows its evidence and how certain it is.', 'sub'),
    of ? $('p', {class: 'no-print'}, `Only insights for ${PAGES[of][0]}. `, $('a', {href: link({p: 'insights', f: st.f})}, 'Show all insights')) : null,
    w ? $('div', {class: 'card'}, T('p', w.headline, 'headline'), T('p', w.summary), (w.insights || []).map(x => $('div', {class: 'insight'}, T('h3', x.title), T('p', x.text), x.so_what ? T('p', `What it means: ${x.so_what}`) : null, T('p', `Evidence: ${(x.finding_ids || []).join(', ')}${x.confidence ? `. Confidence: ${x.confidence}` : ''}`, 'sub'))), w.recommendations?.length ? $('div', {}, T('h3', 'Recommendations'), $('ol', {class: 'recs'}, w.recommendations.map(x => $('li', {}, T('b', x.action), x.why ? T('p', x.why) : null)))) : null) : null,
    $('div', {class: 'bar no-print'}, $('button', {class: kind ? '' : 'on', onclick: () => { kind = ''; render(); }}, `All (${own.length})`), have.map(k => $('button', {class: kind === k ? 'on' : '', onclick: () => { kind = k; render(); }}, `${KINDS[k]} (${own.filter(x => x.kind === k).length})`))),
    ...Object.keys(KINDS).filter(k => r.some(x => x.kind === k)).map(k => $('div', {class: 'card'}, T('h3', KINDS[k]), r.filter(x => x.kind === k).map(x => insight(x)))), r.length ? null : T('p', 'No insight stands out here.', 'note'),
    miss.length ? T('p', `Not analysed in this run: ${miss.join(', ')}.`, 'note2') : null, D.no_forecast.length ? $('div', {class: 'note'}, list(D.no_forecast)) : null, $('div', {class: 'cards'}, forecasts(of ? COVERS[of] : Object.keys(S)).filter(f => !st.f.sec || f.s === st.f.sec).map(f => $('div', {class: 'w'}, f.node())))];
}
const SHOW = ['total_leads', 'lead_conversion', 'qualification_rate', 'total_opportunities', 'won', 'win_rate', 'average_deal', 'expected_revenue', 'total_customers', 'completed', 'overdue', 'follow_up_rate', 'total_quotations', 'acceptance_rate', 'total_sales', 'actual_revenue', 'average_sale'];
let cmp = null;
function compare() {
  const ways = [...Object.entries(D.attrs).filter(([a]) => ['owner', 'source', 'product', 'plan', 'customer_type'].includes(a)), ['month', 'This month and last month'], ['year', 'This year and last year']], by = cmp && ways.some(w => w[0] === cmp.by) ? cmp.by : ways[0][0]; cmp = {by, names: [], ...(cmp?.by === by ? cmp : {})};
  let parts; const y = +D.date.slice(0, 4), md = D.date.slice(4);
  if (by === 'month') { const e = new Date(C.NOW + DAY), a = k => new Date(Date.UTC(e.getUTCFullYear(), e.getUTCMonth() + k, 1)), t = d => d.toISOString().slice(0, 10); parts = [-2, -1].map(k => [t(a(k)).slice(0, 7), C.scope({...st.f, from: t(a(k)), to: t(new Date(a(k + 1) - DAY))})]); }
  else if (by === 'year') parts = [y - 1, y].map(v => [`${v} to ${md.slice(1)}`, C.scope({...st.f, from: `${v}-01-01`, to: v + (md === '-02-29' && v < y ? '-02-28' : md)})]);
  else { const n = {}; for (const x of Object.values(S)) for (const v of x.a[by] || []) for (const k of v) n[k] = (n[k] || 0) + 1; const all = Object.keys(n).sort((a, b) => n[b] - n[a]); cmp.all = all; if (!cmp.names.length) cmp.names = all.filter(v => v !== MISSED).slice(0, 2); parts = cmp.names.map(v => [v, C.scope({...st.f, [by]: [v]})]); }
  const secs = s => by === 'month' || by === 'year' || (S[s].a[by] && (by !== 'plan' || ['customers', 'sales', 'subscriptions', 'support'].includes(s)) && (by !== 'product' || ['quotations', 'sales'].includes(s))), rows = [], unfair = [];
  for (const id of SHOW) { const m = D.meta.find(x => x.id === id); if (!S[m.section] || !secs(m.section) || (st.f.sec && m.section !== st.f.sec)) continue; const got = parts.map(p => C.kpi(id, p[1])); if (S[m.section].a[by] && C.known(m.section, by) < ENOUGH && got.flat().some(k => k.unit === '%')) { unfair.push(`${m.name} is not compared: the group is known for only ${(100 * C.known(m.section, by)).toFixed(0)}% of ${title(m.section).toLowerCase()}, so the rates would mislead.`); continue; } const curs = [...new Set(got.flat().filter(k => k.value != null).map(k => k.currency ?? ''))].sort(); for (const c of curs) { const ks = got.map(g => g.find(k => (k.currency ?? '') === c)); rows.push({name: m.name + (c ? ` (${c})` : ''), ks}); } }
  const two = parts.length === 2, diff = r => { const [a, b] = r.ks; if (a?.value == null || b?.value == null) return '-'; const d = b.value - a.value, s = d > 0 ? '+' : ''; return a.unit === '%' ? `${s}${d.toFixed(1)} points` : `${s}${full(d)}${a.value ? ` (${s}${(100 * d / Math.abs(a.value)).toFixed(0)}%)` : ''}`; };
  const head = ['', ...parts.map(p => p[0]), ...(two ? ['Difference'] : [])], body = rows.map(r => [r.name, ...r.ks.map(k => k?.value == null ? 'Not calculable' : kv({...k, currency: null}) + (k.note ? ' *' : '')), ...(two ? [diff(r)] : [])]), pick = rows.find(r => r.name === cmp.show) || rows.find(r => r.ks[0]?.unit === '%') || rows[0];
  return [T('p', 'Choose what to compare. All other active filters stay in force.', 'sub'), $('div', {class: 'bar'}, $('label', {}, 'Compare', $('select', {onchange: e => { cmp = {by: e.target.value, names: []}; render(); }}, ways.map(([k, t]) => $('option', {value: k, selected: k === by}, t)))), cmp.all && by !== 'month' && by !== 'year' ? picker('Choose groups', cmp.all, cmp.names, v => { cmp.names = v; render(); }) : null),
    parts.length < 2 ? T('p', 'Choose at least two groups.', 'note') : !rows.length ? T('p', 'No figure can be calculated for these groups.', 'note') : [$('div', {class: 'card'}, T('h3', `${by === 'month' || by === 'year' ? ways.find(w => w[0] === by)[1] : attr(by)}: ${parts.map(p => p[0]).join(' and ')}`), table(head, body), T('p', `* rests on fewer than ${FEW} records, so a difference may be chance. ${by === 'month' || by === 'year' ? 'Each section is counted by its own main date. Newer leads and deals have had less time to convert or close.' : 'A record linked to several groups counts in each of them.'} A difference does not show its cause.`, 'sub'), unfair.length ? list(unfair) : null, $('div', {class: 'tools'}, $('button', {class: 'plain', onclick: () => csv([head, ...body], 'Comparison')}, 'CSV'), $('button', {class: 'plain', onclick: () => xlsx([['Comparison', [head, ...body.map(r => r.map(num))]]], 'Comparison')}, 'Excel'))),
      $('div', {class: 'bar', style: 'margin:14px 0 8px'}, $('label', {}, 'Chart', $('select', {onchange: e => { cmp.show = e.target.value; render(); }}, rows.map(r => $('option', {selected: r === pick}, r.name))))), plot({type: 'bar', title: pick.name, subtitle: 'Groups without a value are left out', labels: parts.map(p => p[0]).filter((_, i) => pick.ks[i]?.value != null), values: pick.ks.filter(k => k?.value != null).map(k => k.value), unit: pick.ks.find(k => k?.unit)?.unit || ''})]];
}
let R = null;
const OPS = {is: 'is', not: 'is not', has: 'contains', min: 'is at least', max: 'is at most', miss: `is ${MISSED}`, full: `is not ${MISSED}`};
const blank = s => ({s, cols: colsOf(s).slice(0, 7).map(c => c.f), kpis: D.meta.filter(m => m.section === s).slice(0, 3).map(m => m.id), chart: 'bar', by: S[s].c.status_text ? 'status_text' : S[s].fields.find(x => x.kind === 'text')?.f || '', of: 'count', where: []});
const valid = r => r && S[r.s] ? {...blank(r.s), ...r, cols: r.cols.filter(f => f === '_key' || S[r.s].c[f]), kpis: r.kpis.filter(k => D.meta.some(m => m.id === k)), by: S[r.s].c[r.by] ? r.by : '', where: (r.where || []).filter(w => S[r.s].c[w.f])} : null;
function test(s, w, i) { const v = S[s].c[w.f][i], k = S[s].fields.find(x => x.f === w.f)?.kind; if (w.op === 'miss') return v == null; if (w.op === 'full') return v != null; if (v == null) return false; if (w.v === '' || w.v == null) return true;
  if (w.op === 'min' || w.op === 'max') { const a = k === 'date' ? iso(v).slice(0, 10) : k === 'percent' ? 100 * v : v, b = k === 'date' ? w.v : +w.v; return w.op === 'min' ? a >= b : a <= b; } const t = (k === 'date' ? iso(v) : k === 'percent' ? full(100 * v) : String(v)).toLowerCase(), q = String(w.v).toLowerCase(); return w.op === 'has' ? t.includes(q) : (t === q) === (w.op === 'is'); }
function builder() {
  R ??= blank(st.f.sec || Object.keys(S)[0]); const s = R.s, x = S[s], names = Object.keys(store.v.reports), set = v => { Object.assign(R, v); render(); }, flip = (k, v, on) => set({[k]: on ? [...R[k], v] : R[k].filter(y => y !== v)});
  const ids = scope.rows[s].filter(i => R.where.every(w => test(s, w, i))), sc = {...scope, rows: {...scope.rows, [s]: ids}, wide: {...scope.wide, [s]: scope.wide[s].filter(i => R.where.every(w => test(s, w, i)))}}, all = R.kpis.flatMap(id => C.kpi(id, sc)), K = all.filter(k => !k.groups), G = all.filter(k => k.groups?.length), curs = x.c.amount_cur ? [...new Set(x.c.amount_cur.filter(Boolean))].sort() : [];
  const cs = colsOf(s).filter(c => R.cols.includes(c.f)), textual = x.fields.filter(y => ['text', 'status', 'id'].includes(y.kind) || y.kind === 'date'), field = y => y.f, label = (f, i) => x.fields.find(y => y.f === f)?.kind === 'date' ? x.c[f][i] == null ? null : iso(x.c[f][i]).slice(0, 7) : x.c[f][i];
  let chart = null; if (R.chart !== 'none' && R.by) { const cur = R.of.startsWith('sum:') ? R.of.slice(4) : '', m = new Map(); for (const i of ids) { if (cur && (x.c.amount[i] == null || x.c.amount_cur[i] !== cur)) continue; const k = C.label(label(R.by, i)); m.set(k, (m.get(k) || 0) + (cur ? x.c.amount[i] : 1)); }
    const date = x.fields.find(y => y.f === R.by).kind === 'date', g = [...m].filter(y => !date || y[0] !== MISSED).sort((a, b) => date ? a[0] < b[0] ? -1 : 1 : b[1] - a[1]), tt = `${cur ? `Amount (${cur})` : title(s)} by ${x.fields.find(y => y.f === R.by).label}`, more = date && m.has(MISSED) ? ` ${MISSED} date: ${full(m.get(MISSED))}.` : '';
    const at = date && R.chart === 'line' && g.length ? (() => { const o = [], M = new Map(g); for (let [a, b] = g[0][0].split('-').map(Number); ;) { const p = `${a}-${String(b).padStart(2, '0')}`; o.push([p, M.get(p) || 0]); if (p === g.at(-1)[0]) return o; if (++b > 12) { b = 1; a++; } } })() : g;
    chart = !g.length ? plot(null, {title: tt}) : R.chart === 'line' ? plot({type: 'line', area: true, title: tt, subtitle: (date ? 'Per month.' : 'Groups by size.') + more, x: at.map(y => y[0]), unit: '', series: [{name: tt, values: at.map(y => y[1])}]}) : R.chart === 'donut' ? (() => { const top = g.slice(0, 5), rest = g.slice(5); return plot({type: 'donut', title: tt, subtitle: more, labels: [...top.map(y => y[0]), ...(rest.length ? [`Other (${rest.length})`] : [])], values: [...top.map(y => y[1]), ...(rest.length ? [rest.reduce((a, y) => a + y[1], 0)] : [])], colors: COLORS, center: cur || 'records'}); })() : plot({type: 'bar', title: tt, subtitle: (g.length > 15 ? `The first 15 of ${g.length}.` : '') + more, labels: g.slice(0, 15).map(y => y[0]), values: g.slice(0, 15).map(y => y[1]), unit: ''}); }
  const ttl = R.name || `${title(s)} report`, kpiRows = [['KPI', 'Value (calculated)', 'Period', 'Formula', 'Left out', 'Comment'], ...K.map(k => [kname(k), kv(k), k.period, k.formula, k.left_out, k.reason || k.note || '-']), ...G.flatMap(k => k.groups.map(g => [`${k.name}: ${g.label}`, full(g.count), k.period, k.formula, k.left_out, k.note || '-']))];
  return [$('div', {class: 'build no-print'}, $('div', {class: 'bar'}, $('label', {}, 'Saved reports', $('select', {onchange: e => { const r = valid(store.v.reports[e.target.value]?.r); if (r) { R = {...structuredClone(r), name: e.target.value}; const f = store.v.reports[e.target.value].f || {}; if (JSON.stringify(f) === JSON.stringify(st.f)) render(); else setF(f); } else if (e.target.value) say('This report needs a section that these data do not have'); }}, $('option', {value: ''}, names.length ? 'Choose' : 'None yet'), names.map(n => $('option', {value: n, selected: n === R.name}, n)))),
      $('button', {onclick: () => { const n = prompt('Name of the report', R.name || '')?.trim(); if (!n) return; if (n !== R.name && Object.hasOwn(store.v.reports, n) && !confirm(`Replace the report "${n}"?`)) return; R.name = n; store.v.reports[n] = {r: structuredClone(R), f: st.f}; keep(); render(); say(`Report "${n}" saved`); }}, 'Save report'), R.name && store.v.reports[R.name] ? $('button', {onclick: () => { if (confirm(`Delete the report "${R.name}"?`)) { delete store.v.reports[R.name]; delete R.name; keep(); render(); } }}, 'Delete report') : null, $('button', {onclick: () => { R = blank(s); render(); }}, 'New report')),
      T('p', 'Dates and shared filters above also apply, and are saved with the report.', 'note2'),
      $('fieldset', {}, $('legend', {}, 'Section'), $('select', {'aria-label': 'Section', onchange: e => { R = blank(e.target.value); render(); }}, Object.keys(S).map(y => $('option', {value: y, selected: y === s}, title(y))))),
      $('fieldset', {}, $('legend', {}, 'Columns'), $('div', {class: 'checks'}, colsOf(s).map(c => $('label', {}, $('input', {type: 'checkbox', checked: R.cols.includes(c.f), onchange: e => flip('cols', c.f, e.target.checked)}), c.label)))),
      $('fieldset', {}, $('legend', {}, 'KPIs'), $('div', {class: 'checks'}, D.meta.filter(m => m.section === s).map(m => $('label', {title: m.formula}, $('input', {type: 'checkbox', checked: R.kpis.includes(m.id), onchange: e => flip('kpis', m.id, e.target.checked)}), m.name)))),
      $('fieldset', {}, $('legend', {}, 'Chart'), $('div', {class: 'bar'}, $('label', {}, 'Type', $('select', {onchange: e => set({chart: e.target.value})}, [['bar', 'Bar'], ['line', 'Line'], ['donut', 'Donut'], ['none', 'No chart']].map(([k, t]) => $('option', {value: k, selected: R.chart === k}, t)))), $('label', {}, 'Group by', $('select', {onchange: e => set({by: e.target.value})}, textual.map(y => $('option', {value: y.f, selected: R.by === y.f}, y.label)))), $('label', {}, 'Show', $('select', {onchange: e => set({of: e.target.value})}, $('option', {value: 'count'}, 'Number of records'), curs.map(c => $('option', {value: 'sum:' + c, selected: R.of === 'sum:' + c}, `Sum of amounts (${c})`)))))),
      $('fieldset', {}, $('legend', {}, 'More filters'), R.where.map((w, n) => { const k = x.fields.find(y => y.f === w.f)?.kind, ch = v => { R.where[n] = {...w, ...v}; render(); }; return $('div', {class: 'bar', style: 'margin-bottom:6px'}, $('select', {'aria-label': 'Column', onchange: e => ch({f: e.target.value})}, x.fields.map(y => $('option', {value: y.f, selected: y.f === w.f}, y.label))), $('select', {'aria-label': 'Condition', onchange: e => ch({op: e.target.value})}, Object.entries(OPS).filter(([o]) => !['min', 'max'].includes(o) || ['date', 'number', 'amount', 'percent'].includes(k)).map(([o, t]) => $('option', {value: o, selected: o === w.op}, t))), ['miss', 'full'].includes(w.op) ? null : $('input', {'aria-label': 'Value', type: k === 'date' ? 'date' : 'text', value: w.v || '', onchange: e => ch({v: e.target.value})}), $('button', {class: 'plain', onclick: () => { R.where.splice(n, 1); render(); }}, 'Remove')); }), $('button', {onclick: () => { R.where.push({f: x.fields[0].f, op: 'is', v: ''}); render(); }}, 'Add a filter'))),
    $('div', {class: 'card', id: 'preview'}, T('h3', ttl), T('p', `${filterText() || 'All records'}. ${plural(ids.length, 'record')}. Report date ${D.date}.`, 'sub'), $('div', {class: 'tools'}, $('button', {class: 'plain', onclick: () => print()}, 'PDF (print)'), $('button', {class: 'plain', onclick: () => csv(sheet(s, ids, cs), ttl)}, 'CSV'), $('button', {class: 'plain', onclick: () => xlsx([['KPIs', kpiRows], ['Records', sheet(s, ids, cs)]], ttl)}, 'Excel')),
      K.length ? $('div', {class: 'tiles'}, K.map(k => { const t = tile(k), d = $('div', {class: 'tile', title: k.formula}); d.append(...t.childNodes); return d; })) : null, G.length ? $('div', {class: 'cards', style: 'margin:14px 0'}, G.map(k => plot({type: 'bar', title: k.name, subtitle: 'Number of records', labels: k.groups.slice(0, 12).map(g => g.label), values: k.groups.slice(0, 12).map(g => g.count), unit: ''}))) : null, chart, ids.length && cs.length ? recTable(s, ids, {cols: cs}) : T('p', cs.length ? 'No records match.' : 'Choose at least one column.', 'note'))];
}
function quality() {
  const Q = D.quality; return [T('p', 'Problems in the source data. Nothing was changed in your files, and nothing was merged. This page always covers all records.', 'sub'), verdict(D.verdict, true),
    plot({type: 'bar', title: 'Completeness', subtitle: 'Filled values as a share of expected values. Values that cannot exist yet, such as the completion date of an open task, are not expected.', labels: Q.completeness.filter(x => x.share != null).map(x => title(x.section)), values: Q.completeness.filter(x => x.share != null).map(x => 100 * x.share), unit: '%', pick: i => drill({s: Q.completeness.filter(x => x.share != null)[i].section})}),
    $('div', {class: 'card'}, T('h3', `Problems (${Q.problems.length})`), T('p', 'Email and phone checks look at the form only.', 'sub'), Q.problems.length ? $('div', {class: 'scroll'}, $('table', {}, $('thead', {}, $('tr', {}, ['Section', 'Problem', 'Records', 'Share', 'Affected KPIs'].map(t => T('th', t)))), $('tbody', {}, Q.problems.map((x, n) => $('tr', {class: 'go', onclick: () => drill({q: n})}, td(title(x.section)), $('td', {}, $('a', {href: link({p: 'records', f: st.f, d: {q: n}})}, x.check)), td(n0(x.count)), td(`${(100 * x.share).toFixed(1)}%`), td(x.affects.join(', ') || '-')))))) : T('p', 'No problems were found.')),
    Q.possible_duplicates.length ? $('div', {class: 'card'}, T('h3', `Possible duplicates (${Q.possible_duplicates.length})`), T('p', 'For you to decide. Nothing was merged.', 'sub'), $('div', {class: 'scroll'}, $('table', {}, $('thead', {}, $('tr', {}, ['Section', 'Same', 'Records'].map(t => T('th', t)))), $('tbody', {}, Q.possible_duplicates.slice(0, 200).map(x => $('tr', {}, td(title(x.section)), td(x.same), $('td', {}, x.ids.slice(0, 8).flatMap((k, n) => [n ? ', ' : null, $('a', {href: link({p: 'records', f: st.f, r: [x.section, k]})}, k)]), x.ids.length > 8 ? ` and ${x.ids.length - 8} more` : null))))))) : null,
    Q.conflicts.length ? $('div', {class: 'card'}, T('h3', 'Rows with the same ID that disagree'), T('p', `The value is shown as ${MISSED}, because choosing one would be a guess.`, 'sub'), table(['Section', 'ID', 'Field'], Q.conflicts.slice(0, 200).map(x => [title(x.section), x.id, x.field]))) : null,
    D.links.length ? $('div', {class: 'card'}, T('h3', 'Links between sections'), table(['From', 'To', 'By', 'Matched', 'Unmatched', 'Unclear', MISSED, 'Used'], D.links.map(x => [title(x.from), title(x.to), x.by, x.matched, x.unmatched, x.ambiguous, x.empty, x.used ? 'Yes' : 'No']))) : null,
    $('div', {class: 'card'}, T('h3', 'Cleaning log'), D.cleaning.length ? table(['Dataset', 'Action', 'Values'], D.cleaning) : T('p', 'No values needed cleaning.'))];
}
let pickH = null;
function past() {
  const H = D.history, n = pickH ?? H.length - 1, h = H[n]; if (!H.length) return [T('p', 'No analysis has been saved yet.', 'note')];
  const key = k => [k.id, k.currency, k.group].join('|'), val = k => !k ? '-' : k.value == null ? 'Not calculable' : kv(k), few = H.slice(-6), names = [...new Map(few.flatMap(x => x.kpis.filter(k => k.group || !/_by_/.test(k.id)).map(k => [key(k), kname(k) + (k.currency && k.unit !== '%' ? ` (${k.currency})` : '')]))).entries()], nums = names.filter(([k]) => H.filter(x => x.kpis.find(y => key(y) === k)?.value != null).length > 1), show = nums.find(x => x[0] === past.k) || nums[0];
  return [T('p', H.length === 1 ? 'Only this analysis has been saved so far. Later analyses appear here beside it. Nothing is made up for the time before.' : `${H.length} saved analyses. Each shows its figures as they were then.`, 'sub'),
    show ? [$('div', {class: 'bar'}, $('label', {}, 'KPI', $('select', {onchange: e => { past.k = e.target.value; render(); }}, nums.map(([k, t]) => $('option', {value: k, selected: k === show[0]}, t))))), plot({type: 'line', title: `${show[1]} in each analysis`, subtitle: 'By report date', x: H.map(x => x.date), unit: H.at(-1).kpis.find(y => key(y) === show[0])?.unit || '', series: [{name: show[1], values: H.map(x => x.kpis.find(y => key(y) === show[0])?.value ?? null)}]})] : null,
    $('div', {class: 'card'}, T('h3', 'KPIs of the last analyses'), table(['KPI', ...few.map(x => x.date)], names.map(([k, t]) => [t, ...few.map(x => { const y = x.kpis.find(z => key(z) === k); return y ? val({...y, currency: y.unit === '%' ? null : y.currency}) : '-'; })]))),
    $('div', {class: 'card'}, T('h3', 'Open an earlier analysis'), $('select', {'aria-label': 'Analysis', onchange: e => { pickH = +e.target.value; render(); }}, H.map((x, i) => $('option', {value: i, selected: i === n}, `Report date ${x.date}, saved ${x.saved}`))), T('p', `Files: ${x_files(h)}`, 'sub'), h.insights.length ? h.insights.map(x => $('div', {class: 'insight'}, T('h3', x.title), T('p', x.text), T('p', x.status_text, 'sub'))) : T('p', 'No insight stood out.'))];
}
const x_files = h => (h.files || []).join(', ') || '-';
const TOOLS = {insights, records, compare, builder, quality, history: past};

// ---- the frame
const bad = C.verify(); document.body.dataset.check = bad.length ? bad.join('; ') : 'ok';
function render() {
  scope = C.scope(st.f); live.length = 0; const y = scrollY, act = document.activeElement?.getAttribute?.('aria-label'), opened = document.querySelector('.pick[open]>summary')?.textContent.replace(/ \(\d+\)$/, '');
  const names = Object.keys(PAGES), nav = $('div', {id: 'side'}, T('h1', D.title), T('p', `Report date ${D.date}`, 'sub'), $('nav', {'aria-label': 'Pages'}, names.flatMap(p => [p === 'records' ? [$('hr'), T('p', 'Tools', 'sub')] : null, $('a', {href: link({p, f: st.f}), 'aria-current': p === st.p ? 'page' : null}, PAGES[p][0])])));
  const usual = !['quality', 'history'].includes(st.p), can = !!PAGES[st.p][1], L = Object.keys(store.v.layouts);
  const view = $('div', {id: 'view'}, T('h2', PAGES[st.p][0]), T('p', [D.files, D.question].filter(Boolean).join(' · '), 'sub'),
    bad.length ? $('div', {class: 'warnbar'}, $('b', {}, 'Some figures differ from the report. '), `Use the report for these: ${bad.join(', ')}.`) : null, D.verdict.level !== 'ready' && st.p !== 'quality' ? $('p', {class: 'verdict v-' + D.verdict.level}, $('b', {}, `${D.verdict.level === 'revise' ? '✗' : '!'} ${D.verdict.label}. `), $('a', {href: link({p: 'quality', f: st.f})}, 'See why')) : null,
    can ? $('div', {class: 'bar no-print'}, $('button', {class: edit ? 'on' : '', 'aria-pressed': edit, onclick: () => { edit = !edit; render(); }}, edit ? 'Done' : 'Customize'), L.length ? $('label', {}, 'Layout', $('select', {onchange: e => { store.v.current = e.target.value; keep(); render(); }}, $('option', {value: ''}, 'Standard'), L.map(n => $('option', {value: n, selected: n === store.v.current}, n)))) : null, $('button', {onclick: () => print()}, 'PDF (print)'), $('button', {onclick: () => { const k = C.kpis(scope); xlsx([['KPIs', [['KPI', 'Section', 'Value (calculated)', 'Unit or currency', 'Period', 'Formula', 'Records', 'Left out', 'Comment'], ...k.map(x => [kname(x), title(x.section), x.value ?? 'Not calculable', x.currency || x.unit.trim() || '-', x.period, x.formula, x.recs.length, x.left_out, x.reason || x.note || '-'])]], ...Object.keys(S).map(s => [title(s), sheet(s, scope.rows[s])])], `${D.title} ${D.date}`); }}, 'Excel: all figures and records')) : null,
    usual ? filterBar() : null, ...(can ? board(st.p) : TOOLS[st.p]()).flat(3).filter(Boolean));
  app.replaceChildren(nav, view); live.forEach(f => f()); scrollTo(0, y);
  if (opened) for (const s of document.querySelectorAll('.pick>summary')) if (s.textContent.replace(/ \(\d+\)$/, '') === opened) s.parentNode.open = true;
  if (act) document.querySelector(`[aria-label="${CSS.escape(act)}"]`)?.focus({preventScroll: true});
  document.body.dataset.failed = FAILED.join('; ');
}
if (PRINT) {                                         // all pages below each other, for the PDF
  scope = C.scope(); app.replaceChildren($('div', {id: 'view', class: 'wide'}, ['overview', 'leads', 'opportunities', 'customers', 'activities', 'sales', 'rankings', 'insights'].filter(p => p === 'insights' || PAGES[p][1]()).map(p => $('section', {class: 'pg'}, T('h2', `${D.title}: ${PAGES[p][0]}`), T('p', `Report date ${D.date}. All records.`, 'sub'), ...(PAGES[p][1] ? board(p) : TOOLS[p]()).flat(3).filter(Boolean))))); live.forEach(f => f());
} else {
  let page = ''; const turn = () => { const old = JSON.stringify([st.p, st.d, st.r]); read(); const now = JSON.stringify([st.p, st.d, st.r]); render(); if (page && old !== now) scrollTo(0, 0); page = now; };
  addEventListener('hashchange', turn); turn(); let tm; addEventListener('resize', () => { clearTimeout(tm); tm = setTimeout(() => live.forEach(f => f()), 120); });
  document.addEventListener('click', e => { if (!e.target.closest('.pick')) document.querySelectorAll('.pick[open]').forEach(d => d.open = false); });
}
window.CRMPAGE = {C, PAGES, widgets, about, xlsx, csv, picture, zip};
})();
