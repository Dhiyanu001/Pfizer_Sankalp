/* Sankalp pilot UI. Every number comes from the LangGraph API; this file only draws. */
{
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const inr = (v) => v == null || isNaN(v) ? '—' : Math.abs(v) >= 1e7 ? '₹' + (v / 1e7).toFixed(2) + ' cr' : Math.abs(v) >= 1e5 ? '₹' + (v / 1e5).toFixed(1) + ' L' : '₹' + Math.round(v).toLocaleString('en-IN');
const num = (v, d = 0) => v == null || isNaN(v) ? '—' : Number(v).toLocaleString('en-IN', {maximumFractionDigits: d, minimumFractionDigits: d});
const pct = (v, d = 1) => v == null || isNaN(v) ? '—' : Number(v).toFixed(d) + '%';
const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const mlabel = (m) => MON[+m.slice(5, 7) - 1] + ' ' + m.slice(2, 4);
const dlabel = (d) => d ? `${+d.slice(8, 10)} ${MON[+d.slice(5, 7) - 1]} ${d.slice(0, 4)}` : '—';
const CITY = {'CF-N01': 'Gurugram', 'CF-N02': 'Lucknow', 'CF-E01': 'Kolkata', 'CF-W01': 'Bhiwandi', 'CF-S01': 'Chennai', 'CF-S02': 'Hyderabad'};
const CFAS = Object.keys(CITY);
const CCOL = {'CF-E01': 'var(--pink)', 'CF-N02': 'var(--amber)', 'CF-N01': 'var(--sky)', 'CF-W01': '#9fb6cf', 'CF-S01': '#6d8db0', 'CF-S02': '#c9d8e8'};
const chip = (v) => /Reject|Do not|reject/.test(v) ? 'rej' : /person|check|Hold/.test(v) ? 'np' : /Pass|^Offer$|pass|Ready/.test(v) ? 'ok' : 'info';
const S = {radar: [], extra: [], loaded: {}, R: null, meta: null, F: null};
const api = window.SANKALP_API || (async (path, body) => {
  const res = await fetch(path, body !== undefined ? {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)} : {});
  const d = await res.json().catch(() => ({})); if (!res.ok) throw new Error(d.error || d.detail || `Server returned ${res.status}`); return d;
});
function busy(msg) { const b = $('busy'); if (msg) { b.textContent = msg; b.hidden = false; } else b.hidden = true; }
function download(name, csv) { const blob = new Blob([csv], {type: 'text/csv'}); const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; document.body.appendChild(a); a.click(); a.remove(); }
const figs = (items) => items.map(([v, c, l, s]) => `<div class="fg"><div class="v ${c}">${esc(v)}</div><div class="l">${esc(l)}</div><div class="s">${esc(s)}</div></div>`).join('');
const path = (d) => (d.trace || []).map(t => t.node).join(' → ');
/* ---------------- line chart ---------------- */
function niceMax(v) { if (!(v > 0)) return 1; const p = Math.pow(10, Math.floor(Math.log10(v))); const f = v / p; return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * p; }
function lineChart(box, {xs, series, yFmt = (v) => num(v), xFmt = (x) => x, ref, yMax, bars, split}) {
  const draw = () => {
    const W = box.clientWidth, H = box.clientHeight; if (!W || !H) return;
    const vals = series.flatMap(s => s.pts.map(p => p[1] ?? 0)).concat(bars ? bars.pts.map(p => p[1] || 0) : []);
    const top = yMax ?? niceMax(Math.max(...vals, ref ? ref.y : 0, 1e-9) * 1.08);
    const ticks = [0, .25, .5, .75, 1].map(f => f * top);
    const ml = Math.max(...ticks.map(t => yFmt(t).length)) * 7.4 + 10, mr = 14, mt = 12, mb = 26, iw = W - ml - mr, ih = H - mt - mb;
    const xi = (k) => ml + (xs.length < 2 ? iw / 2 : xs.indexOf(k) / (xs.length - 1) * iw), y = (v) => mt + ih - v / top * ih;
    const step = Math.max(1, Math.ceil(xs.length / Math.max(2, Math.floor(iw / 64))));
    let s = '';
    if (split && xs.includes(split)) s += `<rect x="${xi(split)}" y="${mt}" width="${ml + iw - xi(split)}" height="${ih}" fill="rgba(143,211,255,.06)"/><text x="${xi(split) + 6}" y="${mt + 14}" style="fill:var(--sky)">Forecast</text>`;
    ticks.forEach(t => { s += `<line x1="${ml}" x2="${W - mr}" y1="${y(t)}" y2="${y(t)}" stroke="rgba(255,255,255,${t ? .08 : .25})"/><text x="${ml - 8}" y="${y(t) + 4}" text-anchor="end">${esc(yFmt(t))}</text>`; });
    xs.forEach((k, i) => { if (i % step === 0) s += `<text x="${xi(k)}" y="${H - 6}" text-anchor="middle">${esc(xFmt(k))}</text>`; });
    if (bars) { const bw = Math.max(2, iw / xs.length * .45); bars.pts.forEach(p => { if (p[1] > 0 && xs.includes(p[0])) s += `<rect x="${xi(p[0]) - bw / 2}" y="${y(p[1])}" width="${bw}" height="${mt + ih - y(p[1])}" fill="${bars.color}" opacity=".55"/>`; }); }
    if (ref) s += `<line x1="${ml}" x2="${W - mr}" y1="${y(ref.y)}" y2="${y(ref.y)}" stroke="var(--pink)" stroke-dasharray="2 4" opacity=".8"/><text x="${W - mr}" y="${y(ref.y) - 6}" text-anchor="end" style="fill:var(--pink)">${esc(ref.label)}</text>`;
    series.forEach(se => { const pts = se.pts.filter(p => p[1] != null && xs.includes(p[0])); if (!pts.length) return;
      s += `<path d="${pts.map((p, i) => (i ? 'L' : 'M') + xi(p[0]).toFixed(1) + ',' + y(p[1]).toFixed(1)).join('')}" fill="none" stroke="${se.color}" stroke-width="${se.w || 2}" ${se.dash ? 'stroke-dasharray="5 4"' : ''} stroke-linejoin="round"/>`;
      if (pts.length < 16) pts.forEach(p => { s += `<circle cx="${xi(p[0])}" cy="${y(p[1])}" r="2.6" fill="${se.color}"/>`; }); });
    s += `<line class="hv" y1="${mt}" y2="${mt + ih}" stroke="rgba(255,255,255,.35)" visibility="hidden"/><rect x="${ml}" y="${mt}" width="${iw}" height="${ih}" fill="transparent"/>`;
    let svg = box.querySelector('svg'); if (!svg) { svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg'); box.appendChild(svg); }
    svg.innerHTML = s;
    let tip = box.querySelector('.tip'); if (!tip) { tip = document.createElement('div'); tip.className = 'tip'; tip.hidden = true; box.appendChild(tip); }
    const hv = svg.querySelector('.hv');
    const all = bars ? [...series, {name: bars.name, color: bars.color, pts: bars.pts}] : series;
    const move = (ev) => { const r = svg.getBoundingClientRect(); const i = Math.max(0, Math.min(xs.length - 1, Math.round((ev.clientX - r.left - ml) / iw * (xs.length - 1)))); const k = xs[i], X = xi(k);
      hv.setAttribute('x1', X); hv.setAttribute('x2', X); hv.setAttribute('visibility', 'visible');
      tip.innerHTML = `<div style="color:var(--mute)">${esc(xFmt(k))}</div>` + all.map(se => { const p = se.pts.find(q => q[0] === k); return p && p[1] != null ? `<div><span style="color:${se.color}">●</span> ${esc(se.name)}: <b>${esc(yFmt(p[1], true))}</b></div>` : ''; }).join('');
      tip.hidden = false; const tw = tip.offsetWidth; tip.style.left = Math.min(Math.max(0, X + 12 + tw > W ? X - tw - 12 : X + 12), W - tw) + 'px'; tip.style.top = mt + 'px'; };
    svg.onpointermove = move; svg.onpointerdown = move; svg.onpointerleave = () => { tip.hidden = true; hv.setAttribute('visibility', 'hidden'); };
  };
  if (box._ro) box._ro.disconnect(); box._ro = new ResizeObserver(draw); box._ro.observe(box); draw();
}
const legend = (el, items) => { el.innerHTML = items.map(([n, c, d]) => `<span><i ${d ? 'class="d"' : ''} style="background:${c};color:${c}"></i>${esc(n)}</span>`).join(''); };
const fillSel = (el, opts, val) => { const keep = val ?? el.value; el.innerHTML = opts.map(([v, t]) => `<option value="${esc(v)}">${esc(t)}</option>`).join(''); if ([...el.options].some(o => o.value === keep)) el.value = keep; };


function toCSV(rows, cols) { const q = (v) => { const s = v == null ? '' : String(v); return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; }; return [cols.map(c => q(c[0])).join(','), ...rows.map(r => cols.map(c => q(typeof c[1] === 'function' ? c[1](r) : r[c[1]])).join(','))].join('\n'); }

function spark(vals, color, fill) {
  const v = vals.map(x => x || 0); const mx = Math.max(...v, 1e-9), n = v.length; if (n < 2) return '';
  const pts = v.map((x, i) => `${(i / (n - 1) * 200).toFixed(1)},${(36 - x / mx * 32).toFixed(1)}`).join(' ');
  return `<svg viewBox="0 0 200 38" preserveAspectRatio="none" aria-hidden="true">${fill ? `<polygon points="0,38 ${pts} 200,38" fill="${color}" opacity=".15"/>` : ''}<polyline points="${pts}" fill="none" stroke="${color}" stroke-width="2" vector-effect="non-scaling-stroke"/></svg>`;
}

/* ---------------- stacked bars + radar ---------------- */
function barChart(box, {xs, stacks, yFmt = (v) => num(v), xFmt = (x) => x}) {
  const draw = () => {
    const W = box.clientWidth, H = box.clientHeight; if (!W || !H) return;
    const tots = xs.map((_, i) => stacks.reduce((a, s) => a + (s.vals[i] || 0), 0)); const top = niceMax(Math.max(...tots, 1e-9) * 1.1);
    const ticks = [0, .25, .5, .75, 1].map(f => f * top); const ml = Math.max(...ticks.map(t => yFmt(t).length)) * 7.4 + 10, mr = 10, mt = 14, mb = 26, iw = W - ml - mr, ih = H - mt - mb;
    const bw = iw / xs.length, y = (v) => mt + ih - v / top * ih; let s = '';
    ticks.forEach(t => { s += `<line x1="${ml}" x2="${W - mr}" y1="${y(t)}" y2="${y(t)}" stroke="rgba(255,255,255,${t ? .08 : .25})"/><text x="${ml - 8}" y="${y(t) + 4}" text-anchor="end">${esc(yFmt(t))}</text>`; });
    const step = Math.max(1, Math.ceil(xs.length / Math.max(2, Math.floor(iw / 56))));
    xs.forEach((x, i) => { let base = 0; stacks.forEach(st => { const v = st.vals[i] || 0; if (v > 0) s += `<rect x="${ml + i * bw + bw * .18}" y="${y(base + v)}" width="${bw * .64}" height="${Math.max(0, y(base) - y(base + v))}" fill="${st.color}" rx="2"/>`; base += v; });
      if (tots[i] > top * .04 && iw / xs.length > 34) s += `<text x="${ml + i * bw + bw / 2}" y="${y(tots[i]) - 5}" text-anchor="middle" style="fill:var(--ink);font-size:12px">${esc(yFmt(tots[i], false, true))}</text>`;
      if (i % step === 0) s += `<text x="${ml + i * bw + bw / 2}" y="${H - 6}" text-anchor="middle">${esc(xFmt(x))}</text>`; });
    s += `<rect class="hit" x="${ml}" y="${mt}" width="${iw}" height="${ih}" fill="transparent"/>`;
    let svg = box.querySelector('svg'); if (!svg) { svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg'); box.appendChild(svg); } svg.innerHTML = s;
    let tip = box.querySelector('.tip'); if (!tip) { tip = document.createElement('div'); tip.className = 'tip'; tip.hidden = true; box.appendChild(tip); }
    const move = (ev) => { const r = svg.getBoundingClientRect(); const i = Math.max(0, Math.min(xs.length - 1, Math.floor((ev.clientX - r.left - ml) / bw)));
      tip.innerHTML = `<div style="color:var(--mute)">${esc(xFmt(xs[i]))}</div>` + stacks.map(st => `<div><span style="color:${st.color}">■</span> ${esc(st.name)}: <b>${esc(yFmt(st.vals[i] || 0, true))}</b></div>`).join('');
      tip.hidden = false; const X = ml + i * bw + bw / 2, tw = tip.offsetWidth; tip.style.left = Math.min(Math.max(0, X + 12 + tw > W ? X - tw - 12 : X + 12), W - tw) + 'px'; tip.style.top = mt + 'px'; };
    svg.onpointermove = move; svg.onpointerdown = move; svg.onpointerleave = () => { tip.hidden = true; };
  };
  if (box._ro) box._ro.disconnect(); box._ro = new ResizeObserver(draw); box._ro.observe(box); draw();
}
const AXES = [['overstock', 'Overstock'], ['shortDated', 'Short-dated'], ['fefo', 'FEFO skip'], ['writeOff', 'Write-off'], ['stockOut', 'Stock-outs'], ['ageing', 'Ageing']];
function radarChart(box, series) {
  const draw = () => {
    const W = box.clientWidth, H = box.clientHeight; if (!W || !H) return;
    const cx = W / 2, cy = H / 2 + 4, R = Math.max(40, Math.min(W / 2 - 74, H / 2 - 30)); const n = AXES.length;
    const pt = (i, v) => { const a = -Math.PI / 2 + i * 2 * Math.PI / n; return [cx + Math.cos(a) * R * v / 100, cy + Math.sin(a) * R * v / 100]; };
    let s = '';
    [25, 50, 75, 100].forEach(l => { s += `<polygon points="${AXES.map((_, i) => pt(i, l).join(',')).join(' ')}" fill="none" stroke="rgba(255,255,255,${l === 100 ? .25 : .09})"/>`; });
    AXES.forEach(([k, lab], i) => { const [x, y] = pt(i, 100); const [lx, ly] = pt(i, 118); s += `<line x1="${cx}" y1="${cy}" x2="${x}" y2="${y}" stroke="rgba(255,255,255,.12)"/><text x="${lx}" y="${ly + 4}" text-anchor="${Math.abs(lx - cx) < 8 ? 'middle' : lx > cx ? 'start' : 'end'}" style="fill:var(--ink)">${esc(lab)}</text>`; });
    series.forEach(se => { s += `<polygon points="${AXES.map(([k], i) => pt(i, Math.max(2, se.score[k])).join(',')).join(' ')}" fill="${se.color}" fill-opacity="${se.dash ? 0 : .16}" stroke="${se.color}" stroke-width="${se.dash ? 1.5 : 2.2}" ${se.dash ? 'stroke-dasharray="4 4"' : ''}/>`;
      if (!se.dash) AXES.forEach(([k], i) => { const [x, y] = pt(i, Math.max(2, se.score[k])); s += `<circle cx="${x}" cy="${y}" r="3" fill="${se.color}"/>`; }); });
    let svg = box.querySelector('svg'); if (!svg) { svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg'); box.appendChild(svg); } svg.innerHTML = s;
  };
  if (box._ro) box._ro.disconnect(); box._ro = new ResizeObserver(draw); box._ro.observe(box); draw();
}
function networkMedian() { const sc = {}; AXES.forEach(([k]) => { const v = S.radar.map(r => r.score[k]).sort((a, b) => a - b); sc[k] = v.length ? v[Math.floor(v.length / 2)] : 0; }); return {cnf: 'Network median', score: sc}; }
const ptName = (c) => CITY[c] || c;
const ptColor = (c, i) => CCOL[c] || ['#e0b0ff', '#b3f0a0', '#ffd0a0'][i % 3];


/* ---------------- donuts: centres and distributors ---------------- */
const SB_COL = ['var(--pink)', '#ff9db8', 'var(--amber)', 'var(--ok)'];
const CT_COL = {'Near expiry': 'var(--pink)', 'Expired': '#c2185b', 'Breakage in transit': 'var(--amber)', 'Short supply': 'var(--sky)'};
const TA_COL = ['#8fd3ff', '#6fe3b5', '#ffc857', '#ff5c8a', '#c9b6ff', '#9fb6cf', '#ffa77a', '#d4e9a0'];
let taColor = {};
function donut(slices, center, sub) {
  const tot = slices.reduce((a, s) => a + Math.max(0, s.v), 0); const r = 44, C = 2 * Math.PI * r; let off = 0;
  if (!(tot > 0)) return `<svg viewBox="0 0 120 120" role="img" aria-label="No data"><circle cx="60" cy="60" r="${r}" fill="none" stroke="rgba(255,255,255,.1)" stroke-width="16"/><text x="60" y="64" text-anchor="middle">no data</text></svg>`;
  const arcs = slices.filter(s => s.v > 0).map(s => { const len = s.v / tot * C; const el = `<circle cx="60" cy="60" r="${r}" fill="none" stroke="${s.color}" stroke-width="16" stroke-dasharray="${len.toFixed(2)} ${(C - len).toFixed(2)}" stroke-dashoffset="${(-off).toFixed(2)}" transform="rotate(-90 60 60)"><title>${esc(s.label)}: ${esc(inr(s.v))} (${pct(s.v / tot * 100, 0)})</title></circle>`; off += len; return el; }).join('');
  return `<svg viewBox="0 0 120 120" role="img" aria-label="${esc(slices.map(s => `${s.label} ${pct(s.v / tot * 100, 0)}`).join(', '))}">${arcs}<text x="60" y="60" text-anchor="middle" style="fill:var(--ink);font-size:15px;font-weight:600">${esc(center)}</text><text x="60" y="76" text-anchor="middle" style="font-size:11px">${esc(sub || '')}</text></svg>`;
}
const shortInr = (v) => v >= 1e7 ? '₹' + (v / 1e7).toFixed(1) + 'cr' : v >= 1e5 ? '₹' + (v / 1e5).toFixed(0) + 'L' : '₹' + Math.round(v / 1e3) + 'k';


/* ---------------- rules (kept in this browser) ---------------- */
function loadRules() { return {}; }  /* claims policy defaults (CO-POL-014); rules are not edited in this app */
function rulesPayload() { const out = {}; Object.entries(S.R || {}).forEach(([k, r]) => { out[k] = {value: r.value}; if ('on' in r) out[k].on = r.on; }); return out; }
function rulesChanged() { const d = S.meta.rules; return Object.keys(d).filter(k => (S.R[k] || {}).value !== d[k].value || ('on' in d[k] && !!(S.R[k] || {}).on !== !!d[k].on)); }

/* ---------------- tabs ---------------- */
const tabs = [...document.querySelectorAll('nav.tabs button')];
function show(id) {
  tabs.forEach(b => b.setAttribute('aria-selected', b.getAttribute('aria-controls') === id));
  document.querySelectorAll('section.tab').forEach(s => { s.hidden = s.id !== id; });
  if (location.hash.slice(1) !== id) history.replaceState(null, '', '#' + id);
  const r = {outlook: renderOutlook, claim: initClaim, planner: initPlanner, radar: renderRadar, growth: renderGrowth, fefo: renderFEFO, monthly: loadMonthly}[id];
  if (r && !S.loaded[id]) { S.loaded[id] = 1; Promise.resolve(r()).catch(e => { S.loaded[id] = 0; console.error(e); }); }
}
tabs.forEach(b => b.addEventListener('click', () => show(b.getAttribute('aria-controls'))));
/* Outlook has two views: the year ahead, and the diagnosis of the last 12 months */
function subview(v) {
  $('ot-ahead').setAttribute('aria-selected', v === 'ahead'); $('ot-diag').setAttribute('aria-selected', v === 'diag');
  $('o-ahead').hidden = v !== 'ahead'; $('o-diag').hidden = v !== 'diag';
  if (v === 'diag' && !S.loaded.diag && S.F) { S.loaded.diag = 1; try { renderDiagnosis(); } catch (e) { S.loaded.diag = 0; console.error(e); } }
}
$('ot-ahead').addEventListener('click', () => subview('ahead')); $('ot-diag').addEventListener('click', () => subview('diag'));

/* ---------------- boot ---------------- */
async function boot() {
  S.meta = await api('/api/meta'); const saved = loadRules(); S.R = JSON.parse(JSON.stringify(S.meta.rules));
  Object.keys(S.R).forEach(k => { if (saved[k]) { if ('value' in saved[k]) S.R[k].value = saved[k].value; if ('on' in saved[k] && 'on' in S.R[k]) S.R[k].on = saved[k].on; } });
  $('asof').textContent = `Data to ${dlabel(S.meta.data_end)} · claims policy CO-POL-014`;
  await loadForward();
  const h = location.hash.slice(1); if (h === 'diagnosis') { show('outlook'); subview('diag'); } else show($(h) && $(h).classList.contains('tab') ? h : 'outlook');
}
async function loadForward() {
  busy('Running the forward branch…'); S.F = await api('/api/forward', {rules: rulesPayload()}); busy();
  S.radar = S.F.radar; renderHeader();
}
function renderHeader() {
  const h = S.F.headline; const ser = S.F.series; const rev = S.F.revenue.forecast; const lost = S.F.health.lost;
  $('lede').innerHTML = `Over the next 3 months the channel should sell about <b>${esc(inr(h.revenue_3m))}</b> at today's prices. <b>${esc(inr(h.rsl_90d))}</b> of C&amp;F stock falls below 60% shelf life in the same window, most of it at <b>${esc(CITY[h.worst_cnf] || h.worst_cnf)}</b>. Stock-outs cost <b>${esc(inr(h.lost_3m))}</b> of orders in the last 3 months.`;
  $('hero').innerHTML = [['Forecast revenue, next 3 months', inr(h.revenue_3m), 'sk', `${inr(h.revenue_12m)} over 12 months`, spark(rev.map(x => x.value), 'var(--sky)', 1)],
    ['Turns short-dated, next 90 days', inr(h.rsl_90d), 'bad', 'stock falling below 60% shelf life', spark(ser.map(x => x.rsl), 'var(--pink)', 1)],
    ['Projected write-off, 12 months', inr(h.writeoff_12m), h.writeoff_12m > 0 ? 'am' : 'ok', 'blocked 60 days before expiry', spark(ser.map(x => x.block), 'var(--amber)', 1)],
    ['Orders lost to stock-outs, 3 months', inr(h.lost_3m), 'bad', `${inr(h.lost_12m)} in 12 months`, spark(lost.map(x => x.value), 'var(--pink)', 1)]]
    .map(([k, v, c, s, sp]) => `<div class="hc"><div class="k">${esc(k)}</div><div class="v ${c}">${esc(v)}</div><div class="s">${esc(s)}</div>${sp}</div>`).join('');
}

/* ---------------- outlook ---------------- */
const sugCard = (x) => `<div class="sug"><div class="t"><span class="kind">${esc(x.kind)}</span>${esc(x.title)}</div><div class="val">${esc(inr(x.value))}<small>a year, est.</small></div><div class="d">${esc(x.detail)}</div><div class="w"><b>${esc(x.when)}</b> · Owner: ${esc(x.owner)} · Sized as ${esc(x.basis)}</div></div>`;
function renderOutlook() {
  const F = S.F, O = F.outlook, ser = F.series;
  barChart($('o-time'), {xs: O.months, xFmt: mlabel, yFmt: (v, t, lab) => t || lab ? inr(v) : v >= 1e5 ? num(v / 1e5, 0) + ' L' : num(v), stacks: [{name: 'Falls below 60% shelf life', color: 'var(--pink)', vals: ser.map(x => x.rsl)}, {name: 'Blocked, write-off', color: '#c2185b', vals: ser.map(x => x.block)}]});
  const k = S.radar.find(r => r.cnf === 'CF-E01'), l = S.radar.find(r => r.cnf === 'CF-N02'); const med = networkMedian();
  const sers = [...(k ? [{...k, color: 'var(--pink)'}] : []), ...(l ? [{...l, color: 'var(--amber)'}] : []), {...med, color: 'var(--sky)', dash: 1}];
  legend($('o-rlg'), sers.map(x => [`${ptName(x.cnf)}${x.total != null ? ' · ' + Math.round(x.total) : ''}`, x.color, x.dash])); radarChart($('o-radar'), sers);
  const R = F.revenue, hist = R.history.map(h => [h.month, h.value]); const pr = R.price_default.months;
  lineChart($('o-rev'), {xs: [...R.history.map(h => h.month), ...pr.map(m => m.month)], xFmt: mlabel, split: pr[0].month, yFmt: (v, t) => t ? inr(v) : num(v / 1e7, 0) + ' cr',
    series: [{name: 'Actual', color: '#fff', pts: hist}, {name: "Forecast at today's PTS", color: 'var(--sky)', w: 2.5, pts: [hist[hist.length - 1], ...pr.map(m => [m.month, m.base])]}, {name: 'With price scenario', color: 'var(--ok)', dash: 1, w: 2.5, pts: pr.map(m => [m.month, m.scen])}]});
  $('o-sug').innerHTML = F.suggestions.slice(0, 4).map(sugCard).join('');
}

/* ---------------- claim check ---------------- */
function checksHtml(checks) {
  return checks.map(k => `<div class="chk"><span class="ico ${esc(k.status)}">${k.status === 'pass' ? '✓' : k.status === 'reject' ? '✕' : k.status === 'flag' ? 'i' : '?'}</span><div><div class="d"><b>${esc(k.rule.replace(/_/g, ' '))}</b> – ${esc(k.detail)}</div><div class="c">${esc(k.clause)}${(k.evidence || []).length ? ' · ' + k.evidence.slice(0, 3).map(esc).join(', ') : ''}</div></div></div>`).join('');
}
const vcls = (v) => v === 'Reject' ? 'red' : /person/.test(v) ? 'amber' : /Pass|Ready/.test(v) ? 'green' : '';
function initClaim() {
  $('dl-stk').innerHTML = S.meta.stockists.map(s => `<option value="${esc(s.code)}">${esc(s.name)}, ${esc(s.city)}</option>`).join('');
  if (!$('nc-date').value) $('nc-date').value = S.meta.data_end;
  api('/api/emails').then(list => { $('em-pick').innerHTML = '<option value="">— choose an email —</option>' + list.map(e => `<option value="${esc(e.email_id)}">${esc(e.email_id)} · ${esc(e.received_date)} · ${esc(e.from_name)} – ${esc(e.subject)}</option>`).join(''); });
  loadRegister();
  if (window.SANKALP_START_CLAIM) { fillExample(window.SANKALP_START_CLAIM); $('nc').requestSubmit(); }
}
const EX = {dup: ['2026-10-15', 'STK0025', 'F2440122', 'Near expiry', 272, '', ''], ok: ['2026-10-16', 'STK0117', 'L2400579', 'Near expiry', 38, 'INV/S01/2507/044588', ''], late: ['2026-10-16', 'STK0074', 'E2400458', 'Expired', 66, 'INV/E01/2411/020064', '']};
function fillExample(k) { const e = EX[k]; ['nc-date', 'nc-stk', 'nc-batch', 'nc-type', 'nc-qty', 'nc-inv', 'nc-exp'].forEach((id, i) => { $(id).value = e[i]; }); }
document.querySelectorAll('[data-ex]').forEach(b => b.addEventListener('click', () => { fillExample(b.dataset.ex); $('nc').requestSubmit(); }));
$('nc').addEventListener('submit', async (e) => {
  e.preventDefault(); $('nc-go').disabled = true; $('nc-status').textContent = 'Checking against the policy, the batch master, sales and the register…';
  const claim = {claim_date: $('nc-date').value, stockist_code: $('nc-stk').value, batch_no: $('nc-batch').value, claim_type: $('nc-type').value, qty_claimed: $('nc-qty').value, original_invoice_ref: $('nc-inv').value, expiry_date_as_claimed: $('nc-exp').value || null};
  try {
    const d = await api('/api/claim', {claim, rules: rulesPayload()}); const r = d.result || {}; const c = d.claim_norm || {};
    $('nc-out').innerHTML = `<div class="banner ${vcls(d.verdict)}"><b class="v">${esc(d.verdict === 'Pass' ? 'Qualifies' : d.verdict)}</b>${esc(d.summary)}</div>` +
      (d.verdict !== 'Needs a person' || r.checks ? `<div class="figs">${figs([[r.value != null ? inr(r.value) : '—', 'sk', 'Claim value at PTS', r.product || ''], [num(r.supplied), '', 'Packs of this batch supplied to the stockist', 'Pfizer invoices incl. free'], [num(r.prior_qty), r.prior_qty ? 'am' : 'ok', 'Already claimed on this batch', 'earlier claims, not rejected'], [r.batch_expiry ? dlabel(r.batch_expiry) : '—', '', 'Batch expiry (master)', c.batch || '']])}</div>` : '') +
      `<div class="card">${checksHtml(d.checks || [])}${d.draft_reply ? `<p class="note" style="margin-top:10px"><b>Note for the desk:</b> ${esc(d.draft_reply)}</p>` : ''}<p class="meta">${d.seconds}s · graph path: ${esc(path(d))}</p></div>`;
    $('nc-status').textContent = '';
  } catch (err) { $('nc-status').textContent = 'Something went wrong: ' + err.message; } finally { $('nc-go').disabled = false; }
});
$('em').addEventListener('submit', async (e) => {
  e.preventDefault(); const body = $('em-body').value.trim(); const pasted = $('em-paste').open && body;
  const payload = pasted ? {email: {body, stockist_code: $('em-stk').value.trim(), received_date: $('em-date').value || null}} : {email_id: $('em-pick').value};
  if (!pasted && !payload.email_id) { $('em-status').textContent = 'Choose an email or paste one.'; return; }
  $('em-go').disabled = true; $('em-status').textContent = 'Reading the email and running the checks…';
  try {
    const d = await api('/api/check', payload); const lines = d.lines || [];
    $('em-out').innerHTML = `<div class="banner ${vcls(d.verdict)}"><b class="v">${esc(d.verdict)}</b>Next: ${esc(d.owner || '')}</div>${(d.flags || []).length ? `<ul class="flags">${d.flags.map(f => `<li>${esc(f)}</li>`).join('')}</ul>` : ''}` +
      (lines.length ? lines.map(l => `<div class="card block"><h3>${esc(l.as_written.product_text)} · batch ${esc(l.as_written.batch_no || 'none')} <span class="chip ${l.verdict === 'Reject' ? 'fail' : /person/.test(l.verdict) ? 'person' : 'pass'}">${esc(l.verdict)}</span></h3><p class="lbl">As written: ${esc(l.as_written.qty ?? '—')} ${esc(l.as_written.unit || '')}, expiry ${esc(l.as_written.expiry_text || '—')}, invoice ${esc(l.as_written.invoice_no || '—')}</p>${checksHtml(l.checks.map(c => ({...c, status: c.status === 'fail' ? 'reject' : c.status})))}</div>`).join('')
        : d.status ? d.status.map(s => `<p class="note">${esc(s.claim_no)}: ${s.found ? esc(s.status) + ' · ' + esc(s.source) : 'not in the claims register'}</p>`).join('') : '') +
      `<p class="note"><b>Note for the desk:</b> ${esc(d.draft_reply || 'Route to the team named above.')}</p><details><summary>Email as received</summary><pre class="box">${esc(d.email.body)}\n\nSource: ${esc(d.email.source)}</pre></details><p class="meta">Fields read by: ${esc(d.extracted_by)} · model calls ${d.usage?.calls ?? 0} · ${d.seconds}s · graph path: ${esc(path(d))}</p>`;
    $('em-status').textContent = '';
  } catch (err) { $('em-status').textContent = 'Something went wrong: ' + err.message; } finally { $('em-go').disabled = false; }
});
async function batchCheck(text, name) {
  $('bc-out').innerHTML = '<p class="status">Checking…</p>';
  try {
    const d = await api('/api/claims/batch', {csv: text, rules: rulesPayload()}); const res = d.results; const cnt = (v) => res.filter(r => r.verdict === v).length;
    $('bc-out').innerHTML = `<div class="count"><span>${res.length} checked${d.skipped_existing ? ` · ${d.skipped_existing} already in the register, skipped` : ''} · <span class="chip rej">Reject ${cnt('Reject')}</span> <span class="chip np">Needs a person ${cnt('Needs a person')}</span> <span class="chip ok">Pass ${cnt('Pass')}</span></span><button class="btn ghost" id="bc-dl" type="button">Download results (CSV)</button></div>
      <div class="tblbox scroll" style="max-height:360px"><table><thead><tr><th>Claim</th><th>Date</th><th>Stockist</th><th>Batch</th><th class="n">Qty</th><th>Verdict</th><th>Why</th><th>Source</th></tr></thead><tbody>${res.map(r => `<tr><td>${esc(r.claim_no)}</td><td>${esc(r.date || '—')}</td><td>${esc(r.stk)}</td><td>${esc(r.batch)}</td><td class="n">${num(r.qty)}</td><td><span class="chip ${chip(r.verdict)}">${esc(r.verdict)}</span></td><td class="f">${esc(r.checks.filter(x => x.status !== 'pass').map(x => x.detail).join(' · ') || 'All checks pass')}</td><td class="s">${esc(r.src)}</td></tr>`).join('')}</tbody></table></div>`;
    $('bc-dl').onclick = () => download('sankalp_claims_checked.csv', toCSV(res, [['claim_no', 'claim_no'], ['claim_date', 'date'], ['stockist_code', 'stk'], ['batch_no', 'batch'], ['qty', 'qty'], ['verdict', 'verdict'], ['reasons', r => r.checks.filter(x => x.status !== 'pass').map(x => `${x.detail} [${x.clause}]`).join(' | ')], ['source', 'src']]));
  } catch (err) { $('bc-out').innerHTML = `<p class="note warn">${esc(name)}: ${esc(err.message)}</p>`; }
}
$('bc-file').addEventListener('change', async (e) => { const f = e.target.files[0]; if (f) batchCheck(await f.text(), f.name); e.target.value = ''; });
$('bc-go').addEventListener('click', () => { const t = $('bc-txt').value.trim(); if (t) batchCheck(t, 'Pasted rows'); });
let regLast = null;
async function loadRegister() {
  try {
    const d = await api('/api/register', {rules: rulesPayload(), verdict: $('r-ver').value, status: $('r-st').value, rule: $('r-rule').value, q: $('r-q').value, limit: 300}); regLast = d;
    const sm = d.summary; $('r-figs').innerHTML = figs(['Reject', 'Needs a person', 'Pass'].map((v, i) => [num(sm[v].n), ['bad', 'am', 'ok'][i], v, `${num(sm[v].credited_n)} already credited · ${inr(sm[v].credited_value)}`]));
    const keep = $('r-rule').value; $('r-rule').innerHTML = '<option value="">Any</option>' + d.rules_seen.map(r => `<option value="${esc(r)}">${esc(r.replace(/_/g, ' '))}</option>`).join(''); $('r-rule').value = keep;
    $('r-count').textContent = `${num(d.count)} claims · ${inr(d.value)}${d.count > 300 ? ' · largest 300 shown' : ''}`;
    $('r-tbl').querySelector('tbody').innerHTML = d.rows.map(c => `<tr><td>${esc(c.claim_no)}</td><td>${esc(c.date)}</td><td>${esc(c.stk)}</td><td>${esc(c.batch)} <span class="lbl">${esc(c.sku)}</span></td><td>${esc(c.type)}</td><td class="n">${num(c.qty)}</td><td class="n">${c.value == null ? 'blank' : num(c.value)}</td><td>${esc(c.status)}</td><td><span class="chip ${chip(c.verdict)}">${esc(c.verdict)}</span></td><td class="f">${esc(c.checks.filter(x => x.status === 'reject' || x.status === 'person').map(x => x.detail).join(' · ') || '—')}</td><td class="s">${esc(c.src)}</td></tr>`).join('');
  } catch (err) { $('r-count').textContent = 'Register did not load: ' + err.message; }
}
['r-ver', 'r-st', 'r-rule'].forEach(id => $(id).addEventListener('change', loadRegister)); let rq; $('r-q').addEventListener('input', () => { clearTimeout(rq); rq = setTimeout(loadRegister, 350); });
$('r-dl').addEventListener('click', () => { if (regLast) download('sankalp_register_checked.csv', toCSV(regLast.rows, [['claim_no', 'claim_no'], ['claim_date', 'date'], ['stockist_code', 'stk'], ['batch_no', 'batch'], ['claim_type', 'type'], ['qty', 'qty'], ['value_inr', 'value'], ['status', 'status'], ['verdict', 'verdict'], ['reasons', r => r.checks.filter(x => x.status !== 'pass').map(x => `${x.detail} [${x.clause}]`).join(' | ')], ['source', 'src']])); });

/* ---------------- planner ---------------- */
function initPlanner() {
  $('p-cfa').innerHTML = '<option value="ALL">All C&amp;Fs</option>' + CFAS.map(c => `<option value="${esc(c)}">${esc(CITY[c])} (${esc(c)})</option>`).join(''); $('p-cfa').value = 'CF-N02';
  $('p-sku').innerHTML = '<option value="ALL">All SKUs</option>' + S.meta.skus.map(s => `<option value="${esc(s.code)}">${esc(s.code)} · ${esc(s.name)}</option>`).join(''); $('p-sku').value = 'PFL1002';
  drawExtra(); $('pf').requestSubmit();
}
$('p-g').addEventListener('input', () => { $('p-go').textContent = ($('p-g').value > 0 ? '+' : '') + $('p-g').value + '%'; });
document.querySelectorAll('#p-ex .chip-btn').forEach(b => b.addEventListener('click', () => { $('p-q').value = b.textContent; $('pf').requestSubmit(); }));
$('pf').addEventListener('submit', async (e) => {
  e.preventDefault(); const form = {cfa: $('p-cfa').value, sku: $('p-sku').value, horizon_months: +$('p-h').value, share_basis: $('p-sh').value, scheme: $('p-sc').value, demand_change_pct: +$('p-g').value};
  $('p-go-btn').disabled = true; $('p-status').textContent = $('p-q').value.trim() ? 'Reading your question and running the plan…' : 'Running the plan…';
  try { showPlan(await api('/api/plan', {question: $('p-q').value.trim(), form, extra: S.extra.flatMap(x => x.rows)})); $('p-status').textContent = ''; }
  catch (err) { $('p-status').textContent = 'Something went wrong: ' + err.message; } finally { $('p-go-btn').disabled = false; $('p-q').value = ''; }
});
function showPlan(d) {
  $('p-out').hidden = false; $('p-flags').innerHTML = (d.flags || []).map(f => `<li>${esc(f)}</li>`).join('');
  if (d.verdict !== 'Plan ready') { $('p-banner').className = 'banner amber'; $('p-banner').innerHTML = `<b class="v">${esc(d.verdict)}</b>${esc(d.summary)}`; $('p-figs').innerHTML = ''; $('p-chart').innerHTML = ''; $('p-tbl').querySelector('tbody').innerHTML = ''; $('p-cfa-wrap').hidden = true; $('p-meta').textContent = 'Graph path: ' + path(d); return; }
  const f = d.facts, p = d.params; $('p-cfa').value = p.cfa; $('p-sku').value = p.sku; $('p-h').value = String(p.horizon_months); $('p-sh').value = p.share_basis; $('p-sc').value = p.scheme; $('p-g').value = p.demand_change_pct; $('p-go').textContent = (p.demand_change_pct > 0 ? '+' : '') + p.demand_change_pct + '%';
  $('p-banner').className = 'banner'; $('p-banner').innerHTML = `<b class="v">${esc(f.selection)}</b>${esc(d.summary)}`;
  const gapBad = parseFloat(f.fy25_gap_pct) >= 10, shortM = +f.months_with_shortfall;
  $('p-figs').innerHTML = figs([[f.forecast_packs + ' packs', 'sk', 'Forecast, ' + f.months, f.forecast_value + ' at PTS'], [f.fy25_gap_packs + ' ' + f.fy25_gap_direction, gapBad ? (f.fy25_gap_direction === 'too few' ? 'am' : 'bad') : 'ok', "Today's FY25 split", f.fy25_gap_pct + ' off the forecast'],
    [num(d.table[0].dispatch) + ' packs', shortM ? 'bad' : 'ok', 'Dispatch in ' + mlabel(d.table[0].month), shortM ? `${shortM} month(s) with a shortfall` : 'no shortfall if the CDC ships to plan'], [f.expected_expiry_claims, p.scheme === 'keep' ? 'am' : 'ok', 'Expected expiry claims, portfolio', p.scheme === 'keep' ? 'schemes as today' : `vs ${f.expected_expiry_claims_if_kept} if kept as today`]]);
  const hm = d.history.map(h => h.month), fm = d.table.map(t => t.month); const last = d.history[d.history.length - 1];
  lineChart($('p-chart'), {xs: [...hm, ...fm], xFmt: mlabel, split: fm[0], yFmt: (v, t) => t ? num(v) + ' packs' : v >= 1e6 ? num(v / 1e6, 1) + 'M' : v >= 1000 ? num(v / 1000, 0) + 'k' : num(v),
    bars: {name: 'Planned dispatch', color: 'var(--amber)', pts: d.table.map(t => [t.month, t.dispatch])},
    series: [{name: 'Ordered', color: '#fff', pts: d.history.map(h => [h.month, h.ordered])}, {name: 'Invoiced', color: 'var(--sky)', pts: d.history.map(h => [h.month, h.invoiced])}, {name: 'Forecast', color: 'var(--pink)', dash: 1, w: 2.5, pts: [...(last ? [[last.month, last.ordered]] : []), ...d.table.map(t => [t.month, t.forecast])]}, {name: 'FY25 split', color: 'var(--g2)', dash: 1, pts: d.table.map(t => [t.month, t.fy25_split])}]});
  if (p.cfa === 'ALL' && d.by_cfa.length > 1) { const mx = Math.max(...d.by_cfa.flatMap(r => [r.forecast, r.fy25]), 1); $('p-cfa-wrap').hidden = false;
    $('p-cfa-bars').innerHTML = d.by_cfa.sort((a, b) => b.forecast - a.forecast).map(r => { const g = r.fy25 - r.forecast; return `<div class="hbar"><div>${esc(r.cfa)}</div><div class="t"><i style="width:${(r.forecast / mx * 100).toFixed(1)}%;background:var(--pink)"></i><i class="b2" style="width:${(r.fy25 / mx * 100).toFixed(1)}%"></i></div><div class="vv">${num(r.forecast)} <span style="color:${Math.abs(g) / Math.max(r.forecast, 1) < .05 ? 'var(--mute)' : g > 0 ? 'var(--pink)' : 'var(--amber)'}">${g > 0 ? '+' : ''}${num(g)}</span></div></div>`; }).join('') + '<p class="src">Bar: forecast. Thin line: what FY25 shares would send. Pink number: FY25 sends too much; amber: too little.</p>';
  } else $('p-cfa-wrap').hidden = true;
  $('p-tbl').querySelector('tbody').innerHTML = d.table.map(r => `<tr><td>${esc(mlabel(r.month))}</td><td class="n">${num(r.forecast)}</td><td class="n">${num(r.fy25_split)}</td><td class="n">${num(r.opening)}</td><td class="n" style="color:var(--amber)">${num(r.dispatch)}</td><td class="n">${num(r.closing)}</td><td class="n" style="color:${r.shortfall > .5 ? 'var(--pink)' : 'inherit'}">${r.shortfall > .5 ? num(r.shortfall) : '—'}</td></tr>`).join('');
  $('p-meta').textContent = `Settings read by: ${d.parsed_by} · summary by: ${d.explained_by} · model calls ${d.usage?.calls ?? 0} · ${d.seconds}s · opening stock from the ${d.snapshot} snapshot · back-test ${f.backtest_quarter}: national ${f.national_error}, FY25 split ${f.fy25_split_error}, refreshed ${f.refreshed_split_error} · graph path: ${path(d)}`;
}
function drawExtra() {
  const box = $('p-extra'); if (!box) return;
  box.innerHTML = S.extra.length ? `<div class="card block"><h3>Scenarios added to this plan</h3>${S.extra.map((o, i) => `<div class="count" style="border-top:1px solid var(--rule);padding-top:8px"><span><b>${esc(o.name)}</b> · ${esc(o.desc)} · ${esc(inr(o.total))} in 12 months</span><button class="btn ghost" data-rx="${i}" type="button">Remove</button></div>`).join('')}</div>` : '';
  box.querySelectorAll('[data-rx]').forEach(b => b.addEventListener('click', () => { S.extra.splice(+b.dataset.rx, 1); drawExtra(); drawOutletList(); if (S.loaded.planner) $('pf').requestSubmit(); }));
}

/* ---------------- expiry radar ---------------- */
const SHOW = {};
function outlookSeries(f) { const O = S.F.outlook; const ev = O.events.filter(f || (() => true)); return O.months.map(m => ({month: m, rsl: ev.filter(e => e.rslMonth === m && e.rslQty > 0).reduce((a, e) => a + e.rslValue, 0), block: ev.filter(e => e.blockMonth === m && e.blockQty > 0).reduce((a, e) => a + e.blockValue, 0)})); }
S.pick = null;
function renderRadar() {
  const pts = S.radar.map(r => r.cnf); if (!S.pick) S.pick = new Set(pts.filter(c => c === 'CF-E01' || c === 'CF-N02' || /^CDC/.test(c)));
  $('rd-pick').innerHTML = pts.map((c, i) => `<label><input type="checkbox" value="${esc(c)}" ${S.pick.has(c) ? 'checked' : ''}><span style="color:${ptColor(c, i)}">●</span> ${esc(ptName(c))}</label>`).join('') + `<label><input type="checkbox" value="__med" ${S.pick.has('__med') ? 'checked' : ''}><span style="color:var(--sky)">◌</span> Network median</label>`;
  $('rd-pick').querySelectorAll('input').forEach(el => el.addEventListener('change', () => { el.checked ? S.pick.add(el.value) : S.pick.delete(el.value); drawRadarPick(); }));
  $('rd-tbl').querySelector('tbody').innerHTML = [...S.radar].sort((a, b) => b.total - a.total).map((r, i) => `<tr><td><span style="color:${ptColor(r.cnf, i)}">●</span> ${esc(ptName(r.cnf))}</td><td class="n"><b>${Math.round(r.total)}</b></td><td class="n">${num(r.raw.overstock, 1)}</td><td class="n">${pct(r.raw.shortDated, 0)}</td><td class="n">${pct(r.raw.fefo, 0)}</td><td class="n">${pct(r.raw.writeOff, 1)}</td><td class="n">${pct(r.raw.stockOut, 0)}</td><td class="n">${num(r.raw.ageing, 1)}</td></tr>`).join('');
  fillSel($('rd-cfa'), [['', 'All stock points'], ...pts.map(c => [c, ptName(c)])], $('rd-cfa').value || 'CF-E01');
  drawRadarPick(); drawRadarDetail(); drawCentres();
}
function drawRadarPick() { const sers = S.radar.filter(r => S.pick.has(r.cnf)).map((r, i) => ({...r, color: ptColor(r.cnf, i)})); if (S.pick.has('__med')) sers.push({...networkMedian(), color: 'var(--sky)', dash: 1}); radarChart($('rd-radar'), sers); }
function drawRadarDetail() {
  const O = S.F.outlook; const c = $('rd-cfa').value, m = $('rd-m').value; const f = (e) => !c || e.cnf === c; const ser = outlookSeries(f);
  $('rd-h').textContent = `${c ? ptName(c) : 'All stock points'}: ${m === 'rsl' ? 'stock falling below 60% shelf life' : 'stock blocked for write-off'}, by month`;
  barChart($('rd-time'), {xs: O.months, xFmt: mlabel, yFmt: (v, t, lab) => t || lab ? inr(v) : v >= 1e5 ? num(v / 1e5, 0) + ' L' : num(v), stacks: [{name: m === 'rsl' ? 'Below 60% shelf life' : 'Blocked', color: m === 'rsl' ? 'var(--pink)' : '#c2185b', vals: ser.map(x => x[m])}]});
  const ev = O.events.filter(f); const key = m === 'rsl' ? 'rslMonth' : 'blockMonth', vk = m === 'rsl' ? 'rslValue' : 'blockValue', qk = m === 'rsl' ? 'rslQty' : 'blockQty';
  const bySku = new Map(); ev.forEach(e => { if (!(e[qk] > 0) || !O.months.includes(e[key])) return; const r = bySku.get(e.sku) || {sku: e.sku, product: e.product, v: {}}; r.v[e[key]] = (r.v[e[key]] || 0) + e[vk]; bySku.set(e.sku, r); });
  const rows = [...bySku.values()].map(r => ({...r, tot: Object.values(r.v).reduce((a, b) => a + b, 0)})).sort((a, b) => b.tot - a.tot); const mx = Math.max(1, ...rows.flatMap(r => Object.values(r.v)));
  $('rd-heat').innerHTML = `<thead><tr><th>SKU</th>${O.months.map(x => `<th class="n">${esc(mlabel(x))}</th>`).join('')}<th class="n">Total</th></tr></thead><tbody>` + (rows.length ? rows.map(r => `<tr><td style="text-align:left;white-space:normal">${esc(r.sku)} <span class="lbl">${esc(r.product)}</span></td>${O.months.map(x => { const v = r.v[x] || 0; return `<td class="${v ? '' : 'h0'}" style="background:${v ? `rgba(255,92,138,${(0.12 + 0.75 * v / mx).toFixed(2)})` : 'transparent'}">${v ? num(v / 1e5, 1) : '·'}</td>`; }).join('')}<td><b>${num(r.tot / 1e5, 1)}</b></td></tr>`).join('') : '<tr><td colspan="14" style="text-align:left">Nothing projected in the next 12 months for this choice.</td></tr>') + '</tbody>';
  const bt = ev.filter(e => e[qk] > 0).sort((a, b) => (a[key] < b[key] ? -1 : a[key] > b[key] ? 1 : b[vk] - a[vk]));
  $('rd-count').textContent = `${bt.length} batches · ${inr(bt.reduce((a, e) => a + e[vk], 0))} projected on hand when they cross the line`;
  $('rd-bt').querySelector('tbody').innerHTML = bt.slice(0, 250).map(e => `<tr><td>${esc(ptName(e.cnf))}</td><td>${esc(e.sku)}</td><td>${esc(e.batch)}</td><td>${esc(e.exp)}</td><td class="n">${num(e.qty)}</td><td class="n" style="color:${e.rslNow < 60 ? 'var(--pink)' : 'inherit'}">${pct(e.rslNow, 0)}</td><td>${e.rslMonth <= O.m0 ? '<span class="chip rej">already</span>' : esc(mlabel(e.rslMonth))}</td><td class="n">${num(e.rslQty)}</td><td class="n">${esc(inr(e.rslValue))}</td><td class="n">${e.blockValue ? esc(inr(e.blockValue)) : '—'}</td><td>${esc(e.picking)}</td><td class="s">${esc(e.src)}</td></tr>`).join('');
  $('rd-dl').onclick = () => download('sankalp_expiry_radar.csv', toCSV(bt, [['stock_point', 'cnf'], ['sku_code', 'sku'], ['product', 'product'], ['batch_no', 'batch'], ['expiry', 'exp'], ['on_hand', 'qty'], ['shelf_life_now_pct', r => r.rslNow.toFixed(0)], ['below_60pct_month', 'rslMonth'], ['packs_then', r => Math.round(r.rslQty)], ['value_then_inr', r => Math.round(r.rslValue)], ['blocked_month', 'blockMonth'], ['write_off_inr', r => Math.round(r.blockValue)], ['picking', 'picking'], ['source', 'src']]));
}
$('rd-cfa').addEventListener('change', drawRadarDetail); $('rd-m').addEventListener('change', drawRadarDetail);
const BUCKETS = ['Below 60% shelf life now', 'Falls below within 3 months', 'Falls below in 3–6 months', 'Healthy beyond 6 months']; const CTYPES = ['Near expiry', 'Expired', 'Breakage in transit', 'Short supply'];
S.dsCfa = null;
function drawCentres() {
  const C = S.F.centres; const tas = [...new Set(C.flatMap(c => Object.keys(c.demand)))].sort(); taColor = Object.fromEntries(tas.map((t, i) => [t, TA_COL[i % TA_COL.length]]));
  $('dc-legend').innerHTML = `<div class="dleg"><h3>Stock by shelf life left</h3>${BUCKETS.map((b, i) => `<span><i style="background:${SB_COL[i]}"></i>${esc(b)}</span>`).join('')}</div><div class="dleg"><h3>Claims, last 12 months</h3>${CTYPES.map(t => `<span><i style="background:${CT_COL[t]}"></i>${esc(t)}</span>`).join('')}</div><div class="dleg"><h3>Demand, last 12 months</h3>${tas.map(t => `<span><i style="background:${taColor[t]}"></i>${esc(t)}</span>`).join('')}</div>`;
  const atRisk = (c) => c.stock[0] + c.stock[1] + c.stock[2];
  $('dc-net').innerHTML = [['Stock below or reaching 60% shelf life in 6 months', C.map((c, i) => ({label: ptName(c.cnf), v: atRisk(c), color: ptColor(c.cnf, i)}))], ['Claims, last 12 months', C.map((c, i) => ({label: ptName(c.cnf), v: c.claimTotal, color: ptColor(c.cnf, i)}))], ['Demand ordered, last 12 months', C.map((c, i) => ({label: ptName(c.cnf), v: c.ordered, color: ptColor(c.cnf, i)}))]]
    .map(([t, sl]) => { const tot = sl.reduce((a, s) => a + s.v, 0); const top = [...sl].sort((a, b) => b.v - a.v)[0] || {}; return `<div class="dn">${donut(sl, shortInr(tot), 'all centres')}<div class="c">${esc(t)}<br><b>${esc(top.label || '—')}</b> largest, ${pct(tot ? top.v / tot * 100 : 0, 0)}</div><div class="dleg" style="margin-top:4px">${sl.map(s => `<span><i style="background:${s.color}"></i>${esc(s.label)} ${pct(tot ? s.v / tot * 100 : 0, 0)}</span>`).join('')}</div></div>`; }).join('');
  if (!S.dsCfa) S.dsCfa = 'CF-E01';
  $('dc-cards').innerHTML = C.map((c, i) => { const rd = S.radar.find(r => r.cnf === c.cnf); const st = c.stockTotal || 1; const topTa = Object.entries(c.demand).sort((a, b) => b[1] - a[1])[0] || ['—', 0];
    return `<div class="dc ${c.cnf === S.dsCfa ? 'on' : ''}" data-c="${esc(c.cnf)}" tabindex="0" role="button" aria-label="Show distributors of ${esc(ptName(c.cnf))}"><h3><span><span style="color:${ptColor(c.cnf, i)}">●</span> ${esc(ptName(c.cnf))} <span class="lbl">${esc(c.cnf)}</span></span>${rd ? `<span class="chip ${rd.total > 50 ? 'rej' : rd.total > 25 ? 'np' : 'ok'}">risk ${Math.round(rd.total)}</span>` : ''}</h3>
      <div class="dnuts"><div class="dn">${donut(c.stock.map((v, j) => ({label: BUCKETS[j], v, color: SB_COL[j]})), shortInr(c.stockTotal), 'stock')}<div class="c"><b>${pct((c.stock[0] + c.stock[1] + c.stock[2]) / st * 100, 0)}</b> short-dated within 6 m</div></div>
        <div class="dn">${donut(CTYPES.map(t => ({label: t, v: c.claims[t] || 0, color: CT_COL[t]})), shortInr(c.claimTotal), `${num(c.claimN)} claims`)}<div class="c"><b>${pct(c.claimTotal ? c.claimReject / c.claimTotal * 100 : 0, 0)}</b> would be rejected</div></div>
        <div class="dn">${donut(Object.entries(c.demand).sort((a, b) => b[1] - a[1]).map(([t, v]) => ({label: t, v, color: taColor[t]})), shortInr(c.ordered), 'ordered')}<div class="c"><b>${pct(c.ordered ? c.lost / c.ordered * 100 : 0, 0)}</b> lost to stock-outs · top: ${esc(topTa[0])}</div></div></div></div>`; }).join('');
  $('dc-cards').querySelectorAll('.dc').forEach(el => { const go = () => { S.dsCfa = el.dataset.c; $('ds-cfa').value = S.dsCfa; drawCentres(); $('ds-h').scrollIntoView({behavior: 'smooth', block: 'start'}); }; el.addEventListener('click', go); el.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go(); } }); });
  fillSel($('ds-cfa'), C.map(c => [c.cnf, `${ptName(c.cnf)} (${c.cnf})`]), S.dsCfa); drawDistributors();
}
let distCache = {};
async function drawDistributors() {
  const c = $('ds-cfa').value || S.dsCfa; S.dsCfa = c; const q = $('ds-q').value.trim().toLowerCase();
  if (!distCache[c]) { $('ds-count').textContent = 'Loading…'; distCache[c] = (await api('/api/distributors?cnf=' + encodeURIComponent(c), {rules: rulesPayload()})).rows; }
  const all = distCache[c]; const rows = all.filter(d => !q || (d.code + ' ' + d.name + ' ' + d.city).toLowerCase().includes(q));
  $('ds-h').textContent = `Distributors served by ${ptName(c)} (${all.length})`;
  $('ds-count').textContent = `${rows.length} distributors · purchases ${inr(rows.reduce((a, d) => a + d.purchases, 0))} · lost to stock-outs ${inr(rows.reduce((a, d) => a + d.lost, 0))} · claims ${inr(rows.reduce((a, d) => a + d.claims, 0))}`;
  $('ds-tbl').querySelector('tbody').innerHTML = rows.map(d => `<tr><td>${esc(d.code)} ${esc(d.name)}${d.appointed ? ` <span class="chip info">new ${esc(String(d.appointed).slice(0, 10))}</span>` : ''}</td><td>${esc(d.city || '—')}</td><td class="n">${esc(inr(d.purchases))}</td><td class="n">${pct(d.share)}</td><td class="n" style="color:${d.fill != null && d.fill < 80 ? 'var(--pink)' : 'inherit'}">${d.fill == null ? '—' : pct(d.fill, 0)}</td><td class="n">${d.lost ? esc(inr(d.lost)) : '—'}</td><td class="n">${d.claims ? `${esc(inr(d.claims))} <span class="lbl">(${d.claimN})</span>` : '—'}</td><td class="n" style="color:${d.claimRate > 5 ? 'var(--pink)' : 'inherit'}">${d.claimRate == null ? '—' : pct(d.claimRate)}</td><td>${d.reject ? `<span class="chip rej">${d.reject} reject</span> ` : ''}${d.person ? `<span class="chip np">${d.person} check</span>` : ''}${!d.reject && !d.person ? '—' : ''}</td><td>${d.dno ? `<span class="chip rej">${d.dno} SKU${d.dno > 1 ? 's' : ''} no scheme</span>` : d.check ? `<span class="chip np">${d.check} RSM check</span>` : '<span class="chip ok">offer</span>'}</td><td>${esc(d.lastOrder || '—')}</td><td class="s">${esc(d.src)}</td></tr>`).join('');
  $('ds-dl').onclick = () => download(`sankalp_distributors_${c}.csv`, toCSV(rows, [['stockist_code', 'code'], ['name', 'name'], ['city', 'city'], ['purchases_12m_inr', r => Math.round(r.purchases)], ['share_pct', r => r.share.toFixed(1)], ['fill_rate_pct', r => r.fill == null ? '' : r.fill.toFixed(1)], ['lost_to_stockouts_inr', r => Math.round(r.lost)], ['claims_12m_inr', r => Math.round(r.claims)], ['claims_count', 'claimN'], ['claims_reject', 'reject'], ['claims_needs_person', 'person'], ['scheme_do_not_offer_skus', 'dno'], ['last_order', 'lastOrder'], ['source', 'src']]));
}
$('ds-cfa').addEventListener('change', () => { S.dsCfa = $('ds-cfa').value; drawCentres(); }); $('ds-q').addEventListener('input', () => drawDistributors());

