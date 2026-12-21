// Components tab: wiring map, component list and what is sent from it to the workshop, the project and the 3D studio.
import { lang, t } from './workbench-copy.js';
import { wiringMap } from './wiring-map.js';
import { panel } from './frame.js';

const APPS = { atlas: "Atlas's Hoard", dantzig: "Dantzig's Hoard", vulcan: "Vulcan's Hoard", maxwell: "Maxwell's Hoard" };
const plain = (text) => text.replaceAll(' · ', ', ');
const OFFLINE = new Set(['app_down', 'hub_down', 'app_missing']);

export function element(name, attributes = {}, ...children) {
  const node = document.createElement(name);
  for (const [key, value] of Object.entries(attributes)) {
    if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
    else if (value === true) node.setAttribute(key, '');
    else if (value !== false && value != null) node.setAttribute(key, value);
  }
  node.append(...children.filter((child) => child != null));
  return node;
}
export function refLink(ref, title) {
  return element('a', { href: ref.locator ? ref.uri + '#' + encodeURIComponent(ref.locator) : ref.uri }, title);
}

const FIELDS = {
  resistor: ['value', 'tolerance'], capacitor: ['value', 'tolerance'], ntc: ['r25', 'beta', 'tolerance', 'beta_tolerance'], led: ['vf'],
  source: ['voltage', 'tolerance', 'max_ma'], regulator: ['part', 'vout', 'dropout', 'max_ma'], mcu: ['part'], connector: [], generic: ['part'],
};
const STARTS = {
  resistor: { value: '10k', tolerance: 0.01 }, capacitor: { value: '100n' }, ntc: { r25: '10k', beta: 3950, tolerance: 0.01 }, led: { vf: 2 }, source: { voltage: 5, max_ma: 500 },
  regulator: { part: 'ams1117_3v3' }, mcu: { part: 'esp32_devkit_v1' }, connector: { pins: ['1', '2'] }, generic: { pins: ['1', '2'] },
};
const LETTERS = { resistor: 'R', capacitor: 'C', ntc: 'RT', led: 'D', source: 'PS', regulator: 'U', mcu: 'U', connector: 'J', generic: 'X' };
const PINS = { resistor: ['1', '2'], capacitor: ['1', '2'], ntc: ['1', '2'], led: ['A', 'K'], source: ['+', '-'], regulator: ['IN', 'OUT', 'GND'] };

