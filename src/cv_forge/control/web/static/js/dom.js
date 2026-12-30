// Build and refresh the page. Text always goes in as text, never as markup:
// an offer is written by strangers.

export const $ = (selector, within = document) => within.querySelector(selector);

// h('button.go', { onclick }, 'Save'): an element, its classes, properties, children.
export function h(tag, props = {}, ...children) {
  const [name, ...classes] = tag.split('.');
  const element = document.createElement(name);
  if (classes.length) element.className = classes.join(' ');
  for (const [key, value] of Object.entries(props)) {
    if (value === false || value == null) continue;
    if (key.startsWith('on')) element.addEventListener(key.slice(2), value);
    else if (key === 'value') element.value = value;
    else element.setAttribute(key, value === true ? '' : value);
  }
  element.append(...children.flat(Infinity).filter((child) => child != null && child !== false));
  return element;
}

// `id` names a button across redraws, so that it keeps the focus.
export function button(label, onclick, { id, kind, off, pressed, name, key } = {}) {
  const attributes = {
    type: 'button',
    onclick,
    disabled: off,
    'data-id': id,
    'aria-label': name,
    'aria-pressed': pressed == null ? null : String(pressed),
  };
  const shortcut = key && h('kbd', { 'aria-hidden': 'true' }, key);
  return h(kind ? `button.${kind}` : 'button', attributes, label, shortcut);
}

export const mark = (text, on) => h(on ? 'span.mk.on' : 'span.mk', { 'aria-hidden': 'true' }, String(text));

export const count = (number, one, many) => `${number} ${number === 1 ? one : many}`;

export const day = (iso) => new Date(iso).toLocaleDateString(undefined, { month: 'long', day: 'numeric' });

// How long ago, in the largest unit that says something. A day has no hour.
const UNITS = [['year', 365 * 86400], ['month', 30 * 86400], ['week', 7 * 86400], ['day', 86400], ['hour', 3600], ['minute', 60]];
const spoken = new Intl.RelativeTimeFormat('en', { numeric: 'auto' });
export function ago(iso) {
  const isDay = iso.length === 10;
  const from = isDay ? new Date().setHours(0, 0, 0, 0) : Date.now();
  const seconds = Math.max(0, (from - new Date(isDay ? `${iso}T00:00` : iso)) / 1000);
  const [unit, length] = UNITS.find(([, size]) => seconds >= size) ?? UNITS.at(isDay ? -3 : -1);
  return spoken.format(-Math.round(seconds / length), unit);
}

// When an offer was posted, or when it came if its board or the person did not say.
export const posted = (offer) =>
  offer.posted_on ? `posted ${ago(offer.posted_on)}` : `added ${ago(offer.found_on)}`;

// Link to an address that came with an offer, if it is a web address at all.
export const outside = (url, label) =>
  /^https?:\/\//.test(url) && h('a', { href: url, target: '_blank', rel: 'noopener noreferrer' }, label);

// Put new children in a region and keep the reader's place in it: the focus,
// the scroll, and which panels stand open.
export function refresh(region, ...children) {
  const held = region.contains(document.activeElement);
  const focused = held && document.activeElement.dataset.id;
  const { scrollTop } = region;
  const opened = new Set([...region.querySelectorAll('details[open][data-id]')].map((d) => d.dataset.id));
  region.replaceChildren(...children.flat(Infinity).filter(Boolean));
  for (const details of region.querySelectorAll('details[data-id]')) {
    if (opened.has(details.dataset.id)) details.open = true;
  }
  region.scrollTop = scrollTop;
  if (focused) $(`[data-id="${CSS.escape(focused)}"]`, region)?.focus({ preventScroll: true });
  // What had the focus is gone or cannot be used now: go on from around it.
  if (held && document.activeElement === document.body) {
    (region.closest('[tabindex]') ?? $('#main')).focus({ preventScroll: true });
  }
}

let silence;
export function announce(text) {
  const line = $('#said');
  line.textContent = text;
  clearTimeout(silence);
  silence = setTimeout(() => {
    line.textContent = '';
  }, 5000);
}