/* ---------------- revenue & growth ---------------- */
const sugList = () => S.F.suggestions.map(sugCard).join('');
const priceOv = {};
function renderGrowth() {
  const end = S.meta.data_end; if (!$('g-e').value) $('g-e').value = `${+end.slice(5, 7) >= 4 ? +end.slice(0, 4) + 1 : end.slice(0, 4)}-04`; $('g-s').value = 0.64956;
  drawPrice();
  const qn = ['Apr–Jun', 'Jul–Sep', 'Oct–Dec', 'Jan–Mar']; const seas = S.F.seasons; const mxL = Math.max(1, ...seas.flatMap(s => s.lost));
  $('s-heat').innerHTML = `<thead><tr><th>Therapy area</th>${qn.map(q => `<th class="n">${q} demand</th>`).join('')}${qn.map(q => `<th class="n">${q} lost, ₹ L</th>`).join('')}</tr></thead><tbody>` + seas.map(s => `<tr><td style="text-align:left">${esc(s.ta)}</td>${s.index.map((v, i) => `<td style="background:${v >= 1 ? `rgba(111,227,181,${Math.min(.75, (v - 1) * 3).toFixed(2)})` : `rgba(143,211,255,${Math.min(.35, (1 - v) * 2).toFixed(2)})`};${i === s.peakQ - 1 ? 'font-weight:700' : ''}">${v >= 1 ? '+' : ''}${((v - 1) * 100).toFixed(0)}%</td>`).join('')}${s.lost.map(v => `<td class="${v ? '' : 'h0'}" style="background:${v ? `rgba(255,92,138,${(0.1 + 0.6 * v / mxL).toFixed(2)})` : 'transparent'}">${v ? num(v / 1e5, 1) : '·'}</td>`).join('')}</tr>`).join('') + '</tbody>';
  $('s-sug').innerHTML = sugList();
  fillSel($('no-cfa'), CFAS.map(c => [c, `${CITY[c]} (${c})`]), $('no-cfa').value || 'CF-N02'); const st = `${end.slice(0, 4)}-${end.slice(5, 7)}`; const st2 = (() => { let y = +st.slice(0, 4), m = +st.slice(5, 7) + 2; if (m > 12) { m -= 12; y++; } return `${y}-${String(m).padStart(2, '0')}`; })();
  ['no-start', 'ep-start', 'mr-start'].forEach(id => { if (!$(id).value) $(id).value = st2; });
  const chk = (id, on) => { $(id).innerHTML = S.meta.tas.map(t => `<label><input type="checkbox" value="${esc(t)}" ${on.includes(t) ? 'checked' : ''}>${esc(t)}</label>`).join(''); };
  chk('ep-tas', ['Cardio-metabolic', 'Central nervous system', 'Vitamins and nutrition', 'Gastro']); chk('mr-tas', ['Anti-infectives', 'Respiratory']);
  fillSel($('ep-cfa'), CFAS.map(c => [c, `${CITY[c]} (${c})`]), 'CF-W01'); fillSel($('mr-cfa'), CFAS.map(c => [c, `${CITY[c]} (${c})`]), 'CF-N02');
  $('no-hint').textContent = 'Leave the monthly value blank to start from the C&F’s median stockist (100% for a new stockist, 30% for a hospital account, 10% for a medical store) – an assumption to replace with your estimate. Ramp-up follows the stockists appointed in UP since Nov 2025.';
  drawOutletList();
}
async function drawPrice() {
  $('g-elo').textContent = (+$('g-el').value).toFixed(1);
  let d; try { d = await api('/api/scenario', {scenario: {kind: 'price', sched_pct: +$('g-s').value, non_sched_pct: +$('g-n').value, effective: $('g-e').value, elasticity: +$('g-el').value, override: priceOv}}); } catch (err) { $('g-warn').innerHTML = `<p class="note warn">${esc(err.message)}</p>`; return; } const r = d.result;
  $('g-figs').innerHTML = figs([[inr(r.base), 'sk', "12-month revenue at today's PTS", 'next 12 months'], [inr(r.scen), 'ok', 'With the price rise', 'from ' + r.effective], [inr(r.scen - r.base), r.scen >= r.base ? 'ok' : 'bad', 'Uplift in the 12 months', pct((r.scen / r.base - 1) * 100, 2) + ' of revenue'], [String(r.breaches.length), r.breaches.length ? 'bad' : 'ok', 'SKUs above the legal limit', r.breaches.length ? 'see below' : 'within DPCO limits']]);
  $('g-warn').innerHTML = r.breaches.length ? `<p class="note bad">${r.breaches.length} SKU(s) above the limit: ${r.breaches.slice(0, 8).map(b => `<b>${esc(b.sku)}</b> ${pct(b.pct, 2)} (${b.sched ? 'scheduled, WPI limit ' + pct(r.wpi_last_pct, 5) : 'non-scheduled, 10% limit'})`).join(', ')}. ${esc(r.wpi_note)}.</p>` : `<p class="note">Scheduled limit used: ${pct(r.wpi_last_pct, 5)} (${esc(r.wpi_note)}). ${esc(d.summary)}</p>`;
  lineChart($('g-ch'), {xs: r.months.map(m => m.month), xFmt: mlabel, yFmt: (v, t) => t ? inr(v) : num(v / 1e7, 0) + ' cr', series: [{name: "At today's PTS", color: 'var(--sky)', w: 2.5, pts: r.months.map(m => [m.month, m.base])}, {name: 'With the rise', color: 'var(--ok)', dash: 1, w: 2.5, pts: r.months.map(m => [m.month, m.scen])}]});
  $('g-tbl').querySelector('tbody').innerHTML = r.skus.map(k => `<tr><td>${esc(k.sku)} <span class="lbl">${esc(k.product)}</span></td><td class="f" style="min-width:8em">${esc(k.ta)}</td><td>${k.sched ? '<span class="chip info">NLEM</span>' : '—'}</td><td class="n">₹${num(k.pts, 2)}</td><td class="n"><input class="mini" type="number" step="0.1" min="0" data-sku="${esc(k.sku)}" value="${priceOv[k.sku] != null ? esc(priceOv[k.sku]) : ''}" placeholder="${esc(+k.pct.toFixed(3))}" aria-label="% rise for ${esc(k.sku)}" style="${k.breach ? 'border-color:var(--pink)' : ''}"></td><td class="n">₹${num(k.newPts, 2)}</td><td class="n">${esc(inr(k.base))}</td><td class="n">${esc(inr(k.scen))}</td><td class="n" style="color:var(--ok)">${esc(inr(k.uplift))}</td></tr>`).join('');
  $('g-tbl').querySelectorAll('input[data-sku]').forEach(el => el.addEventListener('change', () => { const v = el.value.trim(); if (v === '') delete priceOv[el.dataset.sku]; else priceOv[el.dataset.sku] = Math.max(0, +v); drawPrice(); }));
  $('g-dl').onclick = () => download('sankalp_price_scenario.csv', toCSV(r.skus, [['sku_code', 'sku'], ['product', 'product'], ['therapy_area', 'ta'], ['nlem_scheduled', k => k.sched ? 'Y' : 'N'], ['pts_now', 'pts'], ['rise_pct', 'pct'], ['new_pts', k => k.newPts.toFixed(2)], ['revenue_12m_now', k => Math.round(k.base)], ['revenue_12m_with_rise', k => Math.round(k.scen)], ['uplift', k => Math.round(k.uplift)], ['above_legal_limit', k => k.breach ? 'yes' : '']]));
}
['g-s', 'g-n', 'g-e', 'g-el'].forEach(id => $(id).addEventListener('change', drawPrice)); $('g-el').addEventListener('input', () => { $('g-elo').textContent = (+$('g-el').value).toFixed(1); });
$('g-reset').addEventListener('click', () => { Object.keys(priceOv).forEach(k => delete priceOv[k]); drawPrice(); });
const checked = (id) => [...document.querySelectorAll(`#${id} input:checked`)].map(i => i.value);
let last = {};
function scenarioView(id, d, extraHtml) {
  const r = d.result; const out = (r.out_of_stock || []);
  $(id + '-out').innerHTML = `<div class="banner green" style="margin-top:14px">${esc(d.summary)}</div>` + (extraHtml || '') + (out.length ? `<p class="note bad">${out.length} of these SKUs are at zero at the C&amp;F today (${out.slice(0, 8).map(esc).join(', ')}${out.length > 8 ? '…' : ''}): raise allocation first, or the lines are cancelled (SC-AGR-CF-003 Sch.2 §2.4).</p>` : '') +
    `<div class="fig sm" id="${id}-ch" role="img" aria-label="Monthly revenue of this scenario"></div><p class="meta">${d.seconds}s · graph path: ${esc(path(d))}</p>`;
  barChart($(id + '-ch'), {xs: r.months.map(m => m.month), xFmt: mlabel, yFmt: (v, t, lab) => t || lab ? inr(v) : num(v / 1e5, 1) + ' L', stacks: [{name: 'Revenue', color: 'var(--ok)', vals: r.months.map(m => Math.max(0, m.value))}]});
}
$('no').addEventListener('submit', (e) => { e.preventDefault(); run_no(e).catch(err => { $('no-out').innerHTML = `<p class="note warn">${esc(err.message)}</p>`; }); });
async function run_no(e) {
  e.preventDefault(); const v = $('no-val').value.trim();
  const d = await api('/api/scenario', {scenario: {kind: 'outlet', type: $('no-type').value, cnf: $('no-cfa').value, start: $('no-start').value, monthly: v === '' ? null : +v}}); const r = d.result;
  last.no = {name: $('no-name').value.trim() || ({stockist: 'New stockist', hospital: 'New hospital account', store: 'New medical store'})[$('no-type').value] + ', ' + CITY[r.cnf], desc: `${CITY[r.cnf]}, ${inr(r.monthly)} a month at run-rate`, total: r.total, rows: r.rows};
  scenarioView('no', d, `<div class="figs">${figs([[inr(r.total), 'ok', 'Revenue, first 12 months', 'at PTS'], [inr(r.monthly), 'sk', 'Monthly at run-rate', v === '' ? `${Math.round(r.type_share * 100)}% of median stockist (${inr(r.median_stockist)})` : 'your estimate'], [String(r.out_of_stock.length), r.out_of_stock.length ? 'bad' : 'ok', 'SKUs out of stock at the C&F now', r.out_of_stock.length ? 'raise allocation first' : 'C&F can supply']])}</div>`);
  $('no-add').disabled = false;
}
$('ep').addEventListener('submit', (e) => { e.preventDefault(); run_ep(e).catch(err => { $('ep-out').innerHTML = `<p class="note warn">${esc(err.message)}</p>`; }); });
async function run_ep(e) {
  e.preventDefault(); const tas = checked('ep-tas'); if (!tas.length) { $('ep-out').innerHTML = '<p class="note warn">Pick at least one therapy area.</p>'; return; }
  const d = await api('/api/scenario', {scenario: {kind: 'epharmacy', cnf: $('ep-cfa').value, tas, share_pct: +$('ep-share').value, cannibal_pct: +$('ep-can').value, start: $('ep-start').value, ramp_months: +$('ep-ramp').value}}); const r = d.result;
  last.ep = {name: `E-pharmacy via ${CITY[r.cnf]}`, desc: `${$('ep-share').value}% extra demand, ${$('ep-can').value}% from stockists`, total: r.total, rows: r.rows};
  scenarioView('ep', d, `<div class="figs">${figs([[inr(r.total), r.total >= 0 ? 'ok' : 'bad', 'Net new revenue, 12 months', 'after volume moved'], [inr(r.gross), 'sk', 'Billed via ' + CITY[r.cnf], inr(r.moved) + ' moves from other stockists'], [inr(r.expiry), 'am', 'Extra expiry claims, est.', `at ${pct(r.baseRate * 100, 2)} never-schemed rate`]])}</div>`);
  $('ep-add').disabled = false;
}
$('mr').addEventListener('submit', (e) => { e.preventDefault(); run_mr(e).catch(err => { $('mr-out').innerHTML = `<p class="note warn">${esc(err.message)}</p>`; }); });
async function run_mr(e) {
  e.preventDefault(); const tas = checked('mr-tas'); if (!tas.length) { $('mr-out').innerHTML = '<p class="note warn">Pick at least one therapy area.</p>'; return; }
  const d = await api('/api/scenario', {scenario: {kind: 'medrep', cnf: $('mr-cfa').value, tas, uplift_pct: +$('mr-up').value, ramp_months: +$('mr-ramp').value, cost_per_month: +$('mr-cost').value, start: $('mr-start').value}}); const r = d.result;
  last.mr = {name: `Medical rep in ${CITY[r.cnf]}`, desc: `${$('mr-up').value}% Rx uplift, ${inr(+$('mr-cost').value)} a month`, total: r.total, rows: r.rows};
  scenarioView('mr', d, `<div class="figs">${figs([[inr(r.total), 'ok', 'Extra revenue, 12 months', 'at PTS'], [inr(r.cost), '', 'Cost, 12 months', r.ratio ? num(r.ratio, 1) + '× revenue to cost' : ''], [pct(r.breakevenPct, 2), 'sk', 'Uplift needed to cover cost', `on ${inr(r.baseMonthly)} a month`]])}</div>` + (r.lost_share > .1 ? `<p class="note bad">${esc(CITY[r.cnf])} already loses ${pct(r.lost_share * 100, 0)} of orders to stock-outs: raise its allocation first (Planner).</p>` : ''));
  $('mr-add').disabled = false;
}
function addToPlan(k, btn) { if (!last[k]) return; S.extra.push(last[k]); last[k] = null; btn.disabled = true; drawOutletList(); drawExtra(); if (S.loaded.planner) $('pf').requestSubmit(); }
$('no-add').addEventListener('click', () => addToPlan('no', $('no-add'))); $('ep-add').addEventListener('click', () => addToPlan('ep', $('ep-add'))); $('mr-add').addEventListener('click', () => addToPlan('mr', $('mr-add')));
function drawOutletList() { $('no-list').innerHTML = S.extra.length ? `<div class="card" style="margin-top:14px"><h3>In the Planner now</h3>${S.extra.map(o => `<p class="lbl">${esc(o.name)} · ${esc(o.desc)} · ${esc(inr(o.total))} in 12 months</p>`).join('')}<p class="src">Open the Planner to see them in the forecast and dispatch plan.</p></div>` : ''; }

