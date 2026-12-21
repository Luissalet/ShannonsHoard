import { lang, t } from '/static/workbench-copy.js';
import { enhance } from '/api/family/uri-links.js';
import { arrive, copyAddress, relatedPanel } from '/static/workbench-family.js';
import { element, refLink, setupComponents } from '/static/components.js';
import { setupLibrary } from '/static/design-library.js';
import { panel } from '/static/frame.js';

const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const decimal = (text) => lang === 'es' ? text.replace('.', ',') : text;
const fmt = (v, d = 3) => (v === null || v === undefined) ? '—' : typeof v === 'number' ? decimal((+v.toPrecision(d)).toString()) : esc(v);
let lastOperation = null;
const query = new URLSearchParams(location.search);
const exampleUris = new Map();
const dateFormat = new Intl.DateTimeFormat(lang === 'es' ? 'es-ES' : 'en', {
  dateStyle: 'medium', timeStyle: 'short',
});
function savedDate(value) {
  const date = new Date(value);
  return value && Number.isFinite(date.getTime()) ? dateFormat.format(date) : '';
}

function workbenchUrl(key, value) {
  const next = new URLSearchParams({ [key]: value });
  if (query.has('lang')) next.set('lang', lang);
  return '/?' + next;
}

let statusTimer;
function setStatus(text, cls = '') {
  clearTimeout(statusTimer);
  $('#status').className = cls;
  $('#status').textContent = text;
  if (text && cls !== 'bad' && !text.endsWith('…')) statusTimer = setTimeout(() => { $('#status').textContent = ''; }, 5000);
}
const said = (error) => lang === 'es' && error.message_es || error.message;
function busy(on) { document.querySelectorAll('#btn-check, #btn-save, #btn-save-copy, #btn-header, #btn-compare, #btn-import').forEach((b) => (b.disabled = on)); }
function design() { try { return JSON.parse($('#design').value); } catch (e) { throw new Error(t('The design is not valid JSON.')); } }
async function api(path, body, raw = false, method = undefined) {
  const r = await fetch(path, body === undefined ? { method, signal: AbortSignal.timeout(8000) } : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  if (raw && r.ok) return r.text();
  const j = await r.json().catch(() => ({}));
  if (body !== undefined && !/^\/api\/(components|designs|family)/.test(path)) {
    const result = j.detail || j;
    lastOperation = { path, input: structuredClone(body), status: result.status, record_id: result.record_id,
      verdict: result.verdict, issues: result.issues, power: result.power,
      error: result.error, questions: result.questions };
  }
  if (!r.ok) { const d = j.detail || j; const e = new Error(d.error || t('The request could not be completed.')); e.status = r.status; e.message_es = d.error_es; e.questions = (lang === 'es' && d.questions_es) || d.questions || []; throw e; }
  return j;
}
const tabs = [...document.querySelectorAll('.h-tabs button')];
const fresh = {};      // what each tab last calculated, so an edit makes it calculate again
function tab(name) {
  for (const button of tabs) {
    const active = name === button.dataset.pane;
    button.classList.toggle('on', active);
    button.setAttribute('aria-selected', String(active));
    button.tabIndex = active ? 0 : -1;
    $('#' + button.getAttribute('aria-controls')).classList.toggle('on', active);
  }
  if (name === 'compare') library.choices();
  if (matchMedia('(max-width: 760px)').matches) panel(null);
  void calculate(name);
}
// Sensor and enclosure answer when their tab is opened, and again after an edit.
async function calculate(name) {
  const make = { sensor: sensorStudy, enclosure: enclosureSpec }[name];
  if (!make || !$('#design').value.trim() || fresh[name] === $('#design').value) return;
  fresh[name] = $('#design').value;
  await make();
}
const activeTab = () => tabs.find((button) => button.getAttribute('aria-selected') === 'true').dataset.pane;
for (const [index, button] of tabs.entries()) {
  button.addEventListener('click', () => {
    tab(button.dataset.pane);
  });
  button.addEventListener('keydown', (event) => {
    const next = { ArrowRight: index + 1, ArrowLeft: index - 1, Home: 0, End: tabs.length - 1 }[event.key];
    if (next === undefined) return;
    event.preventDefault();
    const target = tabs[(next + tabs.length) % tabs.length];
    tab(target.dataset.pane);
    target.focus();
  });
}
function showQuestions(e) {
  const q = e.questions || [];
  $('#questions').innerHTML = `<div class="questions"><b>${esc(said(e))}</b>${q.length ? '<ul class="notes">' + q.map((x) => `<li>${esc(x)}</li>`).join('') + '</ul>' : ''}</div>`;
}
async function run(label, fn) {
  busy(true); setStatus(label + '…'); $('#questions').innerHTML = '';
  const t0 = performance.now();
  try { await fn(); setStatus(performance.now() - t0 < 1500 ? '' : `${label}: ${t('done in')} ${decimal(((performance.now() - t0) / 1000).toFixed(1))} s`); }
  catch (e) { setStatus(`${label}: ${said(e)}`, 'bad'); if (e.questions) showQuestions(e); }
  finally { busy(false); }
}
function download(name, text, type = 'text/plain') {
  const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([text], { type })); a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}

