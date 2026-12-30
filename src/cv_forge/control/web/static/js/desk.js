// The desk: the conversation on the left, the CV and what surrounds it on the right.
import { button, h, refresh } from './dom.js';
import { createChat } from './chat.js';
import { content } from './content.js';
import { finish } from './finish.js';
import { offerSheet } from './offer.js';
import { pages } from './pages.js';

const TABS = { pages: 'Pages', content: 'Content', offer: 'Offer', finish: 'Finish' };
const DRAW = { pages, content, offer: offerSheet, finish };

export function createDesk(offer, data) {
  const turnTo = (tab) => {
    location.hash = `desk/${offer}/${tab}`;
  };
  const chat = createChat(offer, turnTo);
  const name = h('h1');
  const place = h('p.soft.small');
  const tabs = Object.entries(TABS).map(([id, label]) =>
    h(
      'button',
      {
        type: 'button',
        role: 'tab',
        id: `tab-${id}`,
        'aria-controls': 'sheet',
        onclick: () => turnTo(id),
        onkeydown: arrow,
      },
      label,
    ),
  );
  const sheet = h('div.scroll', { id: 'sheet', role: 'tabpanel', tabindex: 0 });
  const element = h(
    'div.desk',
    {},
    h(
      'header.top',
      {},
      button(
        '← Cover',
        () => {
          location.hash = '';
        },
        { kind: 'quiet', id: 'home' },
      ),
      h('div', {}, name, place),
      h('div.tabs', { role: 'tablist', 'aria-label': 'The CV' }, tabs),
    ),
    h('div.panes', {}, chat.element, h('section.paper', { 'aria-label': 'The CV' }, sheet)),
  );
  let shown;
  let drawn;

  function arrow(event) {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
    if (!step) return;
    const to = tabs[(tabs.indexOf(event.currentTarget) + step + tabs.length) % tabs.length];
    to.focus();
    to.click();
  }

  return {
    element,
    close: chat.close,
    show(view, turn, tab = 'pages') {
      name.textContent = view.name;
      place.textContent = view.place;
      document.title = `${view.name} · CV control center`;
      chat.show(view, turn);
      for (const button of tabs) {
        const on = button.id === `tab-${tab}`;
        button.setAttribute('aria-selected', String(on));
        button.tabIndex = on ? 0 : -1;
        if (on) sheet.setAttribute('aria-labelledby', button.id);
      }
      if (shown === tab && drawn === view) return;
      refresh(sheet, DRAW[tab](view, data, chat));
      if (shown !== tab) sheet.scrollTop = 0;
      [shown, drawn] = [tab, view];
    },
  };
}