/* ---------------- monthly ---------------- */
const SECTIONS = [
  ['dispatch', 'blue', s => `${num(s.count)} lines`, s => `${inr(s.value_inr)} · ${s.from_zero} to C&Fs at zero stock`, [['C&F', 'cfa'], ['SKU', 'sku'], ['Stock now', 'stock_now', 1], ['Forecast / month', 'forecast_per_month', 1], ['Dispatch', 'dispatch', 1], ['₹', 'value_inr', 2]]],
  ['hold', 'amber', s => `${num(s.count)} lines`, s => `${inr(s.value_inr)} above the 2-month norm`, [['C&F', 'cfa'], ['SKU', 'sku'], ['On hand', 'on_hand', 1], ['Forecast / month', 'forecast_per_month', 1], ['Cover (m)', 'cover_months', 1], ['Above norm ₹', 'above_norm_inr', 2]]],
  ['expiry', 'red', s => `${num(s.count)} batches`, s => `${inr(s.below_60pct_inr)} below 60% shelf life · ${inr(s.value_inr)} projected write-off`, [['C&F', 'cfa'], ['SKU', 'sku'], ['Batch', 'batch'], ['Expiry', 'expiry'], ['Shelf life %', 'shelf_life_left_pct', 1], ['Write-off ₹', 'write_off_inr', 2], ['Source', 'source', 3]]],
  ['scheme', 'red', s => `${num(s.count)} pairs`, s => `do not offer · ${num(s.rsm_check)} more need an RSM check`, [['Stockist', 'stockist'], ['City', 'city'], ['SKU', 'sku'], ['Bought 12m', 'bought_12m', 1], ['Claims %', 'claim_rate_pct', 1], ['Why', 'reason']]],
  ['claims', 'amber', s => `${num(s.count)} claims`, s => `${inr(s.value_inr)} pending over 30 days`, [['Claim', 'claim_no'], ['Date', 'claim_date'], ['Stockist', 'stockist_code'], ['C&F', 'cfa'], ['Days open', 'days_open', 1], ['₹', 'value_inr', 2], ['Source', 'source', 3]]],
  ['fefo', 'green', s => s.count ? `${s.count} alert${s.count > 1 ? 's' : ''}` : 'No alerts', () => 'share of packs shipped past an older batch', [['C&F', 'cfa'], ['FEFO skip %', 'fefo_skip_pct', 1]]]];