async function loadExamples(linked, loadDefault) {
  const select = $('#example');
  const examples = await api('/api/examples');
  select.replaceChildren(new Option(t('Custom design'), ''));
  for (const example of examples) {
    exampleUris.set(example.id, example.uri);
    const title = (example.variant ? t('Broken: ') : '') + t(example.title);
    select.add(new Option(title, example.id));
  }
  if (linked !== null && !exampleUris.has(linked)) {
    missingExample();
  } else if (linked !== null || (loadDefault && !$('#design').value && examples.length)) {
    const id = linked ?? examples[0].id;
    select.value = id;
    await pick(id, linked !== null);
  }
}
function missingExample() {
  setStatus(t('This item is no longer available.'), 'bad');
  $('#example').focus();
}
async function pick(id, linked = false) {
  const editor = $('#design');
  const before = editor.value;
  $('#example-actions').hidden = true;
  if (!id) return;
  try {
    const example = await api('/api/examples/' + encodeURIComponent(id));
    if ($('#example').value !== id || editor.value !== before) return;
    setEditor(example, null);
    $('#new-design').open = false;
    $('#example').value = id;
    $('#example-actions').hidden = false;
    if (linked) arrive($('#example-arrival'), $('#example').selectedOptions[0].textContent);
  } catch (error) {
    if ($('#example').value !== id) return;
    if (error.status === 404) missingExample();
    else setStatus(t('The example could not be loaded.'), 'bad');
  }
}
function markCustomDesign() {
  $('#example').value = '';
  $('#example-actions').hidden = true;
}
$('#example').addEventListener('change', (event) => pick(event.target.value));
$('#design').addEventListener('input', () => { markCustomDesign(); keepDraft(true); live(); });
$('#design-name').addEventListener('change', (event) => { try { amend((draft) => { draft.name = event.target.value.trim(); }); } catch { /* the JSON is half written */ } });
$('#blank').addEventListener('click', () => {
  $('#new-design').open = false;
  setEditor({ name: t('New design'), components: [{ ref: 'PS1', kind: 'source', voltage: 5, max_ma: 500, label: 'USB' }, { ref: 'U1', kind: 'mcu', part: 'esp32_devkit_v1' }],
    nets: { '+5V': ['PS1.+', 'U1.VIN'], GND: ['PS1.-', 'U1.GND'] } }, null, true);
  $('#design-name').select();
});
$('#copy-example').addEventListener('click', () => copyAddress(exampleUris.get($('#example').value), setStatus));

