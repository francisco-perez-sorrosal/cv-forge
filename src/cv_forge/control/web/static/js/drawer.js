// A panel over the page for choosing one thing. Escape closes it; the focus
// stays inside while it is open and goes back where it was.
import { $, button, h } from './dom.js';

const BEHIND = ['#main', '#top'];
let before;

export function openDrawer(title, ...body) {
  before = document.activeElement?.dataset.id;
  const drawer = $('#drawer');
  drawer.setAttribute('role', 'dialog');
  drawer.setAttribute('aria-modal', 'true');
  drawer.setAttribute('aria-label', title);
  for (const id of BEHIND) $(id).inert = true;
  drawer.replaceChildren(
    h('div.colhead', {}, h('h2', {}, title), button('Close', closeDrawer, { kind: 'quiet', key: 'Esc' })),
    ...body.flat(Infinity).filter(Boolean),
  );
  ($('input, textarea', drawer) ?? $('button', drawer)).focus();
}

export function closeDrawer() {
  const drawer = $('#drawer');
  if (!drawer.childElementCount) return;
  drawer.replaceChildren();
  for (const name of ['role', 'aria-modal', 'aria-label']) drawer.removeAttribute(name);
  for (const id of BEHIND) $(id).inert = false;
  if (before) $(`[data-id="${CSS.escape(before)}"]`)?.focus();
}

addEventListener('keydown', (event) => {
  if (event.key === 'Escape') closeDrawer();
});