const cell = (r, [, k, t]) => { const v = r[k]; return t === 2 ? `<td class="n">${esc(inr(v))}</td>` : t === 1 ? `<td class="n">${esc(num(v, String(v).includes('.') ? 1 : 0))}</td>` : t === 3 ? `<td class="s">${esc(v)}</td>` : `<td>${esc(v)}</td>`; };
async function loadMonthly() {
  $('m-status').textContent = 'Running six checks in parallel…'; let d; try { d = await api('/api/monthly', {}); } catch (err) { $('m-status').textContent = 'Something went wrong: ' + err.message; S.loaded.monthly = 0; return; } $('m-status').textContent = ''; $('m-out').hidden = false;
  $('m-banner').innerHTML = `<b class="v">Actions for ${esc(mlabel(d.for_month))}</b>${esc(d.summary)}`;
  $('m-cards').innerHTML = SECTIONS.map(([key, color, big, sub, cols]) => { const s = d[key]; const c = key === 'fefo' ? (s.count ? 'red' : 'green') : (s.count ? color : 'green'); const ch = (s.chart || []).slice(0, 6); const mx = Math.max(1, ...ch.map(x => x.value || 0)); const bc = {green: 'var(--ok)', blue: 'var(--sky)', amber: 'var(--amber)', red: 'var(--pink)'}[c];
    return `<div class="mcard ${c}"><div class="hd"><h3>${esc(s.title)}</h3><button class="btn ghost" data-dl="${key}" type="button">CSV</button></div><div class="big">${esc(big(s))}</div><div>${esc(sub(s))}</div><div class="lbl">Owner: ${esc(s.owner)} · ${esc(s.clause)}</div>
      ${ch.map(x => `<div class="hbar"><div>${esc(x.label)}</div><div class="t"><i style="width:${((x.value || 0) / mx * 100).toFixed(1)}%;background:${bc}"></i></div><div class="vv">${key === 'scheme' ? num(x.value) : key === 'fefo' ? num(x.value, 1) + '%' : esc(inr(x.value))}</div></div>`).join('')}
      <details><summary>Show ${s.rows.length} row${s.rows.length === 1 ? '' : 's'}</summary><div class="tblbox scroll" style="max-height:300px"><table><thead><tr>${cols.map(([h, , t]) => `<th class="${t === 1 || t === 2 ? 'n' : ''}">${esc(h)}</th>`).join('')}</tr></thead><tbody>${s.rows.slice(0, 200).map(r => `<tr>${cols.map(col => cell(r, col)).join('')}</tr>`).join('')}</tbody></table></div></details><div class="src">Source: ${esc(s.source)}</div></div>`; }).join('');
  $('m-cards').querySelectorAll('[data-dl]').forEach(b => b.addEventListener('click', () => { const rows = d[b.dataset.dl].rows; if (rows.length) download(`sankalp_${b.dataset.dl}_${d.for_month}.csv`, toCSV(rows, Object.keys(rows[0]).map(k => [k, k]))); }));
  $('m-meta').textContent = `As of ${d.as_of} · ${d.seconds}s · graph path: ${path(d)}`;
}