const LEVEL = { error: 'bad', warning: 'warn' };
let findings = [];
function showCheck(r, checked) {
  findings = r.issues;
  const summary = r.verdict === 'clean' ? t('No findings: wiring, limits and firmware agree.')
    : [r.errors && `${r.errors} ${t(r.errors === 1 ? 'error' : 'errors')}`, r.warnings && `${r.warnings} ${t(r.warnings === 1 ? 'warning' : 'warnings')}`].filter(Boolean).join(', ');
  const point = r.operating_point;
  const notes = (lang === 'es' && r.assumptions_es) || r.assumptions;
  $('#pane-checks').innerHTML = `<p class="verdict ${r.verdict === 'clean' ? 'ok' : r.verdict === 'errors' ? 'bad' : 'warn'}">${esc(summary)}</p>
    ${r.issues.length ? `<ul class="findings">${r.issues.map((i, n) => `<li class="${LEVEL[i.level] || ''}" title="${esc(i.code)}">${i.where ? `<button type="button" class="link" data-where="${esc(i.where)}" data-n="${n}">${esc(lang === 'es' && i.message_es || i.message)}</button>` : esc(lang === 'es' && i.message_es || i.message)}</li>`).join('')}</ul>` : ''}
    ${point ? `<details><summary>${t('Voltages at')} ${fmt(point.temperature)} °C</summary><table><tbody>${Object.entries(point.volts).map(([n, v]) => `<tr><td>${esc(n)}</td><td class="h-num">${fmt(v, 4)} V</td></tr>`).join('')}</tbody></table><p class="muted">${t('Nets driven only by MCU outputs read 0 V: outputs are not part of the DC model.')}</p></details>` : ''}
    <details><summary>${t('Assumptions')}</summary><ul class="notes">${notes.map((a) => `<li>${esc(a)}</li>`).join('')}</ul></details>${r.record_id ? `<p class="muted">${recordLink(r.record_id)}</p>` : ''}`;
  $('#pane-power').innerHTML = r.power ? `<table class="h-tabla"><thead><tr><th>${t('supply')}</th><th>${t('rail')}</th><th>${t('load')}</th><th>${t('limit')}</th><th>${t('Use')}</th><th>${t('detail')}</th></tr></thead><tbody>${r.power.map((p) => `<tr><td>${esc(p.regulator || p.source)}</td><td>${esc(p.rail)}</td><td class="h-num ${p.max_ma && p.load_ma > p.max_ma ? 'bad' : ''}">${fmt(p.load_ma)} mA</td><td class="h-num">${p.max_ma ? fmt(p.max_ma) + ' mA' : ''}</td><td class="use">${p.max_ma ? `<div class="h-prog h-neutro" style="--v:${Math.min(1, p.load_ma / p.max_ma).toFixed(3)}"></div>` : ''}</td><td class="wrap">${p.regulator ? `${t('input')} ${fmt(p.vin)} V, ${t('dropout')} ${fmt(p.dropout)} V, ${t('dissipates')} ${fmt(p.dissipation_w)} W; ` + (p.loads || []).map(([n, i]) => `${esc(n)} ${fmt(i)} mA`).join(', ') : ''}</td></tr>`).join('')}</tbody></table>
    ${r.leds?.length ? `<h3>LED</h3><table class="h-tabla"><thead><tr><th>LED</th><th>${t('resistor')}</th><th>${t('driven by')}</th><th>${t('current')}</th></tr></thead><tbody>${r.leds.map((l) => `<tr><td>${esc(l.led)}</td><td>${esc(l.resistor)}</td><td>${esc(l.drive)}</td><td class="h-num">${fmt(l.current_ma)} mA</td></tr>`).join('')}</tbody></table>` : ''}` : `<p class="h-vacio">${t('No power data (fix the connectivity errors first).')}</p>`;
  $('#firmware-uses').innerHTML = r.firmware ? `<table class="h-tabla"><thead><tr><th>${t('line')}</th><th>${t('call')}</th><th>${t('pin')}</th><th>${t('symbol')}</th></tr></thead><tbody>${r.firmware.uses.map((u) => `<tr><td>${fmt(u.line)}</td><td><code>${esc(u.call)}</code></td><td>${esc(u.pin)}</td><td>${esc(u.symbol || '')}</td></tr>`).join('')}</tbody></table><p class="muted">${t('Wi-Fi in use:')} ${t(r.firmware.wifi ? 'yes' : 'no')}. ${t('ADC resolution set in code:')} ${esc(r.firmware.adc_resolution ?? t('default'))}.</p>` : `<p class="muted">${t('The design has no firmware source.')}</p>`;
  const refs = new Set(checked.components.map((part) => String(part.ref)));
  for (const button of document.querySelectorAll('#pane-checks [data-where]')) {
    const where = button.dataset.where, ref = where.split('.')[0];
    const place = refs.has(ref) ? { ref } : checked.nets?.[where] ? { net: where } : null;
    if (place) button.addEventListener('click', () => { tab('components'); components.pickOut(place); });
    else if (r.issues[button.dataset.n].code.startsWith('fw-')) button.addEventListener('click', () => { tab('firmware'); firmwareLine(where); });
    else button.replaceWith(...button.childNodes);
  }
}
function firmwareLine(where) {
  const line = Number(/\d+/.exec(where)?.[0]), field = $('#firmware-source');
  if (!line) return;
  const lines = field.value.split('\n'), start = lines.slice(0, line - 1).join('\n').length + (line > 1 ? 1 : 0);
  field.focus();
  field.setSelectionRange(start, start + (lines[line - 1] || '').length);
  field.scrollTop = Math.max(0, (line - 4) * 18);
}
$('#btn-check').addEventListener('click', () => run(t('Check'), async () => {
  const checked = design();
  showCheck(await api('/api/check', { design: checked }), checked);
  await components.refresh(checked, findings);
  void loadRecords();
}));
// The design is checked while it changes: nothing is saved until the person presses Check.
let liveTimer, liveTurn = 0;
function live(wait = 500) {
  clearTimeout(liveTimer);
  liveTimer = setTimeout(async () => {
    const turn = ++liveTurn;
    let draft;
    try { draft = design(); } catch (error) { $('#pane-checks').innerHTML = `<p class="verdict bad">${esc(error.message)}</p>`; return; }
    try {
      const answer = await api('/api/check', { design: draft, save: false });
      if (turn !== liveTurn) return;
      $('#questions').replaceChildren();
      showCheck(answer, draft);
    } catch (error) {
      if (turn !== liveTurn) return;
      findings = [];
      $('#pane-checks').innerHTML = `<p class="verdict warn">${esc(said(error))}</p>${error.questions?.length ? `<ul class="findings">${error.questions.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>` : ''}`;
    }
    await components.refresh(draft, findings).catch(() => {});
    if (turn === liveTurn) void calculate(activeTab());
  }, wait);
}
// Change the design from the page: the JSON stays the single source.
function amend(change) {
  const draft = design();
  change(draft);
  $('#design').value = JSON.stringify(draft, null, 2);
  markCustomDesign();
  keepDraft(true);
  live(0);
}

function chart(rows, acc, unit) {
  const cv = document.createElement('canvas'); cv.height = 300; cv.dataset.look = 'data';
  cv.setAttribute('role', 'img');
  cv.setAttribute('aria-label', t('Error across the range'));
  setTimeout(() => {
    const dpr = devicePixelRatio || 1, W = cv.clientWidth, H = 300; cv.width = W * dpr; cv.height = H * dpr;
    const g = cv.getContext('2d'); g.scale(dpr, dpr);
    const pad = { l: 46, r: 12, t: 12, b: 28 };
    const xs = rows.map((r) => r.value), x0 = Math.min(...xs), x1 = Math.max(...xs);
    const series = [['error_worst_case', getComputedStyle(document.documentElement).getPropertyValue('--hoard-danger')], ['error_p997', getComputedStyle(document.documentElement).getPropertyValue('--hoard-accent')], ['resolution', getComputedStyle(document.documentElement).getPropertyValue('--hoard-text-dim')]];
    const ymax = Math.max(acc || 0, ...rows.map((r) => Math.max(r.error_worst_case ?? 0, r.error_p997, r.resolution ?? 0))) * 1.1 || 1;
    const X = (v) => pad.l + (v - x0) / (x1 - x0) * (W - pad.l - pad.r), Y = (v) => H - pad.b - v / ymax * (H - pad.t - pad.b);
    g.strokeStyle = 'rgba(128,128,128,.28)'; g.fillStyle = getComputedStyle(document.documentElement).getPropertyValue('--hoard-tinta-3'); g.font = '11.5px ' + getComputedStyle(document.body).fontFamily;
    for (let i = 0; i <= 4; i++) { const v = ymax * i / 4; g.beginPath(); g.moveTo(pad.l, Y(v)); g.lineTo(W - pad.r, Y(v)); g.stroke(); g.fillText(decimal(v.toFixed(2)), 4, Y(v) + 4); }
    for (let i = 0; i <= 5; i++) { const v = x0 + (x1 - x0) * i / 5; g.fillText(v.toFixed(0) + ' ' + (unit === 'C' ? '°C' : unit), Math.min(X(v) - 12, W - 40), H - 8); }
    if (acc) { g.setLineDash([5, 4]); g.strokeStyle = getComputedStyle(document.documentElement).getPropertyValue('--hoard-success'); g.beginPath(); g.moveTo(pad.l, Y(acc)); g.lineTo(W - pad.r, Y(acc)); g.stroke(); g.setLineDash([]); }
    for (const [k, col] of series) {
      g.strokeStyle = col; g.lineWidth = 2; g.beginPath();
      let drawing = false;
      for (const r of rows) {
        const v = r[k];
        if (v == null) { drawing = false; continue; }
        if (drawing) g.lineTo(X(r.value), Y(v));
        else g.moveTo(X(r.value), Y(v));
        drawing = true;
      }
      g.stroke();
    }
  });
  return cv;
}

const sensorStudy = () => run(t('Sensor study'), async () => {
  const studiedDesign = design();
  const r = await api('/api/sensor', { design: studiedDesign });
  const a = r.accuracy, u = r.unit ? ' ' + esc(r.unit === 'C' ? '°C' : r.unit) : '';
  const worst = Math.max(...r.rows.map((x) => x.error_worst_case ?? x.error_max_mc));
  const unit = u;
  $('#pane-sensor').innerHTML = `${a ? `<p class="lead ${a.met_everywhere ? 'ok' : a.met_from !== null ? 'warn' : 'bad'}">${a.met_everywhere ? `${t('Meets')} ±${fmt(a.target)}${unit} ${t('over the whole range')}` : a.met_from !== null ? `${t('Meets')} ±${fmt(a.target)}${unit} ${t('from')} ${fmt(a.met_from)} ${t('to')} ${fmt(a.met_to)}${unit}` : `${t('Never meets')} ±${fmt(a.target)}${unit}`}</p>` : ''}
    <dl class="figures"><dt>${t('worst-case error in range')}</dt><dd>${fmt(worst)}${unit}</dd><dt>${t('transfer')}</dt><dd class="${r.monotonic ? '' : 'bad'}">${t(r.monotonic ? 'monotonic' : 'not monotonic')}</dd>
      <dt>${t('ADC on net')} ${esc(r.net)}</dt><dd>${fmt(r.adc_bits)} bit, ${fmt(r.adc_ref)} V</dd><dt>${t('firmware table, round-trip error')}</dt><dd>${fmt(r.firmware_table.points)} ${t('points')}, ${fmt(r.firmware_table.round_trip_max_error)}${unit}</dd></dl>
    <h3>${t('Error across the range')}</h3><div id="chart"></div>
    <div class="legend"><span><i style="background:var(--hoard-danger)"></i>${t('worst case')}</span><span><i style="background:var(--hoard-accent)"></i>99.7 % ${t("of")} ${fmt(r.samples)} ${t("boards")}</span><span><i style="background:var(--hoard-text-dim)"></i>${t('resolution per LSB')}</span>${a ? `<span><i style="background:var(--hoard-success)"></i>${t('accuracy target')}</span>` : ''}</div>
    ${r.saturated_at.length ? `<p class="bad">${t('ADC saturates at')} ${r.saturated_at.map((value) => fmt(value)).join(', ')}${u}</p>` : ''}
    <h3>${t('Physical test: acceptance bands')}</h3>
    <table class="h-tabla"><thead><tr><th>${esc(t(r.variable))}</th><th>${t('how')}</th><th>${t('expected code')}</th><th>${t('accept')}</th><th>${t('readings (codes, comma-separated)')}</th></tr></thead><tbody>
    ${r.test_plan.points.map((p, i) => `<tr><td>${fmt(p.value)}${u}</td><td>${esc(t(p.how))}</td><td>${fmt(p.expected_code)}</td><td>${fmt(p.accept_min)}–${fmt(p.accept_max)}</td><td><input data-reading="${i}" aria-label="${t('readings (codes, comma-separated)')} ${i + 1}" placeholder="${t('e.g. 3150, 3152')}"></td></tr>`).join('')}</tbody></table>
    <div class="row"><button class="hoard-btn" id="btn-measure">${t('Evaluate readings')}</button><button class="hoard-btn" id="btn-template">${t('Download the template')}</button></div>
    <label for="measure-file">${t('Or open the filled CSV')}</label><input id="measure-file" type="file" accept=".csv,text/csv"><div id="measure-result"></div>
    <p class="muted"><span>${esc(lang === 'es' ? t('Bands come from the tolerances of this circuit') : r.test_plan.note)}</span> ${recordLink(r.record_id)}</p>`;
  $('#chart').appendChild(chart(r.rows, a?.target, r.unit || ''));
  $('#btn-measure').addEventListener('click', () => run(t('Evaluation'), async () => {
    const readings = r.test_plan.points.map((p, i) => ({ value: p.value, codes: $(`[data-reading="${i}"]`).value.split(/[,\s]+/).filter(Boolean).map(Number) })).filter((x) => x.codes.length);
    showMeasurements(await api('/api/measurements', { design: studiedDesign, readings }));
  }));
  $('#btn-template').addEventListener('click', () => run(t('Template'), async () =>
    download('measurements.csv', await api('/api/measurements/template.csv', { design: studiedDesign }, true), 'text/csv')));
  $('#measure-file').addEventListener('change', (event) => event.target.files[0] && run(t('Evaluation'), async () =>
    showMeasurements(await api('/api/measurements/csv', { design: studiedDesign, csv_text: await event.target.files[0].text() }))));
  function showMeasurements(m) {
    $('#measure-result').innerHTML = `<table><tr><th>${t('point')}</th><th>${t('mean code')}</th><th>${t('spread')}</th><th>${t('band')}</th><th></th></tr>${m.results.map((x) => `<tr><td>${fmt(x.value)}${u}</td><td>${fmt(x.mean_code, 5)}</td><td>${esc(x.spread)}</td><td>${x.band ? x.band.join('–') : ''}</td><td class="${x.verdict === 'pass' ? 'ok' : 'bad'}">${esc(t(x.verdict === 'rail' ? 'rail reading' : x.verdict))}</td></tr>`).join('')}</table>
      <p>${t('Overall:')} <b class="${m.verdict === 'pass' ? 'ok' : 'bad'}">${esc(t(m.verdict))}</b>${m.monotonic ? '' : ' · ' + t('readings are not monotonic with the reference')}</p><p class="muted">${recordLink(m.record_id)}</p>`;
  }
});

$('#btn-header').addEventListener('click', () => run(t('Firmware table'), async () => {
  const text = await api('/api/firmware/header', { design: design() }, true);
  $('#firmware-header').replaceChildren(element('div', { class: 'row' }, element('h3', {}, 'sensor_table.h'), element('button', { type: 'button', id: 'dl-header', onclick: () => download('sensor_table.h', text) }, t('Download sensor_table.h'))), element('pre', {}, text));
}));
$('#firmware-source').addEventListener('change', (event) => amend((draft) => { draft.firmware = { ...draft.firmware, source: event.target.value }; }));

function showBoard() {
  let board = {};
  try { board = design().board || {}; } catch { return; }
  if ($('#board-size').contains(document.activeElement)) return;
  $('#board-size').replaceChildren(...[['width_mm', 'Width'], ['depth_mm', 'Depth'], ['height_mm', 'Tallest part']].map(([key, name]) => element('label', { class: 'h-dato' }, element('span', {}, `${t(name)}, mm`),
    element('input', { type: 'number', min: 0, step: 'any', value: board[key] ?? '', onchange: (event) => amend((draft) => { draft.board = { ...draft.board, [key]: Number(event.target.value) || undefined }; }) }))));
}
const enclosureSpec = () => run(t('Enclosure'), async () => {
  showBoard();
  const r = await api('/api/enclosure', { design: design() });
  const box = JSON.stringify(r.enclosure, null, 2), lid = JSON.stringify(r.lid, null, 2);
  const size = (values) => values.map((v) => fmt(v)).join(' × ') + ' mm';
  $('#enclosure-out').replaceChildren(boxDrawing(r), element('dl', { class: 'figures' }, element('dt', {}, t('outside')), element('dd', {}, size(r.outer_mm)), element('dt', {}, t('inside')), element('dd', {}, size(r.inner_mm))),
    element('div', { class: 'row' }, element('button', { type: 'button', id: 'dl-box', onclick: () => download('enclosure.cad.json', box, 'application/json') }, t('Download enclosure spec')),
      element('button', { type: 'button', id: 'dl-lid', onclick: () => download('lid.cad.json', lid, 'application/json') }, t('Download lid spec'))),
    element('details', {}, element('summary', {}, t('The specification')), element('pre', {}, box)));
});
// The box from above and from the side, to scale, with the board inside.
function boxDrawing(r) {
  const [w, d, h] = r.outer_mm, [iw, id] = r.inner_mm, board = design().board, scale = Math.min(520 / w, 230 / (d + h + 16));
  const NS = 'http://www.w3.org/2000/svg', svg = document.createElementNS(NS, 'svg');
  const W = w * scale + 90, H = (d + h + 16) * scale + 40;
  svg.setAttribute('viewBox', `0 0 ${W} ${H}`); svg.setAttribute('width', W); svg.setAttribute('height', H); svg.setAttribute('class', 'box-drawing'); svg.setAttribute('role', 'img'); svg.setAttribute('aria-label', t('Enclosure'));
  const rect = (x, y, width, height, cls) => { const node = document.createElementNS(NS, 'rect'); for (const [k, v] of Object.entries({ x: x * scale + 4, y: y * scale + 20, width: width * scale, height: height * scale, class: cls })) node.setAttribute(k, v); svg.append(node); };
  const label = (x, y, text, anchor = 'middle') => { const node = document.createElementNS(NS, 'text'); node.setAttribute('x', x); node.setAttribute('y', y); node.setAttribute('text-anchor', anchor); node.textContent = text; svg.append(node); };
  const wall = (w - iw) / 2, floor = h - r.inner_mm[2];
  rect(0, 0, w, d, 'shell'); rect(wall, wall, iw, id, 'room'); rect((w - board.width_mm) / 2, (d - board.depth_mm) / 2, board.width_mm, board.depth_mm, 'pcb');
  rect(0, d + 16, w, h, 'shell'); rect(wall, d + 16, iw, h - floor, 'room'); rect((w - board.width_mm) / 2, d + 16 + h - floor - board.height_mm, board.width_mm, board.height_mm, 'pcb');
  label(w * scale / 2 + 4, 13, `${fmt(w)} mm`); label(w * scale + 12, d * scale / 2 + 24, `${fmt(d)} mm`, 'start'); label(w * scale + 12, (d + 16 + h / 2) * scale + 24, `${fmt(h)} mm`, 'start');
  return svg;
}

$('#btn-import').addEventListener('click', () => run(t('Import'), async () => {
  const f = $('#net-file').files[0];
  if (!f) throw new Error(t('Choose a .net file.'));
  const supplies = $('#sup-net').value.trim() ? [{ net: $('#sup-net').value.trim(), voltage: parseFloat($('#sup-v').value), max_ma: parseFloat($('#sup-ma').value) || null }] : null;
  const r = await api('/api/import/kicad', { netlist: await f.text(), name: f.name.replace(/\.net$/i, ''), supplies });
  setEditor(r.design, null, true);
  const missing = (lang === 'es' && r.questions_es) || r.questions;
  $('#import-report').innerHTML = `${r.design.components.length} ${t("components")}, ${Object.keys(r.design.nets).length} ${t("nets")}.` + (missing.length ? `<ul class="notes">${missing.map((q) => `<li>${esc(q)}</li>`).join('')}</ul>` : ' ' + t('Nothing missing.'));
}));

function recordHref(id) { return workbenchUrl('record', id); }
function recordLink(id) {
  return `<span class="record-ref"><a href="${esc(recordHref(id))}">${t('Record')} <code>${esc(id)}</code></a></span>`;
}
function recordTitle(record) {
  return record.name?.trim() || t('Unnamed design');
}
// ---------- what the editor holds ----------
let current = null;       // the saved design or record the editor started from: { kind, id, uri, revision, name, text }
const DRAFT = 'shannon-draft';
function keepDraft(edited) {
  const text = $('#design').value;
  try { sessionStorage.setItem(DRAFT, JSON.stringify({ text, current, edited })); } catch { /* the draft stays in the page */ }
  showOrigin();
  showDesign();
}
function showOrigin() {
  const line = $('#saved-as');
  $('#btn-save-copy').hidden = current?.kind !== 'design';
  line.replaceChildren();
  if (!current) return;
  const changed = $('#design').value !== current.text;
  line.append([current.kind === 'design' ? `${t('revision')} ${current.revision}` : t('from a record'), changed ? t('with unsaved changes') : ''].filter(Boolean).join(', '));
}
function showDesign() {
  let draft = {};
  try { draft = design(); } catch { return; }
  if (document.activeElement !== $('#firmware-source')) $('#firmware-source').value = draft.firmware?.source || '';
  showBoard();
  $('#state-line').textContent = `${(draft.components || []).length} ${t('components')}, ${Object.keys(draft.nets || {}).length} ${t('nets')}`;
  document.title = (draft.name ? draft.name + ', ' : '') + 'Shannon';
  const proposal = $('#design-proposal');
  if (current?.kind === 'design') proposal.setAttribute('uri', current.uri); else proposal.removeAttribute('uri');
  for (const row of document.querySelectorAll('.list [data-hoard-thing]')) row.setAttribute('aria-current', String(row.dataset.hoardThing === current?.uri));
  const related = $('#design-related');
  if (related.dataset.uri === (current?.kind === 'design' ? current.uri : '')) return;
  related.dataset.uri = current?.kind === 'design' ? current.uri : '';
  related.replaceChildren(...(related.dataset.uri ? [Object.assign(document.createElement('hoard-related'), { lang })] : []));
  related.firstChild?.setAttribute('uri', current.uri);
  related.firstChild?.setAttribute('item-title', current.name);
  related.firstChild?.setAttribute('limit', '6');
}
function setEditor(content, saved, edited = false) {
  const text = JSON.stringify(content, null, 2);
  $('#design').value = text;
  $('#design-name').value = content.name || '';
  current = saved ? { ...saved, text } : null;
  markCustomDesign();
  keepDraft(edited);
  live(0);
}
// Load a saved design into the editor, unless the person has a draft of their own there.
function offerDesign(line, content, saved) {
  const draft = editedDraft();
  const load = () => {
    setEditor(content, saved);
    line.textContent = '';
  };
  if (!draft || draft === JSON.stringify(content, null, 2)) return load();
  line.replaceChildren(t('Your draft is still in the editor.') + ' ', element('button', { type: 'button', class: 'hoard-btn', onclick: load }, t('Load this design in the editor')));
}
function storedDraft() { try { return JSON.parse(sessionStorage.getItem(DRAFT)); } catch { return null; } }
function editedDraft() {
  const stored = storedDraft();
  return stored?.edited && stored.text.trim() && $('#design').value === stored.text ? stored.text : null;
}
function restoreDraft() {
  const stored = storedDraft();
  if (!stored?.text?.trim()) return false;
  $('#design').value = stored.text;
  current = stored.current || null;
  try { $('#design-name').value = JSON.parse(stored.text).name || ''; } catch { /* unfinished JSON */ }
  showOrigin();
  showDesign();
  live(0);
  return true;
}
async function saveDesign(asCopy = false) {
  const content = design();
  const name = $('#design-name').value.trim();
  const saved = await api('/api/designs', { design: content, name: name || null, design_id: !asCopy && current?.kind === 'design' ? current.id : null });
  setEditor(saved.design, { kind: 'design', id: saved.id, uri: saved.uri, revision: saved.revision, name: saved.name });
  void library.refresh();
  return current;
}
// Sending needs an address: a draft that is not saved as it is goes to the library first.
async function ensureSaved(subject) {
  if (subject.saved) return subject.saved;
  const shown = JSON.stringify(subject.design);
  if (current && $('#design').value === current.text && shown === JSON.stringify(design())) return current;
  if (shown === JSON.stringify(design())) return saveDesign();
  const saved = await api('/api/designs', { design: subject.design });
  return { kind: 'design', id: saved.id, uri: saved.uri, revision: saved.revision, name: saved.name };
}
$('#btn-save').addEventListener('click', () => run(t('Save'), () => saveDesign()));
$('#btn-save-copy').addEventListener('click', () => run(t('Save'), () => saveDesign(true)));
async function publish(saved, say) {
  say(t('Publishing…'));
  try {
    const answer = await api(`/api/${saved.kind}s/${saved.id}/publish`, {});
    if (answer.ok) say(t('Published in central memory.'));
    else if (answer.kind === 'private') say(t('Private item: it is not published.'));
    else if (['app_down', 'hub_down', 'app_missing'].includes(answer.kind)) say(t('The central memory is not running.') + (answer.queued ? ' ' + t('The publication is queued.') : ''));
    else say(t('The central memory could not answer.'));
  } catch (error) { say(error.message); }
}
async function showEnclosures(record) {
  const box = $('#record-enclosures');
  const rows = await api(`/api/records/${encodeURIComponent(record.id)}/enclosures`).catch(() => []);
  if (!rows.length) return;
  box.replaceChildren(element('h3', {}, t('Attached enclosures')), ...rows.map((row) => {
    const model = row.model_facts, study = row.study_facts;
    const block = element('div', { class: 'attached', id: 'enclosure-' + row.id, tabindex: '-1' },
      element('p', {}, refLink(row.model, model?.name || t('Open the model')), `, ${t('revision')} ${row.model.revision}`,
        model?.outer_mm ? `, ${model.outer_mm.map((side) => fmt(side)).join(' × ')} mm` : ''));
    if (model && 'fits' in model) block.append(element('p', { class: model.fits ? 'ok' : 'bad' },
      model.fits ? `${t('The board fits, with a total margin of')} ${fmt(model.margin_mm)} mm` : t('The board does not fit in this case.')));
    if (row.study) {
      const values = (study?.quantities || []).map((item) => `${t(item.quantity).replaceAll('_', ' ')} ${fmt(item.value, 4)} ${item.unit}`).join(', ');
      block.append(element('p', {}, refLink(row.study, study?.name || t('Open the study')), values ? `: ${values}` : ''));
      if (study?.same_geometry === false) block.append(element('p', { class: 'warn' }, t('The study used another model or another revision of it.')));
    }
    if (!model || (row.study && !study)) {
      const status = element('span', { role: 'status', class: 'muted' });
      block.append(element('div', { class: 'row' }, element('button', { type: 'button', class: 'hoard-btn', onclick: async () => {
        status.textContent = t('Checking…');
        const answer = await api(`/api/records/${encodeURIComponent(record.id)}/enclosures/${row.id}/refresh`, {}).catch(() => ({}));
        if (answer.updated) showEnclosures(record);
        else status.textContent = t('Their apps are not answering.');
      } }, t('Check the fit and the study')), status));
    }
    return block;
  }));
  const linked = query.get('enclosure') && $('#enclosure-' + CSS.escape(query.get('enclosure')));
  if (linked) arrive(linked, t('Attached enclosures'));
}
async function openDesign(id) {
  try {
    const saved = await api('/api/designs/' + encodeURIComponent(id));
    const link = { kind: 'design', id: saved.id, uri: saved.uri, revision: saved.revision, name: saved.name };
    offerDesign($('#status'), saved.design, link);
    const component = query.get('component');
    if (component) await components.show({ design: saved.design, ref: component, saved: link });
  } catch (error) {
    setStatus(t(error.status === 404 ? 'This item is no longer available.' : 'The design could not be loaded.'), 'bad');
  }
}
const components = setupComponents({ api, design, download, ensureSaved, fmt, tab, amend, unchanged: () => current && $('#design').value === current.text ? current : null });
const library = setupLibrary({ api, design, openDesign, run, tab, workbenchUrl });

function showRecord(record) {
  const panel = $('#record-open');
  const output = record.output || {}, title = recordTitle(record);
  const facts = [
    ['kind', t(record.kind)], ['saved', savedDate(record.created)],
    ['verdict', t(output.verdict)], ['errors', output.errors], ['warnings', output.warnings],
  ].filter(([, value]) => value !== undefined && value !== null && value !== '');
  panel.dataset.record = record.id;
  panel.innerHTML = `<h3 id="record-title" data-hoard-links="off">${esc(title)}</h3>
    <dl class="figures">${facts.map(([label, value]) => `<dt>${t(label)}</dt><dd>${esc(value)}</dd>`).join('')}</dl>
    <p class="muted" id="record-editor"></p>
    <div class="row"><button id="copy-record" class="hoard-btn">${t('Copy address')}</button>
      <button id="record-components" class="hoard-btn">${t('Components')}</button>
      <button id="record-publish" class="hoard-btn">${t('Publish')}</button>
      <button id="record-delete" class="hoard-btn">${t('Delete')}</button>
      <a target="_blank" rel="noopener" href="/api/records/${encodeURIComponent(record.id)}">${t('Open JSON')}</a>
      <button id="jump-related" class="hoard-btn" hidden></button></div>
    <p id="record-message" class="muted" role="status" hidden></p>
    <div id="record-enclosures"></div>
    <details><summary>${t('The saved result')}</summary><pre data-hoard-links="on" lang="en"></pre></details>`;
  panel.setAttribute('aria-labelledby', 'record-title');
  panel.removeAttribute('aria-label');
  const details = panel.querySelector('details');
  details.addEventListener('toggle', () => {
    if (details.open) details.querySelector('pre').textContent = JSON.stringify(output, null, 2);
  }, { once: true });
  const say = (message) => {
    const status = $('#record-message');
    status.hidden = false;
    status.textContent = message;
  };
  const saved = { kind: 'record', id: record.id, uri: record.uri, name: title };
  $('#copy-record').addEventListener('click', () => copyAddress(record.uri, say));
  $('#record-components').addEventListener('click', () => components.show({ design: record.design, saved }));
  $('#record-publish').addEventListener('click', () => publish(saved, say));
  $('#record-delete').addEventListener('click', async () => {
    if (!confirm(`${t('Delete this record?')}\n${title}`)) return;
    try {
      await api('/api/records/' + encodeURIComponent(record.id), undefined, false, 'DELETE');
      panel.hidden = $('#tab-records').hidden = true;
      window.history.replaceState(null, '', query.has('lang') ? '/?lang=' + lang : '/');
      tab('components');
      void loadRecords();
    } catch (error) { say(error.message); }
  });
  panel.append(relatedPanel(record, $('#jump-related')));
  showEnclosures(record);
  offerDesign($('#record-editor'), record.design, saved);
  if ($('#tab-records').getAttribute('aria-selected') === 'true') arrive(panel, title);
}
function retryButton(action) {
  const retry = document.createElement('button');
  retry.className = 'hoard-btn';
  retry.textContent = t('Retry');
  retry.addEventListener('click', action);
  return retry;
}
async function openRecord(id) {
  const panel = $('#record-open');
  panel.hidden = false;
  $('#tab-records').hidden = false;
  showList('records');
  tab('records');
  panel.setAttribute('aria-label', t('Record details'));
  panel.setAttribute('aria-busy', 'true');
  panel.textContent = t('Loading…');
  try {
    const record = await api('/api/records/' + encodeURIComponent(id));
    showRecord(record);
    const component = query.get('component');
    if (component) await components.show({ design: record.design, ref: component, saved: { kind: 'record', id: record.id, uri: record.uri, name: recordTitle(record) } });
  } catch (error) {
    const message = t(error.status === 404 ? 'This item is no longer available.' : 'The record could not be loaded.');
    panel.innerHTML = `<p class="bad" role="alert">${message}</p>`;
    if (error.status !== 404) panel.append(retryButton(() => openRecord(id)));
    if ($('#tab-records').getAttribute('aria-selected') === 'true') panel.focus();
  } finally {
    panel.removeAttribute('aria-busy');
  }
}
let recordsTurn = 0;
async function loadRecords() {
  const turn = ++recordsTurn;
  const list = $('#records-list');
  list.setAttribute('aria-busy', 'true');
  if (!list.childElementCount) list.textContent = t('Loading…');
  try {
    const everything = await api('/api/records?limit=400');
    if (turn !== recordsTurn) return;
    const words = $('#records-search').value.trim().toLocaleLowerCase().split(/\s+/).filter(Boolean);
    const kind = $('#records-kind').value;
    const records = everything.filter((record) => (!kind || record.kind === kind) && words.every((word) => recordTitle(record).toLocaleLowerCase().includes(word))).slice(0, 60);
    $('#records-filter').hidden = !everything.length;
    list.innerHTML = records.length ? records.map((record) => `<a class="h-fila row2" href="${esc(recordHref(record.id))}" data-hoard-thing="${esc(record.uri)}" data-hoard-type="document" data-hoard-title="${esc(recordTitle(record))}" aria-current="${record.id === query.get('record')}"><span>${esc(recordTitle(record))}</span><small>${esc(t(record.kind))}, ${esc(savedDate(record.created))}</small></a>`).join('') : 
      `<p class="muted">${t(everything.length ? 'No record matches the filter.' : 'No saved checks yet.')}</p>`;
  } catch {
    list.innerHTML = `<p class="bad" role="alert">${t('The records could not be loaded.')}</p>`;
    list.append(retryButton(loadRecords));
  } finally {
    if (turn === recordsTurn) list.removeAttribute('aria-busy');
  }
}

window.hoardCopilot = {
  context: async () => ({
    editor: { kind: 'electronic_design', draft: $('#design').value },
    view: { selected_example: $('#example').value,
      last_operation: lastOperation && structuredClone(lastOperation) },
  }),
};
function showList(name) {
  for (const button of document.querySelectorAll('[data-list]')) button.setAttribute('aria-pressed', String(button.dataset.list === name));
  for (const kind of ['designs', 'records']) $('#list-' + kind).hidden = kind !== name;
}
for (const button of document.querySelectorAll('[data-list]')) button.addEventListener('click', () => showList(button.dataset.list));
{
  const other = lang === 'es' ? 'en' : 'es', next = new URL(location.href), link = $('#language');
  next.searchParams.set('lang', other);
  link.href = next; link.lang = other; link.textContent = other === 'en' ? 'English' : 'Español';
}
// A netlist dropped anywhere on the page is imported.
addEventListener('dragover', (event) => { if ([...event.dataTransfer.types].includes('Files')) event.preventDefault(); });
addEventListener('drop', (event) => {
  const file = [...event.dataTransfer.files].find((item) => /\.net$/i.test(item.name));
  if (!file) return;
  event.preventDefault();
  event.stopPropagation();
  const box = new DataTransfer();
  box.items.add(file);
  $('#net-file').files = box.files;
  $('#new-design').open = true;
  $('#btn-import').click();
}, true);
document.addEventListener('hoard-proposal-applied', () => { if (current?.kind === 'design') void openDesign(current.id); });
document.addEventListener('hoard-proposal-select', ({ detail }) => {
  const [section, name] = (detail?.change?.path || '').split('/').map(decodeURIComponent);
  if (section === 'components') { tab('components'); components.pickOut({ ref: name }); } else if (section === 'nets') { tab('components'); components.pickOut({ net: name }); } else if (section === 'firmware') tab('firmware');
});
const command = (id, title, run, extra = {}) => ({ id, title, run, ...extra });
window.hoardGestures = Object.assign(window.hoardGestures || {}, {
  ctrlK: true,
  actions: (things) => [
    command('check', { es: 'Comprobar y guardar la comprobación', en: 'Check and keep the check' }, () => $('#btn-check').click(), { icon: 'ok', keywords: 'errores cableado check wiring' }),
    command('save', { es: 'Guardar el diseño', en: 'Save the design' }, () => $('#btn-save').click(), { icon: 'save' }),
    command('add', { es: 'Añadir un componente', en: 'Add a component' }, () => { tab('components'); components.add(); }, { icon: 'plus' }),
    command('sensor', { es: 'Ver la precisión del sensor', en: 'See the sensor accuracy' }, () => tab('sensor'), { icon: 'chart' }),
    command('header', { es: 'Generar la tabla para el firmware', en: 'Generate the firmware table' }, () => { tab('firmware'); $('#btn-header').click(); }, { icon: 'code' }),
    ...(things.length === 1 && things[0].app === 'shannon' && things[0].kind === 'design'
      ? [command('compare', { es: 'Comparar con el diseño abierto', en: 'Compare with the open design' }, () => library.compareWith({ uri: things[0].uri }), { icon: 'chart' }),
        command('delete', { es: 'Eliminar este diseño', en: 'Delete this design' }, () => library.remove({ id: things[0].id, name: things[0].title }), { icon: 'trash', danger: true })] : []),
  ],
  open: (thing) => { if (thing.app !== 'shannon' || !['design', 'record'].includes(thing.kind)) return false; location.href = workbenchUrl(thing.kind, thing.id); },
});
enhance($('#stage'), { lang });
enhance($('#import-report'), { lang });
const linkedRecord = query.get('record');
const linkedExample = linkedRecord === null ? query.get('example') : null;
const linkedDesign = query.get('design'), linkedPart = query.get('part');
const restored = restoreDraft();
for (const field of ['#records-search', '#records-kind']) $(field).addEventListener('input', loadRecords);
loadExamples(linkedExample, linkedRecord === null && !linkedDesign && !restored).catch(() => setStatus(t('The examples could not be loaded.'), 'bad'));
if (linkedRecord !== null) openRecord(linkedRecord);
else if (linkedDesign) openDesign(linkedDesign);
else if (linkedPart) library.partPage(linkedPart).catch(() => setStatus(t('The designs could not be loaded.'), 'bad'));
else if (query.get('view') === 'records') showList('records');
void library.refresh();
void loadRecords();
