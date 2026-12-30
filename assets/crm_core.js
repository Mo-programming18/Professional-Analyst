// Filters, KPIs and series of the CRM dashboard. No page code: it only turns data into figures.
// Every KPI here has a twin in scripts/crm/kpis.py; verify() compares them when the page opens.
const MISSED = 'Missed', DAY = 864e5, FEW = 30, ENOUGH = .9;
class Stop extends Error {}

function CRM(D) {
  const open = c => c.t || c.n || c.i.map(v => v == null ? null : Array.isArray(v) ? v.map(x => c.d[x]) : c.d[v]);
  const S = {}, NOW = Date.parse(D.date + 'T00:00:00Z');
  for (const [s, x] of Object.entries(D.sections)) {
    S[s] = {...x, all: [...Array(x.n).keys()], c: Object.fromEntries(Object.entries(x.cols).map(([k, v]) => [k, open(v)])), a: Object.fromEntries(Object.entries(x.attrs).map(([k, v]) => [k, open(v)])), at: new Map(x.key.map((k, i) => [k, i]))};
  }
  const label = v => v == null ? MISSED : String(v).trim().toLowerCase() === 'missed' ? MISSED + ' (status in data)' : String(v);
  const sum = a => a.reduce((x, y) => x + y, 0), has = (s, ...f) => S[s] && f.every(x => S[s].c[x]);

  // ---- filters: {source: [...], owner: [...], from: '2025-01-01', to: '...'}
  function scope(f = {}) {
    const wide = {}, rows = {}, skipped = {}, undated = {}, from = f.from ? Date.parse(f.from + 'T00:00:00Z') : -Infinity, to = f.to ? Date.parse(f.to + 'T00:00:00Z') + DAY : Infinity;
    const on = Object.keys(D.attrs).filter(a => f[a]?.length);
    for (const [s, t] of Object.entries(S)) {
      const use = on.filter(a => t.a[a]);
      for (const a of on) if (!t.a[a]) (skipped[a] ??= []).push(s);
      const sets = use.map(a => [t.a[a], new Set(f[a])]);
      wide[s] = use.length ? t.all.filter(i => sets.every(([v, w]) => v[i].some(x => w.has(x)))) : t.all;
      if (f.from || f.to) {
        const d = t.date && t.c[t.date];
        if (!d) { rows[s] = wide[s]; (skipped.date ??= []).push(s); continue; }
        rows[s] = wide[s].filter(i => d[i] != null && d[i] >= from && d[i] < to);
        const lost = wide[s].filter(i => d[i] == null).length;
        if (lost) undated[s] = lost;
      } else rows[s] = wide[s];
    }
    return {rows, wide, skipped, undated, asOf: Math.min(NOW, to === Infinity ? NOW : to - DAY)};
  }

  // ---- periods, by the same rules as Python
  const num = {M: t => { const d = new Date(t); return d.getUTCFullYear() * 12 + d.getUTCMonth(); }, Q: t => { const d = new Date(t); return d.getUTCFullYear() * 4 + Math.floor(d.getUTCMonth() / 3); }, Y: t => new Date(t).getUTCFullYear()};
  const begin = {M: n => Date.UTC(Math.floor(n / 12), n % 12), Q: n => Date.UTC(Math.floor(n / 4), n % 4 * 3), Y: n => Date.UTC(n, 0)};
  const say = {M: n => `${Math.floor(n / 12)}-${String(n % 12 + 1).padStart(2, '0')}`, Q: n => `${Math.floor(n / 4)}Q${n % 4 + 1}`, Y: n => String(n)}, word = {M: 'month', Q: 'quarter', Y: 'year'};
  function periods(dates, asOf) {
    const d = dates.filter(v => v != null && v <= asOf + DAY);
    if (!d.length) throw new Stop('There are no dates up to the report date');
    const lo = d.reduce((a, b) => Math.min(a, b)), months = Math.floor((asOf - lo) / DAY) / 30.4, q = months < 24 ? 'M' : months < 72 ? 'Q' : 'Y', now = num[q](asOf + DAY) - 1;
    let first = num[q](lo);
    if (lo - begin[q](first) > 7 * DAY) first++;
    if (now - 1 < first) throw new Stop(`There are not two complete ${word[q]}s to compare`);
    return {q, now, of: num[q], name: say[q], word: word[q], start: begin[q]};
  }

  // ---- KPIs
  const done = (value, recs, unit = '', x = {}) => ({value, unit, recs, numerator: null, denominator: null, left_out: 0, note: unit === '%' && x.denominator != null && x.denominator < FEW ? `Based on few records (${x.denominator})` : '', state: x.left_out ? 'calculated_with_gaps' : 'calculated', ...x});
  function need(s, rows, ...fields) {
    for (const f of fields) {
      const c = S[s].c[f];
      if (!c) throw new Stop(`${S[s].title} have no ${f.replace('_text', '').replace('_', ' ')} column`);
      if (rows.length && rows.every(i => c[i] == null)) throw new Stop(`Every ${f.replace('_', ' ')} in ${S[s].title.toLowerCase()} is ${MISSED} or not understood`);
    }
    return S[s].c;
  }
  function ratio(top, base, left = 0) {
    if (!base.length) throw new Stop('No records qualify for the denominator');
    const a = base.filter(top);
    return [done(100 * a.length / base.length, base, '%', {numerator: a.length, denominator: base.length, left_out: left, good: a})];
  }
  function tally(rows, get) {
    const m = new Map();
    for (const i of rows) { const k = label(get(i)); if (!m.has(k)) m.set(k, []); m.get(k).push(i); }
    return [...m].map(([k, r]) => ({label: k, count: r.length, share: r.length / rows.length, recs: r})).sort((a, b) => b.count - a.count);
  }
  const grouped = (rows, get, x = {}) => [done(rows.length, rows, '', {groups: tally(rows, get), ...x})];
  function money(s, rows, what, fn) {
    if (!rows.length) throw new Stop(`There are no ${what}`);
    const {amount, amount_cur: cur} = S[s].c, ok = rows.filter(i => amount[i] != null && cur[i] != null);
    if (!ok.length) throw new Stop(`The amount or its currency is ${MISSED} for all ${what}`);
    return [...new Set(ok.map(i => cur[i]))].sort().map(c => {
      try { return fn(ok.filter(i => cur[i] === c), c, rows.length - ok.length); } catch (e) { if (!(e instanceof Stop)) throw e; return {...nothing(e.message), currency: c}; }
    });
  }
  const nothing = reason => ({value: null, unit: '', recs: [], numerator: null, denominator: null, left_out: 0, note: '', state: 'not_calculable', reason});
  const linked = (s, ref) => S[s]?.c[ref + '_key']?.some(v => v != null) ? S[s].c[ref + '_key'] : null;
  const count = s => ({rows}) => [done(rows[s].length, rows[s])];
  const split = (s, f) => ({rows}) => { const c = need(s, rows[s], f); return grouped(rows[s], i => c[f][i]); };
  const status = (s, st) => ({rows}) => { const c = need(s, rows[s], 'status'), r = rows[s].filter(i => c.status[i] === st); return [done(r.length, r, '', {left_out: rows[s].filter(i => c.status[i] == null).length})]; };
  const share = (s, good, base) => ({rows}) => { const c = need(s, rows[s], 'status'); return ratio(i => good.includes(c.status[i]), rows[s].filter(i => base.includes(c.status[i])), rows[s].filter(i => c.status[i] == null).length); };
  const fresh = (s, f) => ({wide, asOf}) => { const c = need(s, wide[s], f)[f], p = periods(wide[s].map(i => c[i]), asOf), r = wide[s].filter(i => c[i] != null && p.of(c[i]) === p.now); return [done(r.length, r, '', {left_out: wide[s].filter(i => c[i] == null).length, period: p.name(p.now)})]; };
  function growth(rows, dates, asOf, size) {
    const p = periods(rows.map(i => dates[i]), asOf), of = n => rows.filter(i => dates[i] != null && p.of(dates[i]) === n), was = of(p.now - 1), now = of(p.now), total = r => size ? sum(r.map(i => size[i])) : r.length, a = total(was), b = total(now);
    if (a <= 0) throw new Stop(`The ${p.word} before (${p.name(p.now - 1)}) is 0, so growth cannot be expressed`);
    return done(100 * (b - a) / a, [...was, ...now], '%', {numerator: b, denominator: a, left_out: rows.filter(i => dates[i] == null).length, period: `${p.name(p.now)} vs ${p.name(p.now - 1)}`, note: ''});
  }
  function converted(rows) {
    const c = S.leads.c, st = c.status, cust = linked('leads', 'customer'), lead = linked('opportunities', 'lead'), os = S.opportunities?.c.status;
    const known = st?.some(v => v != null);
    if (!known && !cust && !(lead && os)) throw new Stop('Nothing shows which leads converted: no understood status and no link to customers or opportunities');
    const won = new Set(lead && os ? lead.filter((k, i) => k != null && os[i] === 'won') : []);
    const yes = i => (known && st[i] === 'converted') || (cust && cust[i] != null) || won.has(S.leads.key[i]);
    const unsure = rows.filter(i => !yes(i) && st && st[i] == null);
    const no = new Set(unsure);
    return {yes, base: rows.filter(i => !no.has(i)), left: unsure.length};
  }
  function spans({wide}) {
    const c = S.customers.c, r = wide.customers;
    if (c.since && c.end && r.some(i => c.end[i] != null)) { const ok = r.filter(i => c.since[i] != null); return {list: ok.map(i => [S.customers.key[i], c.since[i], c.end[i]]), left: r.length - ok.length}; }
    if (S.subscriptions && linked('subscriptions', 'customer')) {
      const w = wide.subscriptions, u = need('subscriptions', w, 'start'); if (!u.end) throw new Stop('Subscriptions have no end column'); need('subscriptions', w, 'end');
      const ok = w.filter(i => u.customer_key[i] != null && u.start[i] != null && !(u.status && u.status[i] === 'ended' && u.end[i] == null));
      return {list: ok.map(i => [u.customer_key[i], u.start[i], u.end[i]]), left: w.length - ok.length};
    }
    throw new Stop("There are no dates showing when customers left; today's status alone is not enough");
  }
  const alive = (list, day) => new Set(list.filter(([, a, b]) => a < day && (b == null || b >= day)).map(x => x[0]));
  const people = set => [...set].map(k => S.customers.at.get(k)).filter(i => i != null);
  function base(sc) {
    const s = spans(sc), p = periods(s.list.map(x => x[1]), sc.asOf), a = alive(s.list, p.start(p.now)), b = alive(s.list, p.start(p.now + 1));
    if (!a.size) throw new Stop('No customer was active at the start of the period');
    return {a, b, left: s.left, period: p.name(p.now)};
  }
  const lasting = s => ({rows}) => {
    const c = need(s, rows[s], 'created', 'done'), days = i => c.done[i] == null || c.created[i] == null ? null : (c.done[i] - c.created[i]) / DAY, ok = rows[s].filter(i => days(i) != null && days(i) >= 0), closed = rows[s].filter(i => c.done[i] != null);
    if (!ok.length) throw new Stop('No record has a usable start and end date');
    return [done(sum(ok.map(days)) / ok.length, ok, ' days', {denominator: ok.length, left_out: closed.length - ok.length})];
  };
  const mean = (c, r) => sum(r.map(i => c[i])) / r.length, seen = {};
  function lastSeen() {                       // last sale or activity of every customer, from all records
    if (seen.m) return seen.m;
    const m = new Map(); let any = false;
    for (const [s, cols] of [['sales', ['created']], ['activities', ['done', 'created']]]) {
      const k = linked(s, 'customer'); if (!k) continue;
      for (const f of cols) if (S[s].c[f]) { any = true; S[s].c[f].forEach((d, i) => { if (d != null && d <= NOW + DAY && k[i] != null && !(m.get(k[i]) >= d)) m.set(k[i], d); }); }
    }
    return seen.m = any ? m : null;
  }
  const F = {
    total_leads: count('leads'), total_opportunities: count('opportunities'), total_customers: count('customers'), total_activities: count('activities'), total_quotations: count('quotations'),
    leads_by_source: split('leads', 'source'), leads_by_status: split('leads', 'status_text'), opportunities_by_stage: split('opportunities', 'status_text'), customers_by_type: split('customers', 'type'), customers_by_industry: split('customers', 'industry'),
    subscriptions_by_plan: split('subscriptions', 'plan'), subscriptions_by_status: split('subscriptions', 'status_text'), usage_by_feature: split('usage', 'feature'),
    won: status('opportunities', 'won'), lost: status('opportunities', 'lost'), completed: status('activities', 'completed'), pending: status('activities', 'pending'), accepted: status('quotations', 'accepted'), rejected: status('quotations', 'rejected'), total_sales: status('sales', 'confirmed'),
    win_rate: share('opportunities', ['won'], ['won', 'lost']), loss_rate: share('opportunities', ['lost'], ['won', 'lost']), acceptance_rate: share('quotations', ['accepted'], ['accepted', 'rejected']),
    qualification_rate: share('leads', ['qualified', 'converted'], ['new', 'working', 'qualified', 'unqualified', 'converted']),
    new_leads: fresh('leads', 'created'), new_customers: fresh('customers', 'since'),
    lead_growth: ({wide, asOf}) => [growth(wide.leads, need('leads', wide.leads, 'created').created, asOf)],
    lead_conversion: ({rows}) => { const x = converted(rows.leads); return ratio(x.yes, x.base, x.left); },
    lead_to_opportunity: ({rows}) => { const k = linked('opportunities', 'lead'); if (!k) throw new Stop('Leads and opportunities are not linked'); const t = new Set(k); return ratio(i => t.has(S.leads.key[i]), rows.leads); },
    expected_revenue: ({rows}) => {
      const c = need('opportunities', rows.opportunities, 'status', 'amount', 'probability'), p = c.probability, r = rows.opportunities.filter(i => c.status[i] === 'open'), ok = r.filter(i => p[i] != null && p[i] >= 0 && p[i] <= 1);
      if (r.length && !ok.length) throw new Stop(`The amount or its currency is ${MISSED} for all open opportunities`);
      return money('opportunities', r.length ? ok : r, 'open opportunities', (g, cur, left) => done(sum(g.map(i => c.amount[i] * p[i])), g, '', {denominator: g.length, left_out: left + r.length - ok.length, currency: cur}));
    },
    average_deal: ({rows}) => { const c = need('opportunities', rows.opportunities, 'status', 'amount'); return money('opportunities', rows.opportunities.filter(i => c.status[i] === 'won'), 'won opportunities', (g, cur, left) => done(mean(c.amount, g), g, '', {denominator: g.length, left_out: left, currency: cur})); },
    retention: sc => { const {a, b, left, period} = base(sc), k = [...a].filter(x => b.has(x)).length; return [done(100 * k / a.size, people(a), '%', {numerator: k, denominator: a.size, left_out: left, period, n: a.size})]; },
    customer_growth: sc => { const {a, b, left, period} = base(sc), u = new Set([...a, ...b]); return [done(100 * (b.size - a.size) / a.size, people(u), '%', {numerator: b.size, denominator: a.size, left_out: left, period, n: u.size})]; },
    acquisition: ({wide, asOf}) => {
      const r = wide.customers, c = need('customers', r, 'since'), p = periods(r.map(i => c.since[i]), asOf), t = p.start(p.now), old = r.filter(i => c.since[i] != null && c.since[i] < t && (!c.end || c.end[i] == null || c.end[i] >= t)), hit = r.filter(i => c.since[i] != null && p.of(c.since[i]) === p.now);
      if (!old.length) throw new Stop('There were no customers at the start of the period');
      return [done(100 * hit.length / old.length, [...old, ...hit], '%', {numerator: hit.length, denominator: old.length, left_out: r.filter(i => c.since[i] == null).length, period: p.name(p.now)})];
    },
    customers_by_status: ({rows}) => {
      const r = rows.customers, st = S.customers.c.status, {idle_days: idle, lost_days: lost} = D.options;
      if (st && st.some(v => v != null)) return grouped(r, i => st[i]);
      if (!(idle && lost)) throw new Stop('There is no understood status column, and no number of days was agreed for idle and lost');
      const m = lastSeen(); if (!m) throw new Stop('No dated sales or activities are linked to customers');
      const age = i => { const d = m.get(S.customers.key[i]); return d == null ? null : Math.floor((NOW - d) / DAY); }, ok = r.filter(i => age(i) != null);
      return grouped(ok, i => age(i) >= lost ? 'lost' : age(i) >= idle ? 'idle' : 'active', {left_out: r.length - ok.length, state: r.length > ok.length ? 'calculated_with_gaps' : 'calculated'});
    },
    customers_by_age: ({rows}) => { const c = need('customers', rows.customers, 'age').age, B = [[18, 'Under 18'], [25, '18-24'], [35, '25-34'], [45, '35-44'], [55, '45-54'], [65, '55-64'], [121, '65 and over']]; return grouped(rows.customers, i => c[i] == null || c[i] < 0 ? null : B.find(b => c[i] < b[0])?.[1] ?? null); },
    overdue: ({rows}) => { const r = rows.activities, c = need('activities', r, 'status', 'due'), hit = r.filter(i => c.status[i] === 'pending' && c.due[i] != null && c.due[i] < NOW); return [done(hit.length, hit, '', {left_out: r.filter(i => c.status[i] == null || (c.status[i] === 'pending' && c.due[i] == null)).length})]; },
    follow_up_rate: ({rows}) => { const c = need('activities', rows.activities, 'status', 'due'), r = rows.activities.filter(i => c.status[i] !== 'cancelled'); return ratio(i => c.status[i] === 'completed', r.filter(i => c.status[i] != null && c.due[i] != null && c.due[i] <= NOW), r.filter(i => c.status[i] == null || c.due[i] == null).length); },
    resolution_time: lasting('support'), activity_time: lasting('activities'),
    satisfaction: ({rows}) => { const c = need('support', rows.support, 'satisfaction').satisfaction, r = rows.support.filter(i => c[i] != null); if (!r.length) throw new Stop('There are no scores'); return [done(mean(c, r), r, '', {denominator: r.length, left_out: rows.support.length - r.length})]; },
    actual_revenue: ({rows}) => { const c = need('sales', rows.sales, 'status', 'amount'); return money('sales', rows.sales.filter(i => c.status[i] === 'confirmed'), 'confirmed sales', (g, cur, left) => done(sum(g.map(i => c.amount[i])), g, '', {denominator: g.length, left_out: left, currency: cur})); },
    average_sale: ({rows}) => { const c = need('sales', rows.sales, 'status', 'amount'); return money('sales', rows.sales.filter(i => c.status[i] === 'confirmed'), 'confirmed sales', (g, cur, left) => done(mean(c.amount, g), g, '', {denominator: g.length, left_out: left, currency: cur})); },
    sales_growth: ({wide, asOf}) => { const c = need('sales', wide.sales, 'status', 'amount', 'created'); return money('sales', wide.sales.filter(i => c.status[i] === 'confirmed'), 'confirmed sales', (g, cur, left) => { const x = growth(g, c.created, asOf, c.amount); return {...x, currency: cur, ...(left ? {left_out: left, state: 'calculated_with_gaps'} : {})}; }); },
    price_by_plan: ({rows}) => {
      const r = rows.subscriptions, c = need('subscriptions', r, 'plan', 'amount'), out = [];
      for (const p of [...new Set(r.map(i => c.plan[i]).filter(v => v != null))].sort((a, b) => a < b ? -1 : 1)) try { out.push(...money('subscriptions', r.filter(i => c.plan[i] === p), 'subscriptions', (g, cur, left) => done(mean(c.amount, g), g, '', {denominator: g.length, left_out: left, currency: cur, group: p}))); } catch (e) { if (!(e instanceof Stop)) throw e; }
      if (!out.length) throw new Stop(`The price or its currency is ${MISSED} for all subscriptions`);
      return out;
    },
    time_by_feature: ({rows}) => {
      const r = rows.usage, c = need('usage', r, 'feature', 'time'), names = [...new Set(r.filter(i => c.feature[i] != null && c.time[i] != null).map(i => c.feature[i]))];
      return names.map(p => { const all = r.filter(i => c.feature[i] === p), g = all.filter(i => c.time[i] != null); return done(sum(g.map(i => c.time[i])), g, '', {left_out: all.length - g.length, group: p}); }).sort((a, b) => b.value - a.value);
    },
  };
  function kpi(id, sc) {
    const m = D.meta.find(x => x.id === id);
    if (!m || !S[m.section] || !F[id]) return [];
    const b = {...m, period: 'all records', currency: null, group: null, groups: null};
    try { return F[id](sc).map(r => ({...b, ...r})); } catch (e) { if (!(e instanceof Stop)) throw e; return [{...b, ...nothing(e.message)}]; }
  }
  const kpis = sc => D.meta.flatMap(m => kpi(m.id, sc));

  // ---- series: the periods come from Python, so gaps and unfinished periods follow one rule
  const start = p => Date.parse((p.split('/')[0].length === 7 ? p + '-01' : p.split('/')[0]) + 'T00:00:00Z');
  const end = p => p.includes('/') ? start(p) + 7 * DAY : begin.M(num.M(start(p)) + 1);
  const STATUS = {activities_done: 'completed', sales: 'confirmed', revenue: 'confirmed'};
  function series(id, sc, f = {}) {
    const s = D.series.find(x => x.id === id); if (!s) return null;
    const from = f.from ? Date.parse(f.from + 'T00:00:00Z') : -Infinity, to = f.to ? Date.parse(f.to + 'T00:00:00Z') + DAY : Infinity, c = S[s.section].c, d = c[s.field], st = STATUS[id.split(':')[0]];
    const ps = s.periods.map(p => ({p, a: start(p), b: end(p), recs: [], bad: 0})).filter(x => x.a >= from && x.b <= to);
    for (const i of sc.wide[s.section]) {
      if (d[i] == null || (st && c.status[i] !== st)) continue;
      const x = ps.find(x => d[i] >= x.a && d[i] < x.b); if (!x) continue;
      if (s.currency && (c.amount[i] == null || c.amount_cur[i] == null)) x.bad++;
      else if (!s.currency || c.amount_cur[i] === s.currency) x.recs.push(i);
    }
    return {...s, periods: ps.map(x => x.p), recs: ps.map(x => x.recs), values: ps.map(x => s.currency ? (x.recs.length ? sum(x.recs.map(i => c.amount[i])) : x.bad ? null : 0) : x.recs.length)};
  }

  // share of a section's records whose value is known: rates per group mislead when it is low
  const known = (s, a) => { const v = S[s]?.a[a]; return v?.length ? v.filter(x => !(x.length === 1 && x[0] === MISSED)).length / v.length : 0; };

  // ---- rankings: what can be ranked comes from scripts/crm/rankings.py, and the rules here are the same
  const R = D.rankings || {measures: [], dims: [], values: [], gone: [], periods: {}, base: []};
  function usable(m, rows) {                  // records with a value of a number column; only confirmed sales, as in the KPIs
    const {[m.field]: v, [m.field + '_cur']: cur, status: st} = S[m.section].c;
    return rows.filter(i => (!m.only || st[i] === m.only) && v[i] != null && (!m.currency || cur[i] === m.currency));
  }
  function measure(m, sc, rows) {             // {value, n: records it rests on, recs, left: records left out} for part of a section; value null when it cannot be calculated
    if (m.id) {
      const k = kpi(m.id, {...sc, rows: {...sc.rows, [m.section]: rows}}).find(k => (k.currency ?? null) === (m.currency ?? null));
      return !k || k.value == null ? {value: null, n: 0, recs: [], left: k?.left_out || 0} : {left: k.left_out, value: k.value, n: m.how === 'rate' ? k.denominator : m.how === 'mean' ? k.recs.length : rows.length, recs: k.recs};
    }
    const recs = usable(m, rows), {[m.field]: v, [m.field + '_cur']: cur, status: st} = S[m.section].c, left = rows.filter(i => (!m.only || st[i] === m.only) && (v[i] == null || (m.currency && cur[i] == null))).length, t = sum(recs.map(i => S[m.section].c[m.field][i]));
    return recs.length ? {value: (m.how === 'sum' ? t : t / recs.length) * (m.kind === 'percent' ? 100 : 1), n: recs.length, recs, left} : {value: null, n: 0, recs, left};
  }
  function empty(m, rows) {                   // a sum over a period is a real 0 only when nothing in it is missing
    const {[m.field]: v, [m.field + '_cur']: cur, status: st} = S[m.section].c;
    if (m.how !== 'sum' || (st && m.only && rows.length && rows.every(i => st[i] == null))) return false;
    const r = rows.filter(i => !m.only || st[i] === m.only);
    return m.currency ? r.every(i => v[i] != null && cur[i] != null && cur[i] !== m.currency) : !r.length;
  }
  function order(list) {                      // highest first; equal values share a rank
    list.sort((a, b) => b.value - a.value || (a.label < b.label ? -1 : a.label > b.label ? 1 : 0));
    list.forEach((x, i) => { const y = list[i - 1]; x.rank = y && Math.abs(x.value - y.value) <= 1e-9 * Math.max(1, Math.abs(x.value)) ? y.rank : i + 1; });
    return list;
  }
  const groupsOf = (s, dim) => S[s].a[dim] ? i => S[s].a[dim][i] : dim === 'customer' ? i => [S[s].c.customer_key[i] ?? MISSED] : i => [label(S[s].c[dim.split('.')[1]][i])];
  function rank(m, dim, sc, rows = sc.rows[m.section], least = 1) {
    const get = groupsOf(m.section, dim), g = new Map(), list = [], none = [], few = []; let several = false;
    for (const i of rows) { const vs = get(i); if (vs.length > 1) several = true; for (const v of vs) g.has(v) ? g.get(v).push(i) : g.set(v, [i]); }
    const missed = g.get(MISSED)?.length || 0; g.delete(MISSED);
    for (const [k, r] of g) { const x = {label: k, ...measure(m, sc, r)}; (x.value == null ? none : x.n < least ? few : list).push(x); }
    return {list: order(list), none, few, missed, several};
  }
  const sure = (m, dim) => m.how !== 'rate' || !S[m.section].a[dim] || known(m.section, dim) >= ENOUGH;
  const day0 = t => Date.parse(t + 'T00:00:00Z');
  function spansOf(s, freq, f = {}) {         // complete periods that lie wholly in the chosen dates
    return (R.periods[s]?.[freq] || []).map(([p, a, b]) => ({label: p, a: day0(a), b: day0(b)})).filter(x => (!f.from || x.a >= day0(f.from)) && (!f.to || x.b <= day0(f.to) + DAY));
  }
  const inside = (s, p, sc) => { const d = S[s].c[S[s].date]; return sc.wide[s].filter(i => d[i] != null && d[i] >= p.a && d[i] < p.b); };
  function overTime(m, ps, sc) {              // a measure in every period, in order of time
    return ps.map(p => { const rows = inside(m.section, p, sc), x = measure(m, sc, rows); return {...x, ...(x.value == null && empty(m, rows) ? {value: 0, n: rows.length} : {}), label: p.label, p}; });
  }
  const ranks = {...R, usable, measure, rank, order, sure, spans: spansOf, inside, overTime};

  // ---- does the browser agree with Python?
  function verify() {
    const mine = kpis(scope()), key = k => [k.id, k.currency, k.group].join('|'), M = new Map(mine.map(k => [key(k), k])), bad = [];
    const near = (a, b) => a === b || (a != null && b != null && Math.abs(a - b) <= 1e-6 * Math.max(1, Math.abs(a)));
    for (const k of D.kpis) {
      const m = M.get(key(k));
      const same = m && m.state === k.state && near(m.value, k.value) && m.left_out === k.left_out && (m.n ?? m.recs.length) === k.records && m.period === k.period
        && (!k.groups || (k.groups.length === m.groups.length && k.groups.every(g => m.groups.some(h => h.label === g.label && h.count === g.count))));
      if (!same) bad.push(k.name + (k.currency ? ` (${k.currency})` : '') + (k.group ? `: ${k.group}` : ''));
    }
    if (mine.length !== D.kpis.length) bad.push(`${mine.length} figures instead of ${D.kpis.length}`);
    for (const s of D.series) if (JSON.stringify(series(s.id, scope()).values.map(v => v == null ? null : +v.toFixed(4))) !== JSON.stringify(s.values.map(v => v == null ? null : +v.toFixed(4)))) bad.push(s.name + ' over time');
    for (const b of R.base) {
      const m = R.measures.find(x => x.key === b.measure), all = scope(), mine = b.by ? rank(m, b.by, all).list : order(overTime(m, spansOf(m.section, b.freq).slice(-24), all).filter(x => x.value != null));
      if (mine.length !== b.rows.length || mine.some((x, i) => { const y = b.rows[i]; return x.label !== y.label || x.rank !== y.rank || x.n !== y.n || !near(y.value, x.value); })) bad.push(`${m.name} ranked by ${b.by || b.freq}`);
    }
    return bad;
  }
  return {S, NOW, scope, kpi, kpis, series, tally, label, linked, converted, verify, has, start, end, known, ranks};
}
if (typeof module !== 'undefined') module.exports = {CRM, MISSED};