/* ---------------- diagnosis ---------------- */
function renderDiagnosis() {
  const H = S.F.health, Q = H.quarterly; legend($('lg-main'), [['Expiry claims % of primary', 'var(--pink)'], ['Free goods % of primary', 'var(--sky)'], ['Fill rate ÷ 10', 'var(--amber)', 1]]);
  const lab = (q) => q.months < 3 ? q.quarter + ' (part)' : q.quarter;
  lineChart($('ch-main'), {xs: Q.map(lab), yMax: 10, yFmt: (v, t) => t ? pct(v, 2) : v + '%', ref: {y: 3, label: '3% free-goods cap'}, series: [{name: 'Expiry claims %', color: 'var(--pink)', w: 3, pts: Q.map(q => [lab(q), q.claims_pct])}, {name: 'Free goods %', color: 'var(--sky)', w: 2.5, pts: Q.map(q => [lab(q), q.foc_pct])}, {name: 'Fill rate ÷ 10', color: 'var(--amber)', dash: 1, pts: Q.map(q => [lab(q), q.fill_pct / 10])}]});
  const P = H.problems, mx = Math.max(...P.map(p => p.annual), 1);
  $('probs').innerHTML = P.map(p => `<div class="prob"><div class="n">${p.rank}</div><div><div class="t">${esc(p.title)}</div><div class="e">${esc(p.evidence)}</div><div class="o"><span>Owner</span> ${esc(p.owner)} · <span>Tool</span> ${esc(p.fix)}</div></div><div class="m"><div class="big">${esc(inr(p.annual))}</div><div class="lbl">per year</div><div class="bar"><i style="width:${(p.annual / mx * 100).toFixed(1)}%"></i></div><div class="bar"><i class="r" style="width:${(p.recoverable / mx * 100).toFixed(1)}%"></i></div><div class="lbl">Recoverable ${esc(inr(p.recoverable))} (${p.pct}%)</div></div></div>`).join('');
  legend($('lg-cfa'), CFAS.map(c => [CITY[c], CCOL[c]]));
  const sh = H.stock; const dates = [...new Set(sh.map(h => h.date))].sort(); const dl = (d) => MON[+d.slice(5, 7) - 1] + ' ' + d.slice(2, 4);
  const ser = (f, g = (v) => v) => CFAS.map(c => ({name: CITY[c], color: CCOL[c], w: c === 'CF-E01' || c === 'CF-N02' ? 2.8 : 1.4, pts: sh.filter(h => h.cnf === c).map(h => [h.date, g(h[f])])}));
  lineChart($('ch-cover'), {xs: dates, xFmt: dl, series: ser('cover'), yFmt: (v, t) => num(v, t ? 1 : 0) + (t ? ' months' : ''), ref: {y: 2, label: '2-month norm'}});
  lineChart($('ch-zero'), {xs: dates, xFmt: dl, series: ser('zero'), yFmt: (v) => num(v)});
  lineChart($('ch-rsl'), {xs: dates, xFmt: dl, series: ser('rslLow', v => v / 1e5), yFmt: (v, t) => t ? '₹' + num(v, 1) + ' L' : num(v)});
  const fe = H.fefo; const ms = [...new Set(fe.map(f => f.month))].sort().slice(-21);
  lineChart($('ch-fefo'), {xs: ms, xFmt: mlabel, yMax: 100, yFmt: (v, t) => t ? pct(v) : v + '%', series: CFAS.map(c => ({name: CITY[c], color: CCOL[c], w: c === 'CF-E01' ? 2.8 : 1.3, pts: fe.filter(f => f.cnf === c && ms.includes(f.month)).map(f => [f.month, f.pct])}))});
}