export function setupComponents({ api, design, download, ensureSaved, fmt, tab, amend, unchanged }) {
  const picked = document.querySelector('#pick'), send = document.querySelector('#send');
  let marks = new Map(), boards = null;
  const pane = document.querySelector('#pane-components');
  let subject = null;                 // what the tab shows: { design, saved }
  let listing = null, pick = null, grouped = false, back = null;
  let projects = null;

  async function show(next = {}) {
    subject = { design: next.design || design(), saved: next.saved || null };
    listing = await api('/api/components', { design: subject.design });
    pick = next.ref ? { ref: next.ref } : next.net ? { net: next.net } : null;
    back = next.back || null;
    draw();
    tab('components');
    reveal(false);
    return !next.ref || listing.lines.some((line) => line.line_id === next.ref);
  }
  // Draw again after an edit or a check, without moving the person.
  async function refresh(next, issues = []) {
    if (!boards) {
      const known = await api('/api/parts').catch(() => null);
      const listed = (group) => Object.entries(group || {}).map(([id, value]) => ({ id, ...value }));
      if (known) boards = { mcus: listed(known.boards), regulators: listed(known.regulators) };
    }
    const answer = await api('/api/components', { design: next });
    subject = { design: next, saved: unchanged() };
    listing = answer;
    marks = new Map();
    const refs = new Set(listing.lines.map((line) => line.line_id));
    for (const issue of issues) {
      const where = String(issue.where || ''), ref = where.split('.')[0];
      const key = refs.has(ref) ? ref : listing.nets[where] ? where : null;
      if (key && marks.get(key) !== 'error') marks.set(key, issue.level);
    }
    if (pick?.ref && !refs.has(pick.ref) || pick?.net && !listing.nets[pick.net]) pick = null;
    const at = pane.querySelector('.map-scroll')?.scrollLeft || 0;
    draw();
    pane.querySelector('.map-scroll').scrollLeft = at;
  }
  function pickOut(next) {
    choose(next);
    reveal(false);
  }
  function add(kind = 'resistor') {
    const refs = new Set(design().components.map((part) => String(part.ref)));
    let number = 1;
    while (refs.has(LETTERS[kind] + number)) number++;
    const ref = LETTERS[kind] + number;
    pick = { ref };
    amend((draft) => { draft.components.push({ ref, kind, ...structuredClone(STARTS[kind]) }); });
  }
  function reveal(focus) {
    const part = pick?.ref && pane.querySelector(`.part[data-ref="${CSS.escape(pick.ref)}"]`);
    const scroller = pane.querySelector('.map-scroll');
    if (part) scroller.scrollLeft = part.querySelector('rect').x.baseVal.value - scroller.clientWidth / 2 + 40;
    if (focus) picked.querySelector('#pick-detail').focus({ preventScroll: false });
  }
  function choose(next) {
    const scroll = pane.querySelector('.map-scroll').scrollLeft;
    pick = pick && next && pick.ref === next.ref && pick.net === next.net ? null : next;
    draw();
    pane.querySelector('.map-scroll').scrollLeft = scroll;
    if (matchMedia('(max-width: 760px)').matches && pick) panel('inspector');
  }

  function pinButton(text, value) {
    return element('button', { type: 'button', class: 'link', onclick: () => choose(value) }, text);
  }
  function detail() {
    const box = element('div', { id: 'pick-detail', tabindex: '-1', role: 'status' });
    if (back) box.append(element('button', { type: 'button', class: 'h-btn', onclick: back }, t('Back to the finding')));
    if (pick?.ref) {
      const line = listing.lines.find((row) => row.line_id === pick.ref);
      if (!line) {
        box.append(element('p', { class: 'bad' }, `${t('This design has no component')} ${pick.ref}`));
        return box;
      }
      box.append(element('div', { class: 'side-head' }, element('h2', {}, line.line_id), element('span', { class: 'muted' }, plain(line.description))), fields(line.line_id));
      const source = design().components.find((part) => String(part.ref) === line.line_id) || {};
      const nets = Object.keys(listing.nets), joined = new Map(line.connections.map((pin) => [pin.pin, pin.net]));
      const board = boards && [...boards.mcus, ...boards.regulators].find((item) => item.id === source.part);
      const names = [...new Set([...joined.keys(), ...(source.pins || PINS[source.kind] || (Array.isArray(board?.pins) ? board.pins.map((pin) => pin.name || pin) : Object.keys(board?.pins || {})))])].map(String);
      box.append(element('table', { class: 'pins' }, element('tbody', {}, ...names.map((pin) => {
        const net = joined.get(pin);
        const others = net ? listing.nets[net].filter((other) => other !== `${line.line_id}.${pin}`) : [];
        const choice = element('select', { 'aria-label': `${t('net')} ${line.line_id}.${pin}`, onchange: (event) => connect(line.line_id, pin, event.target.value) },
          element('option', { value: '' }, t('not connected')), ...nets.map((name) => element('option', { value: name, selected: name === net }, name)), element('option', { value: '+' }, t('new net…')));
        const cell = element('td', { class: 'others' });
        others.slice(0, 6).forEach((other, index) => cell.append(index ? ', ' : '', pinButton(other, { ref: other.slice(0, other.lastIndexOf('.')) })));
        if (others.length > 6) cell.append(` +${others.length - 6}`);
        return element('tr', {}, element('th', { scope: 'row' }, pin), element('td', {}, choice), cell);
      }))));
      box.append(element('div', { class: 'row' }, element('button', { type: 'button', class: 'h-btn h-btn-0 h-btn-s', onclick: () => navigator.clipboard.writeText(line.part_uri).catch(() => {}), title: line.part_uri }, t('Copy part address')),
        element('a', { class: 'h-btn h-btn-0 h-btn-s', href: line.part_uri }, t('Where it is used')),
        element('button', { type: 'button', class: 'h-btn h-btn-x h-btn-s', onclick: () => { const gone = line.line_id; pick = null; amend((draft) => {
          draft.components = draft.components.filter((part) => String(part.ref) !== gone);
          for (const name of Object.keys(draft.nets || {})) draft.nets[name] = draft.nets[name].filter((pin) => pin.slice(0, pin.lastIndexOf('.')) !== gone);
        }); } }, t('Remove'))));
    } else if (pick?.net && listing.nets[pick.net]) {
      const list = element('p');
      listing.nets[pick.net].forEach((pin, index) => list.append(index ? ', ' : '', pinButton(pin, { ref: pin.slice(0, pin.lastIndexOf('.')) })));
      box.append(element('div', { class: 'side-head' }, element('h2', {}, pick.net), element('span', { class: 'muted' }, t('net'))), list);
    } else {
      box.append(element('p', { class: 'muted' }, t('Select a component or a net to see what it connects to.')));
    }
    return box;
  }

  function fields(ref) {
    const source = design().components.find((part) => String(part.ref) === ref) || {};
    const known = { mcu: boards?.mcus, regulator: boards?.regulators }[source.kind];
    const names = [...(FIELDS[source.kind] || []), 'label'];
    return element('div', { class: 'part-fields' }, ...names.map((name) => {
      const value = source[name];
      const write = (event) => amend((draft) => {
        const part = draft.components.find((item) => String(item.ref) === ref);
        const text = event.target.value.trim();
        if (!text) delete part[name];
        else part[name] = name.endsWith('tolerance') ? Number(text.replace(',', '.')) / 100 : /^-?\d+([.,]\d+)?$/.test(text) && !['label', 'part'].includes(name) ? Number(text.replace(',', '.')) : text;
      });
      const shown = name.endsWith('tolerance') && value != null ? String(+(value * 100).toPrecision(6)) : value ?? '';
      const field = name === 'part' && Array.isArray(known)
        ? element('select', { onchange: write }, ...[...(known.some((item) => item.id === value) ? [] : [{ id: value ?? '', label: value || t('Choose one') }]), ...known].map((item) => element('option', { value: item.id, selected: item.id === value }, item.label || item.id)))
        : element('input', { value: shown, onchange: write });
      return element('label', { class: 'h-dato' }, element('span', {}, t('field_' + name)), field);
    }));
  }
  function connect(ref, pin, net) {
    const name = net === '+' ? prompt(t('Name of the new net'))?.trim() : net;
    if (net === '+' && !name) return draw();
    amend((draft) => {
      draft.nets ??= {};
      for (const key of Object.keys(draft.nets)) draft.nets[key] = draft.nets[key].filter((item) => item !== `${ref}.${pin}`);
      if (name) (draft.nets[name] ??= []).push(`${ref}.${pin}`);
      for (const key of Object.keys(draft.nets)) if (!draft.nets[key].length) delete draft.nets[key];
    });
  }

  function table() {
    const number = new Intl.NumberFormat(lang);
    const heads = grouped ? ['quantity', 'component', 'references'] : ['reference', 'component', 'tolerance', 'quantity'];
    const rows = grouped
      ? listing.groups.map((group) => element('tr', {}, element('td', {}, number.format(group.quantity)),
        element('td', {}, plain(group.description)), element('td', {}, group.refs.join(', '))))
      : listing.lines.map((line) => element('tr', { 'aria-selected': String(pick?.ref === line.line_id), onclick: () => choose({ ref: line.line_id }) },
        element('td', {}, element('b', {}, line.line_id)),
        element('td', {}, plain(line.description), line.missing.length ? element('span', { class: 'warn' }, `, ${t('value missing')}`) : null,
          line.fitted ? null : element('span', { class: 'muted' }, `, ${t('external supply')}`)),
        element('td', {}, line.tolerance == null ? '' : `±${fmt(line.tolerance * 100)} %`),
        element('td', { class: 'h-num' }, number.format(line.quantity))));
    return element('table', { id: 'component-table', class: 'h-tabla' }, element('thead', {}, element('tr', {}, ...heads.map((head) => element('th', { class: head === 'quantity' && !grouped ? 'h-num' : null }, t(head))))), element('tbody', {}, ...rows));
  }

  function draw() {
    const toggle = element('button', { type: 'button', class: 'h-btn h-btn-s', 'aria-pressed': String(grouped), onclick: () => {
      grouped = !grouped;
      draw();
    } }, t('Group equal parts'));
    const csv = element('button', { type: 'button', class: 'h-btn h-btn-0 h-btn-s', onclick: async () => {
      download('components.csv', await api('/api/components.csv', { design: subject.design }, true), 'text/csv');
    } }, t('Download CSV'));
    const kinds = element('select', { 'aria-label': t('Add a component'), onchange: (event) => { if (event.target.value) add(event.target.value); } },
      element('option', { value: '' }, t('Add a component')), ...Object.keys(STARTS).map((kind) => element('option', { value: kind }, t('kind_' + kind))));
    pane.replaceChildren(
      element('div', { class: 'map-scroll', tabindex: '0', role: 'region', 'aria-label': t('Wiring map'), 'data-look': 'data' }, wiringMap(listing, pick, choose, marks)),
      element('div', { class: 'map-bar' }, kinds, toggle, csv, element('span', { class: 'muted' }, `${listing.total} ${t('parts to fit')}`)), table());
    picked.replaceChildren(detail());
    if (!send.firstChild) send.append(sending());
  }

  // ---------- sending ----------
  function outcome(status, answer, retry) {
    status.replaceChildren();
    if (answer.status === 'done') {
      status.className = 'ok';
      status.append(t('Delivered.') + ' ', refLink(answer.result, t('Open the result')));
      for (const ref of answer.outputs || []) status.append(', ', refLink(ref, t('Open the model')));
      return;
    }
    status.className = 'bad';
    const name = APPS[answer.app] || t('The destination');
    if (OFFLINE.has(answer.code) && answer.app && answer.code !== 'hub_down') {
      status.append(`${name} ${t('is stopped.')} `, element('button', { type: 'button', class: 'h-btn', onclick: async (event) => {
        event.target.disabled = true;
        event.target.textContent = t('Starting…');
        const started = await api(`/api/family/start/${answer.app}`, {}).catch(() => ({ ok: false }));
        if (started.ok) await retry();
        else status.textContent = `${name} ${t('could not be started.')}`;
      } }, t('Start it and send')));
    } else if (answer.code === 'hub_down') status.append(t('The Hub is not answering.'));
    else if (answer.code === 'timeout') status.append(`${name} ${t('is taking too long. Send again to recover the answer.')}`);
    else status.append(`${name}: ${answer.error || answer.code || t('The request could not be completed.')}`);
  }
  function action(label, path, body) {
    const status = element('span', { role: 'status' });
    const button = element('button', { type: 'button', class: 'h-btn', onclick: async () => {
      button.disabled = true;
      status.className = 'muted';
      status.textContent = t('Sending…');
      try {
        subject.saved = await ensureSaved(subject);
        outcome(status, await api(`/api/${subject.saved.kind}s/${subject.saved.id}/${path}`, body()), () => button.onclick?.() || button.click());
        void history();
      } catch (error) {
        status.className = 'bad';
        status.textContent = error.message;
      } finally { button.disabled = false; }
    } }, label);
    return element('div', { class: 'row' }, button, status);
  }
  const sent = element('div');
  async function history() {
    sent.replaceChildren();
    if (!subject.saved) return;
    const names = { plan_from_parts: 'Workshop lot', register_design_table: 'Component table', build_enclosure: 'Enclosure' };
    const rows = await api(`/api/${subject.saved.kind}s/${subject.saved.id}/deliveries`).catch(() => []);
    if (!rows.length) return;
    sent.append(element('h3', {}, t('Sent from this design')), element('ul', { class: 'notes' }, ...rows.map((row) => {
      const what = t(names[row.action] || row.action) + (row.payload.quantity ? ` × ${row.payload.quantity}, ${row.payload.requested_by}` : '');
      return element('li', {}, row.response.status === 'done' ? refLink(row.response.result, what) : `${what}, ${t('not confirmed')}`);
    })));
  }
  function sending() {
    const project = element('select', { id: 'send-project' }, element('option', { value: '' }, t('New project named after the design')));
    const note = element('span', { class: 'muted' });
    async function loadProjects() {
      projects ??= await api('/api/projects').catch(() => ({ ok: false, projects: [] }));
      if (!projects.ok) {
        note.textContent = t('The project list is not available now.');
        projects = null;
        return;
      }
      project.append(...projects.projects.map((row, index) => element('option', { value: index }, row.name)));
    }
    const place = () => {
      const row = project.value === '' ? null : projects.projects[project.value];
      return row ? { project: row.project, scope: row.scope } : {};
    };
    const quantity = element('input', { type: 'number', min: 1, step: 1, value: 1, id: 'send-quantity' });
    const due = element('input', { type: 'date', id: 'send-date', value: new Date(Date.now() + 7 * 864e5).toISOString().slice(0, 10) });
    const block = element('details', { class: 'sending' }, element('summary', {}, t('Send to other apps')),
      element('label', { class: 'h-dato' }, element('span', {}, t('Project')), project), note,
      element('label', { class: 'h-dato' }, element('span', {}, t('Units to build')), quantity), element('label', { class: 'h-dato' }, element('span', {}, t('Wanted by')), due),
      action(t('Plan a workshop lot'), 'send/parts', () => ({ ...place(), quantity: Number(quantity.value), requested_by: due.value })),
      action(t('Save the table in the project'), 'send/table', place),
      action(t('Make the enclosure in the 3D studio'), 'build-enclosure', () => ({})), sent);
    block.addEventListener('toggle', () => { if (block.open) { void loadProjects(); void history(); } }, { once: true });
    return block;
  }

  return { show, refresh, pickOut, add };
}
