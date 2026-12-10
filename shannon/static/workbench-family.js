import { enhance, find } from '/api/family/uri-links.js';
import '/api/family/related.js';
import { lang, t } from './workbench-copy.js';

let arrivalTimer;

export function arrive(element, title) {
  clearTimeout(arrivalTimer);
  document.querySelector('[data-hoard-arrived]')?.removeAttribute('data-hoard-arrived');
  element.setAttribute('data-hoard-arrived', '');
  element.focus({ preventScroll: true });
  element.scrollIntoView({
    block: 'center',
    behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth',
  });
  document.querySelector('#arrival-status').textContent = t('Opened from the family:') + ' ' + title;
  arrivalTimer = setTimeout(() => element.removeAttribute('data-hoard-arrived'), 4000);
}

export async function copyAddress(uri, status) {
  try {
    await navigator.clipboard.writeText(uri);
    status(t('Address copied.'));
  } catch {
    status(t('The address could not be copied.'), 'bad');
  }
}

export function relatedPanel(record, indicator) {
  const panel = document.createElement('hoard-related');
  panel.lang = lang;
  panel.setAttribute('uri', record.uri);
  panel.setAttribute('limit', '6');
  panel.setAttribute('endpoint', '/api/records/' + encodeURIComponent(record.id) + '/related');
  panel.setAttribute('private-label', t('Private item: the memory is not asked.'));
  if (record.private) panel.setAttribute('data-private', '');

  let wait;
  panel.addEventListener('hoard-related-state', ({ detail: { state } }) => {
    clearTimeout(wait);
    const root = panel.shadowRoot;
    const count = root.querySelector('.badge')?.textContent;
    indicator.hidden = !count;
    if (count) indicator.textContent = t('Related') + ' (' + count + ')';
    if (state === 'loading') {
      wait = setTimeout(() => {
        const live = root.querySelector('.live');
        if (live) live.textContent = t('Still looking…');
      }, 1800);
    }
    if (state === 'unavailable') {
      const note = root.querySelector('.note');
      if (note) note.textContent = t(panel._data?.reason === 'memory_unavailable'
        ? 'The central memory is not running.' : 'The central memory could not answer.');
    }
  });
  indicator.addEventListener('click', () => {
    const heading = panel.shadowRoot.querySelector('button.head');
    if (heading?.getAttribute('aria-expanded') === 'false') heading.click();
    heading?.focus();
  });

  // This version of the shared panel opens a tab itself. Route its result links through the shared family opener.
  const opener = enhance(panel.shadowRoot, { lang, describe: false, observe: false });
  for (const type of ['click', 'auxclick']) {
    panel.shadowRoot.addEventListener(type, (event) => {
      const link = event.target.closest('a[data-uri]');
      if (!link || (type === 'auxclick' && event.button !== 1)) return;
      event.preventDefault();
      event.stopImmediatePropagation();
      const [address] = find(link.dataset.uri);
      if (!address) return;
      link.dataset.hoardUri = address.uri;
      if (address.locator) link.dataset.hoardLocator = address.locator;
      void opener.open(link, { tab: event.ctrlKey || event.metaKey || event.button === 1 });
    }, true);
  }
  return panel;
}