/* ---------------- FEFO monitor ---------------- */
S.fefoDetail = null;
async function renderFEFO() {
  const fe = S.F.health.fefo;
  const ms = [...new Set(fe.map(f => f.month))].sort().slice(-21);
  const lastMonth = ms[ms.length - 1] || '';
  const e01Now = fe.find(f => f.cnf === 'CF-E01' && f.month === lastMonth)?.pct ?? 0;
  const alertCfas = CFAS.filter(c => (fe.find(f => f.cnf === c && f.month === lastMonth)?.pct ?? 0) > 40);
  const e01Snap = [...S.F.health.stock].filter(s => s.cnf === 'CF-E01').sort((a, b) => (a.date < b.date ? 1 : -1))[0];
  $('fe-figs').innerHTML = figs([
    [pct(e01Now), e01Now > 40 ? 'bad' : 'ok', 'Kolkata FEFO skip, ' + mlabel(lastMonth), 'share of packs shipped past an older batch'],
    [alertCfas.length ? alertCfas.length + (alertCfas.length === 1 ? ' C&F' : ' C&Fs') + ' in alert' : 'No alerts', alertCfas.length ? 'bad' : 'ok', 'C&Fs above the 40% threshold', alertCfas.length ? alertCfas.map(c => CITY[c]).join(', ') : 'All within norms'],
    [inr(e01Snap?.rslLow ?? 0), (e01Snap?.rslLow ?? 0) > 1e6 ? 'bad' : 'am', 'Kolkata stock below 60% shelf life', 'latest snapshot · source of future write-offs'],
    [mlabel(lastMonth), 'sk', 'Latest month of FEFO data', '21-month trend below']
  ]);
  legend($('fe-rlg'), CFAS.map(c => [CITY[c], CCOL[c]]));
  lineChart($('fe-trend'), {xs: ms, xFmt: mlabel, yMax: 100,
    yFmt: (v, t) => t ? pct(v) : v + '%',
    ref: {y: 40, label: '40% alert'},
    series: CFAS.map(c => ({name: CITY[c], color: CCOL[c], w: c === 'CF-E01' ? 2.8 : 1.3,
      pts: fe.filter(f => f.cnf === c && ms.includes(f.month)).map(f => [f.month, f.pct])}))});
  if (lastMonth) $('fe-month-lbl').textContent = '(' + mlabel(lastMonth) + ')';
  loadFEFODetail();
}
async function loadFEFODetail() {
  $('fe-status').textContent = 'Loading current FEFO status and at-risk batches…';
  $('fe-alerts').hidden = true; $('fe-risk-wrap').hidden = true;
  try {
    if (!S.fefoDetail) S.fefoDetail = await api('/api/monthly', {});
    const fef = S.fefoDetail.fefo, exp = S.fefoDetail.expiry;
    const ch = fef.chart.slice(0, 6); const mx = Math.max(1, ...ch.map(x => x.value || 0));
    $('fe-bars').innerHTML =
      `<div class="count"><span>${fef.count ? fef.count + ' C&F' + (fef.count > 1 ? 's' : '') + ' above the 40% alert threshold · ' + esc(fef.owner) : 'No C&Fs above the 40% alert threshold · ' + esc(fef.owner)}</span></div>` +
      ch.map(r => `<div class="hbar"><div>${esc(r.label)}</div><div class="t"><i style="width:${((r.value || 0) / mx * 100).toFixed(1)}%;background:${r.value > 40 ? 'var(--pink)' : 'var(--ok)'}"></i></div><div class="vv">${num(r.value, 1)}%</div></div>`).join('') +
      `<div class="tblbox scroll" style="max-height:200px;margin-top:10px"><table><thead><tr><th>C&F</th><th class="n">FEFO skip %</th><th>Status</th></tr></thead><tbody>${fef.rows.map(r => `<tr><td>${esc(r.cfa)}</td><td class="n" style="color:${r.alert ? 'var(--pink)' : 'inherit'}">${num(r.fefo_skip_pct, 1)}%</td><td>${r.alert ? '<span class="chip rej">Alert</span>' : '<span class="chip ok">OK</span>'}</td></tr>`).join('')}</tbody></table></div>` +
      `<p class="src">Source: ${esc(fef.source)} · ${esc(fef.clause)}</p>`;
    const riskRows = exp.rows.filter(r => r.picking === 'Newest first');
    if (riskRows.length > 0) {
      $('fe-risk-wrap').hidden = false;
      $('fe-risk-note').textContent = `${riskRows.length} batch${riskRows.length !== 1 ? 'es' : ''} at FEFO-impacted C&Fs · ${inr(riskRows.reduce((a, r) => a + r.write_off_inr, 0))} projected write-off · ${inr(riskRows.reduce((a, r) => a + r.below_60pct_inr, 0))} already below 60% shelf life`;
      const riskCfas = [...new Set(riskRows.map(r => r.cnf_code))];
      $('fe-cfa').innerHTML = '<option value="">All C&Fs</option>' + riskCfas.map(c => `<option value="${esc(c)}">${esc(CITY[c] || c)}</option>`).join('');
      $('fe-cfa').onchange = () => drawFEFORisk(riskRows);
      $('fe-dl').hidden = false;
      $('fe-dl').onclick = () => download('sankalp_fefo_risk.csv', toCSV(riskRows, [['cfa', 'cfa'], ['cnf_code', 'cnf_code'], ['sku_code', 'sku'], ['product', 'product'], ['batch_no', 'batch'], ['expiry', 'expiry'], ['on_hand', r => r.on_hand], ['shelf_life_pct', r => r.shelf_life_left_pct.toFixed(0)], ['picking', 'picking'], ['write_off_inr', r => Math.round(r.write_off_inr)], ['below_60pct_inr', r => Math.round(r.below_60pct_inr)], ['source', 'source']]));
      drawFEFORisk(riskRows);
    }
    const alertFcas = fef.rows.filter(r => r.alert);
    const e01Alert = alertFcas.find(r => r.cnf_code === 'CF-E01');
    $('fe-action').innerHTML = alertFcas.length === 0
      ? `<p class="note" style="color:var(--ok)">FEFO is healthy across all C&Fs this month. Continue monitoring monthly.</p>`
      : (e01Alert ? `<div class="card"><p><b>CF-E01 Kolkata (${num(e01Alert.fefo_skip_pct, 1)}% skip)</b> — Root cause: BIN software (WMS) change in Feb 2026 defaults to newest-batch-first pick.</p><p><b>Immediate action:</b> Raise a WMS configuration ticket with the 3PL to restore FEFO picking sequence. Until fixed, attach a manual FEFO checklist to every Kolkata outbound and prioritise SKUs where shelf life is below 60%.</p><p><b>Owner:</b> Head of Supply Chain · RDM East &nbsp;·&nbsp; <b>Deadline:</b> 7 days from alert (SC-AGR-CF-003 Sch.4) &nbsp;·&nbsp; <b>Policy:</b> SC-AGR-CF-003 §6.3</p></div>` : '') +
        alertFcas.filter(r => r.cnf_code !== 'CF-E01').map(r => `<div class="card"><p><b>${esc(r.cfa)} (${num(r.fefo_skip_pct, 1)}% skip)</b> — Investigate pick sequence at this C&amp;F. Confirm whether the 3PL's WMS is configured for FEFO and check for recent system changes. Report root cause within 7 days (SC-AGR-CF-003 Sch.4).</p><p><b>Owner:</b> Regional Distribution Manager &nbsp;·&nbsp; <b>Policy:</b> SC-AGR-CF-003 §6.3</p></div>`).join('') +
        `<p class="src">Other C&Fs: 9–28% skip rate is typical for manual picking; no WMS defect identified. Monitor monthly in this tab and Monthly actions.</p>`;
    $('fe-count').textContent = `${fef.count} C&F${fef.count !== 1 ? 's' : ''} in alert`;
    $('fe-alerts').hidden = false;
    $('fe-status').textContent = '';
  } catch (err) {
    $('fe-status').textContent = 'Could not load: ' + err.message;
  }
}
function drawFEFORisk(allRows) {
  const cfaFilter = $('fe-cfa').value;
  const rows = cfaFilter ? allRows.filter(r => r.cnf_code === cfaFilter) : allRows;
  $('fe-risk-tbl').querySelector('tbody').innerHTML = rows.map(r => `<tr>
    <td>${esc(r.cfa)}</td>
    <td>${esc(r.sku)} <span class="lbl">${esc(r.product)}</span></td>
    <td>${esc(r.batch)}</td><td>${esc(r.expiry)}</td>
    <td class="n">${num(r.on_hand)}</td>
    <td class="n" style="color:${r.shelf_life_left_pct < 60 ? 'var(--pink)' : 'inherit'}">${pct(r.shelf_life_left_pct, 0)}</td>
    <td><span class="chip rej">${esc(r.picking)}</span></td>
    <td class="n" style="color:var(--pink)">${esc(inr(r.write_off_inr))}</td>
    <td class="n">${r.below_60pct_inr ? esc(inr(r.below_60pct_inr)) : '—'}</td>
    <td class="s">${esc(r.source)}</td>
  </tr>`).join('');
}

boot().catch(e => { busy(); $('asof').textContent = 'API not reachable – check /api/health'; $('lede').textContent = 'Could not load: ' + e.message; });
}
