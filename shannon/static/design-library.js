// Saved designs, their revisions, and the comparison of the editor with any of them.
import { lang, t } from './workbench-copy.js';
import { element, refLink } from './components.js';

const dates = new Intl.DateTimeFormat(lang === 'es' ? 'es-ES' : 'en', { dateStyle: 'medium', timeStyle: 'short' });

export function setupLibrary({ api, design, openDesign, run, tab, workbenchUrl }) {
  const list = document.querySelector('#designs-list');
  const search = document.querySelector('#designs-search');
  const target = document.querySelector('#compare-with');
  const result = document.querySelector('#compare-result');
  let turn = 0;

  async function refresh() {
    const current = ++turn;
    const rows = await api('/api/designs?q=' + encodeURIComponent(search.value.trim())).catch(() => null);
    if (current !== turn) return;
    if (!rows) {
      list.replaceChildren(element('p', { class: 'bad' }, t('The designs could not be loaded.')),
        element('button', { class: 'h-btn', type: 'button', onclick: refresh }, t('Retry')));
      return;
    }
    if (!rows.length) {
      list.replaceChildren(element('p', { class: 'muted' }, t(search.value.trim() ? 'No design has that name.' : 'No saved designs yet.')));
      return;
    }
    const open = new URLSearchParams(location.search).get('design');
    list.replaceChildren(...rows.map((row) => element('a', { class: 'h-fila row2', href: workbenchUrl('design', row.id), 'data-hoard-thing': row.uri, 'data-hoard-type': 'design', 'data-hoard-title': row.name, 'aria-current': String(row.id === open) },
      element('span', {}, row.name), element('small', {}, `${row.components} ${t('components')}, ${dates.format(new Date(row.updated))}`),
      element('span', { class: 'row-keys' },
        element('button', { class: 'h-btn h-btn-0 h-btn-s', type: 'button', 'aria-label': `${t('Compare with the editor')}: ${row.name}`, onclick: (event) => { event.preventDefault(); void compareWith(row); } }, t('Compare')),
        element('button', { class: 'h-btn h-btn-0 h-btn-x h-btn-s', type: 'button', 'aria-label': `${t('Delete')}: ${row.name}`, onclick: (event) => { event.preventDefault(); void remove(row); } }, t('Delete'))))));
  }
  async function remove(row) {
    if (!confirm(`${t('Delete this design and all its revisions?')}\n${row.name}`)) return;
    await api('/api/designs/' + row.id, undefined, false, 'DELETE').catch(() => {});
    await refresh();
  }
  let timer;
  search.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(refresh, 200); });

  async function choices() {
    const chosen = target.value;
    const [designs, records, examples] = await Promise.all(['/api/designs', '/api/records?limit=40', '/api/examples'].map((path) => api(path).catch(() => [])));
    const group = (label, rows) => rows.length ? element('optgroup', { label: t(label) }, ...rows) : null;
    target.replaceChildren(...[
      group('Designs', designs.map((row) => element('option', { value: row.uri }, row.name))),
      group('Records', records.map((row) => element('option', { value: row.uri }, `${row.name || t('Unnamed design')}, ${t(row.kind)}, ${dates.format(new Date(row.created))}`))),
      group('Worked examples', examples.map((row) => element('option', { value: row.uri }, t(row.title)))),
    ].filter(Boolean));
    if (chosen && [...target.options].some((option) => option.value === chosen)) target.value = chosen;
  }
  async function compareWith(row) {
    tab('compare');
    await choices();
    target.value = row.uri;
    document.querySelector('#btn-compare').click();
  }

  const show = (value) => value == null ? '—' : Array.isArray(value) ? value.join(', ') || '—' : typeof value === 'object' ? JSON.stringify(value) : String(value);
  function changes(title, rows, cells, heads) {
    if (!rows.length) return [];
    return [element('h3', {}, t(title)), element('table', { class: 'h-tabla' }, element('tr', {}, ...heads.map((head) => element('th', {}, t(head)))),
      ...rows.map((row) => element('tr', {}, ...cells(row).map((cell) => element('td', {}, show(cell))))))];
  }
  function verdict(side) {
    if (side.status !== 'checked') return element('b', { class: 'warn' }, t('incomplete'));
    return element('b', { class: { clean: 'ok', errors: 'bad' }[side.verdict] || 'warn' }, t(side.verdict));
  }
  document.querySelector('#btn-compare').addEventListener('click', () => run(t('Comparison'), async () => {
    if (!target.value) throw new Error(t('Choose what to compare with.'));
    const answer = await api('/api/compare', { before: target.value, after: design() });
    const fields = (rows) => rows.map((row) => [row.field, row.before, row.after]);
    result.replaceChildren(
      element('div', { class: 'stats' },
        element('div', { class: 'stat' }, verdict(answer.before), element('span', {}, refLink(answer.before.ref, answer.before.name))),
        element('div', { class: 'stat' }, verdict(answer.after), element('span', {}, `${t('Editor')}: ${answer.after.name}`))),
      ...(answer.identical ? [element('p', { class: 'ok' }, t('Both designs are the same.'))] : []),
      ...changes('Findings that appear', answer.issues_new, (row) => [row.code, row.message], ['check', 'finding']),
      ...changes('Findings that go away', answer.issues_fixed, (row) => [row.code, row.message], ['check', 'finding']),
      ...changes('Added components', answer.added, (row) => [row.ref, row.description], ['reference', 'component']),
      ...changes('Removed components', answer.removed, (row) => [row.ref, row.description], ['reference', 'component']),
      ...changes('Changed components', answer.changed.flatMap((row) => row.fields.filter((field) => field.field !== 'description').map((field) => ({ ref: row.ref, ...field }))),
        (row) => [row.ref, t(row.field), row.before, row.after], ['reference', 'value', 'before', 'after']),
      ...changes('Moved connections', answer.connections, (row) => [row.pin, row.before, row.after], ['pin', 'before', 'after']),
      ...changes('Sensor changes', fields(answer.sensor), (row) => row, ['value', 'before', 'after']),
      ...changes('Board changes', fields(answer.board), (row) => row, ['value', 'before', 'after']),
      ...(answer.firmware.length ? [element('h3', {}, t('Firmware changes')), element('pre', {}, answer.firmware.join('\n'))] : []));
  }));

  async function partPage(key) {
    const answer = await api('/api/components/' + encodeURIComponent(key));
    const box = document.querySelector('#part-uses');
    box.hidden = false;
    box.replaceChildren(element('h3', { tabindex: '-1' }, answer.uses[0]?.part.description || key),
      answer.uses.length ? element('ul', { class: 'notes' }, ...answer.uses.flatMap((use) => use.refs.map((ref) => element('li', {},
        element('a', { href: workbenchUrl('design', use.id) + '&component=' + encodeURIComponent(ref) }, `${use.name}, ${ref}`))))) :
        element('p', { class: 'muted' }, t('No saved design uses this part.')));
    box.querySelector('h3').focus();
  }
  return { refresh, choices, compareWith, partPage, openDesign, remove };
}
