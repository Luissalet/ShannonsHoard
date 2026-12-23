// Components tab: wiring map, component list and what is sent from it to the workshop, the project and the 3D studio.
import { lang, t } from './workbench-copy.js';
import { wiringMap } from './wiring-map.js';

const APPS = { atlas: "Atlas's Hoard", dantzig: "Dantzig's Hoard", vulcan: "Vulcan's Hoard", maxwell: "Maxwell's Hoard" };
const OFFLINE = new Set(['app_down', 'hub_down', 'app_missing']);
// What each kind of component lets one change, what a new one starts with, its reference letter and its pins.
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

export function setupComponents({ api, design, download, ensureSaved, fmt, tab, write }) {
  const pane = document.querySelector('#pane-components');
  let subject = null;                 // what the tab shows: { design, saved }
  let listing = null, pick = null, grouped = false, back = null;
  let projects = null;
  let boards = null, failed = '';

  // Only what the editor holds can be changed here: a finding or a saved record shows its own copy.
  const editable = () => {
    try { return JSON.stringify(subject.design) === JSON.stringify(design()); } catch { return false; }
  };
  // Change the design through the editor, and only if the server still reads it as a design.
  async function amend(change, next = pick) {
    const draft = design();
    draft.components ??= [];
    change(draft);
    const scroll = pane.querySelector('.map-scroll').scrollLeft;
    failed = '';
    try {
      listing = await api('/api/components', { design: draft });
      write(draft);
      subject = { design: draft, saved: null };
      pick = next;
    } catch (error) {
      failed = error.message;
    }
    draw();
    pane.querySelector('.map-scroll').scrollLeft = scroll;
  }
  async function loadBoards() {
    if (boards) return;
    const known = await api('/api/parts').catch(() => null);
    const listed = (group) => Object.entries(group || {}).map(([id, value]) => ({ id, ...value }));
    if (known) boards = { mcu: listed(known.boards), regulator: listed(known.regulators) };
  }
  function add(kind) {
    const refs = new Set(design().components?.map((part) => String(part.ref)));
    let number = 1;
    while (refs.has(LETTERS[kind] + number)) number++;
    const ref = LETTERS[kind] + number;
    void amend((draft) => { draft.components.push({ ref, kind, ...structuredClone(STARTS[kind]) }); }, { ref });
  }
  function fields(source) {
    const names = [...(FIELDS[source.kind] || []), 'label'];
    return element('div', { class: 'fields' }, ...names.map((name) => {
      const value = source[name], percent = name.endsWith('tolerance'), id = 'part-' + name;
      const write_ = (event) => {
        const text = event.target.value.trim();
        const next = percent ? Number(text.replace(',', '.')) / 100 : /^-?\d+([.,]\d+)?$/.test(text) && !['label', 'part'].includes(name) ? Number(text.replace(',', '.')) : text;
        void amend((draft) => {
          const part = draft.components.find((item) => String(item.ref) === String(source.ref));
          if (!text) delete part[name];
          else part[name] = next;
        });
      };
      const known = name === 'part' ? boards?.[source.kind] : null;
      const field = known
        ? element('select', { id, onchange: write_ }, ...[...(known.some((item) => item.id === value) ? [] : [{ id: value ?? '', label: value || t('Choose one') }]), ...known]
          .map((item) => element('option', { value: item.id, selected: item.id === value }, item.label || item.id)))
        : element('input', { id, value: percent && value != null ? String(+(value * 100).toPrecision(6)) : value ?? '', onchange: write_ });
      return element('div', {}, element('label', { for: id }, t('field_' + name)), field);
    }));
  }
  function connect(ref, pin, net) {
    const name = net === '+' ? prompt(t('Name of the new net'))?.trim() : net;
    if (net === '+' && !name) return draw();
    void amend((draft) => {
      draft.nets ??= {};
      for (const key of Object.keys(draft.nets)) draft.nets[key] = draft.nets[key].filter((item) => item !== `${ref}.${pin}`);
      if (name) (draft.nets[name] ??= []).push(`${ref}.${pin}`);
      for (const key of Object.keys(draft.nets)) if (!draft.nets[key].length) delete draft.nets[key];
    });
  }
  function remove(ref) {
    void amend((draft) => {
      draft.components = draft.components.filter((part) => String(part.ref) !== ref);
      for (const name of Object.keys(draft.nets || {})) {
        draft.nets[name] = draft.nets[name].filter((pin) => pin.slice(0, pin.lastIndexOf('.')) !== ref);
        if (!draft.nets[name].length) delete draft.nets[name];
      }
    }, null);
  }
  // The pins of a component, each with the net it goes to.
  function wiring(line, source) {
    const nets = Object.keys(listing.nets), joined = new Map(line.connections.map((pin) => [pin.pin, pin.net]));
    const board = boards?.[source.kind]?.find((item) => item.id === source.part);
    const own = source.pins || PINS[source.kind] || (Array.isArray(board?.pins) ? board.pins.map((pin) => pin.name || pin) : Object.keys(board?.pins || {}));
    const names = [...new Set([...joined.keys(), ...own])].map(String);
    const rows = names.map((pin) => {
      const net = joined.get(pin);
      const cell = element('td', {});
      (net ? listing.nets[net].filter((other) => other !== `${line.line_id}.${pin}`) : []).forEach((other, index) => cell.append(index ? ', ' : '', pinButton(other, { ref: other.slice(0, other.lastIndexOf('.')) })));
      const choice = element('select', { 'aria-label': `${t('net')} ${line.line_id}.${pin}`, onchange: (event) => connect(line.line_id, pin, event.target.value) },
        element('option', { value: '' }, t('not connected')), ...nets.map((name) => element('option', { value: name, selected: name === net }, name)), element('option', { value: '+' }, t('new net…')));
      return element('tr', {}, element('td', {}, pin), element('td', {}, choice), cell);
    });
    return element('table', { class: 'pins' }, element('tr', {}, ...['pin', 'net', 'connected to'].map((name) => element('th', {}, t(name)))), ...rows);
  }

  async function show(next = {}) {
    subject = { design: next.design || design(), saved: next.saved || null };
    listing = await api('/api/components', { design: subject.design });
    await loadBoards();
    failed = '';
    pick = next.ref ? { ref: next.ref } : next.net ? { net: next.net } : null;
    back = next.back || null;
    draw();
    tab('components');
    reveal(Boolean(pick));
    return !next.ref || listing.lines.some((line) => line.line_id === next.ref);
  }
  function reveal(focus) {
    const part = pick?.ref && pane.querySelector(`.part[data-ref="${CSS.escape(pick.ref)}"]`);
    const scroller = pane.querySelector('.map-scroll');
    if (part) scroller.scrollLeft = part.querySelector('rect').x.baseVal.value - scroller.clientWidth / 2 + 40;
    if (focus) pane.querySelector('#pick-detail').focus({ preventScroll: false });
  }
  function choose(next) {
    const scroll = pane.querySelector('.map-scroll').scrollLeft;
    pick = next;
    draw();
    pane.querySelector('.map-scroll').scrollLeft = scroll;
    pane.querySelector('#pick-detail').scrollIntoView({ block: 'nearest' });
  }

  function pinButton(text, value) {
    return element('button', { type: 'button', class: 'link', onclick: () => choose(value) }, text);
  }
  function detail() {
    const box = element('div', { id: 'pick-detail', tabindex: '-1', role: 'status' });
    if (back) box.append(element('button', { type: 'button', class: 'hoard-btn', onclick: back }, t('Back to the finding')));
    if (pick?.ref) {
      const line = listing.lines.find((row) => row.line_id === pick.ref);
      if (!line) {
        box.append(element('p', { class: 'bad' }, `${t('This design has no component')} ${pick.ref}`));
        return box;
      }
      box.append(element('h3', {}, `${line.line_id} · ${line.description}`));
      const source = editable() && subject.design.components.find((part) => String(part.ref) === line.line_id);
      if (source) {
        box.append(fields(source), wiring(line, source));
        box.append(element('p', { class: 'muted' }, t('Part address') + ' ', element('a', { href: line.part_uri }, line.part_uri)));
        box.append(element('div', { class: 'row' }, element('button', { type: 'button', class: 'hoard-btn', onclick: () => remove(line.line_id) }, t('Remove'))));
        return box;
      }
      const rows = line.connections.map((pin) => {
        const others = listing.nets[pin.net].filter((other) => other !== `${line.line_id}.${pin.pin}`);
        const cell = element('td');
        others.forEach((other, index) => cell.append(index ? ', ' : '', pinButton(other, { ref: other.slice(0, other.lastIndexOf('.')) })));
        return element('tr', {}, element('td', {}, pin.pin), element('td', {}, pinButton(pin.net, { net: pin.net })), cell);
      });
      box.append(rows.length
        ? element('table', {}, element('tr', {}, ...['pin', 'net', 'connected to'].map((name) => element('th', {}, t(name)))), ...rows)
        : element('p', { class: 'muted' }, t('No pin is connected.')));
      box.append(element('p', { class: 'muted' }, t('Part address') + ' ', element('a', { href: line.part_uri }, line.part_uri)));
    } else if (pick?.net && listing.nets[pick.net]) {
      const list = element('p');
      listing.nets[pick.net].forEach((pin, index) => list.append(index ? ', ' : '', pinButton(pin, { ref: pin.slice(0, pin.lastIndexOf('.')) })));
      box.append(element('h3', {}, `${t('net')} ${pick.net}`), list);
    } else {
      box.append(element('p', { class: 'muted' }, t('Select a component or a net to see what it connects to.')));
    }
    return box;
  }

  function table() {
    const number = new Intl.NumberFormat(lang);
    const heads = grouped ? ['quantity', 'component', 'references'] : ['reference', 'component', 'tolerance', 'quantity'];
    const rows = grouped
      ? listing.groups.map((group) => element('tr', {}, element('td', {}, `${number.format(group.quantity)} ${t(group.unit)}`),
        element('td', {}, group.description), element('td', {}, group.refs.join(', '))))
      : listing.lines.map((line) => element('tr', { class: pick?.ref === line.line_id ? 'picked' : null },
        element('td', {}, pinButton(line.line_id, { ref: line.line_id })),
        element('td', {}, line.description, line.missing.length ? element('span', { class: 'warn' }, ` · ${t('value missing')}`) : null,
          line.fitted ? null : element('span', { class: 'muted' }, ` · ${t('external supply')}`)),
        element('td', {}, line.tolerance == null ? '' : `±${fmt(line.tolerance * 100)} %`),
        element('td', {}, `${number.format(line.quantity)} ${t(line.unit)}`)));
    return element('table', { id: 'component-table' }, element('thead', {}, element('tr', {}, ...heads.map((head) => element('th', {}, t(head))))), element('tbody', {}, ...rows));
  }

  function draw() {
    const toggle = element('button', { type: 'button', class: 'hoard-btn', 'aria-pressed': String(grouped), onclick: () => {
      grouped = !grouped;
      draw();
    } }, t('Group equal parts'));
    const csv = element('button', { type: 'button', class: 'hoard-btn', onclick: async () => {
      download('components.csv', await api('/api/components.csv', { design: subject.design }, true), 'text/csv');
    } }, t('Download CSV'));
    const kinds = editable() ? element('select', { 'aria-label': t('Add a component'), class: 'add-part', onchange: (event) => { if (event.target.value) add(event.target.value); } },
      element('option', { value: '' }, t('Add a component')), ...Object.keys(STARTS).map((kind) => element('option', { value: kind }, t('kind_' + kind)))) : null;
    pane.replaceChildren(...[
      element('p', { class: 'muted' }, `${listing.name} · ${listing.total} ${t('parts to fit')} · ${Object.keys(listing.nets).length} ${t('nets')}`),
      element('div', { class: 'map-scroll', tabindex: '0', role: 'region', 'aria-label': t('Wiring map') }, wiringMap(listing, pick, choose)),
      failed ? element('p', { class: 'bad', role: 'alert' }, failed) : null,
      detail(), element('div', { class: 'row' }, kinds, toggle, csv), table(), sending()].filter(Boolean));
  }

  // ---------- sending ----------
  function outcome(status, answer, retry) {
    status.replaceChildren();
    if (answer.status === 'done') {
      status.className = 'ok';
      status.append(t('Delivered.') + ' ', refLink(answer.result, t('Open the result')));
      for (const ref of answer.outputs || []) status.append(' · ', refLink(ref, t('Open the model')));
      return;
    }
    status.className = 'bad';
    const name = APPS[answer.app] || t('The destination');
    if (OFFLINE.has(answer.code) && answer.app && answer.code !== 'hub_down') {
      status.append(`${name} ${t('is stopped.')} `, element('button', { type: 'button', class: 'hoard-btn', onclick: async (event) => {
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
    const button = element('button', { type: 'button', class: 'hoard-btn', onclick: async () => {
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
      const what = t(names[row.action] || row.action) + (row.payload.quantity ? ` × ${row.payload.quantity} · ${row.payload.requested_by}` : '');
      return element('li', {}, row.response.status === 'done' ? refLink(row.response.result, what) : `${what} · ${t('not confirmed')}`);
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
      element('label', { for: 'send-project' }, t('Project')), project, note,
      element('div', { class: 'fields' },
        element('div', {}, element('label', { for: 'send-quantity' }, t('Units to build')), quantity),
        element('div', {}, element('label', { for: 'send-date' }, t('Wanted by')), due)),
      action(t('Plan a workshop lot'), 'send/parts', () => ({ ...place(), quantity: Number(quantity.value), requested_by: due.value })),
      action(t('Save the table in the project'), 'send/table', place),
      action(t('Make the enclosure in the 3D studio'), 'build-enclosure', () => ({})), sent);
    block.addEventListener('toggle', () => { if (block.open) { void loadProjects(); void history(); } }, { once: true });
    return block;
  }

  return { show };
}
