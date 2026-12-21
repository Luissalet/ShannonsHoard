// The design as a wiring map: one column per component, one rail per net, a drop where a pin joins it.
import { t } from './workbench-copy.js';

const NS = 'http://www.w3.org/2000/svg';
const LEFT = 118, TOP = 58, RAIL = 26;

function shape(name, attributes, text) {
  const node = document.createElementNS(NS, name);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  if (text !== undefined) node.textContent = text;
  return node;
}
const cut = (text, length) => text.length > length ? text.slice(0, length - 1) + '…' : text;

function railOrder(names) {
  const rank = (name) => /^(gnd|0|vss|agnd)$/i.test(name) ? 2 : /^\+|^v(cc|dd|in|sys)|^\d+v/i.test(name) ? 0 : 1;
  return [...names].sort((a, b) => rank(a) - rank(b));
}

// pick: { ref } or { net }. onPick receives the same shape.
// marks: Map of reference or net to 'error' or 'warning', from the live check.
export function wiringMap(listing, pick, onPick, marks = new Map()) {
  const nets = railOrder(Object.keys(listing.nets));
  const y = new Map(nets.map((net, index) => [net, TOP + 34 + index * RAIL]));
  const chosen = pick?.ref ? listing.lines.find((line) => line.line_id === pick.ref) : null;
  const lit = new Set(chosen ? chosen.connections.map((pin) => pin.net) : pick?.net ? [pick.net] : []);
  let x = LEFT;
  const columns = listing.lines.map((line) => {
    const pitch = Math.max(24, ...line.connections.map((pin) => Math.min(pin.pin.length, 7) * 7 + 6));
    const width = Math.max(line.connections.length * pitch + 14, 64);
    const column = { line, x, width, pitch };
    x += width + 10;
    return column;
  });
  const height = TOP + 34 + nets.length * RAIL, width = x + 4;
  const svg = shape('svg', { viewBox: `0 0 ${width} ${height}`, width, height, class: 'wiring-map', role: 'group', 'aria-label': t('Wiring map') });

  function pickable(node, label, value) {
    node.setAttribute('role', 'button');
    node.setAttribute('tabindex', '0');
    node.setAttribute('aria-label', label);
    node.addEventListener('click', () => onPick(value));
    node.addEventListener('keydown', (event) => {
      if (event.key !== 'Enter' && event.key !== ' ') return;
      event.preventDefault();
      onPick(value);
    });
    return node;
  }

  for (const net of nets) {
    const group = pickable(shape('g', { class: 'net' + (lit.has(net) ? ' lit' : '') + (marks.has(net) ? ' ' + marks.get(net) : '') }), `${t('net')} ${net}`, { net });
    group.append(shape('line', { x1: LEFT - 8, x2: width - 4, y1: y.get(net), y2: y.get(net) }),
      shape('rect', { x: 0, y: y.get(net) - 12, width: LEFT - 10, height: 24, class: 'hit' }),
      shape('text', { x: LEFT - 14, y: y.get(net) + 4, 'text-anchor': 'end' }, cut(net, 14)));
    svg.append(group);
  }
  for (const column of columns) {
    const { line } = column;
    const active = line.line_id === pick?.ref;
    const group = pickable(shape('g', { class: 'part' + (active ? ' picked' : '') + (line.missing.length ? ' incomplete' : '') + (marks.has(line.line_id) ? ' ' + marks.get(line.line_id) : ''), 'data-ref': line.line_id }),
      `${line.line_id}, ${line.description}`, { ref: line.line_id });
    const middle = column.x + column.width / 2;
    line.connections.forEach((pin, index) => {
      const px = middle + (index - (line.connections.length - 1) / 2) * column.pitch;
      const on = active || lit.has(pin.net);
      const drop = shape('g', { class: 'pin' + (on ? ' lit' : '') });
      drop.append(shape('line', { x1: px, x2: px, y1: TOP, y2: y.get(pin.net), class: 'hit' }), shape('line', { x1: px, x2: px, y1: TOP, y2: y.get(pin.net) }),
        shape('circle', { cx: px, cy: y.get(pin.net), r: 4 }),
        shape('text', { x: px + 3, y: TOP + 13 }, cut(pin.pin, 7)));
      group.append(drop);
    });
    group.append(shape('rect', { x: column.x, y: 10, width: column.width, height: TOP - 10, rx: 3 }),
      shape('text', { x: middle, y: 30, 'text-anchor': 'middle', class: 'ref' }, line.line_id),
      shape('text', { x: middle, y: 47, 'text-anchor': 'middle', class: 'value' }, cut(line.description.replaceAll(' · ', ', '), Math.floor(column.width / 6.7))));
    svg.append(group);
  }
  return svg;
}
