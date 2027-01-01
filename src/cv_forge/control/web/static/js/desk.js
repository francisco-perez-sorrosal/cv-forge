// The desk of one offer: the conversation on the left, and on the right what the
// step is about: the match, the CV, or the way out.
import { button, h, refresh } from './dom.js';
import { createChat } from './chat.js';
import { content } from './content.js';
import { finish } from './finish.js';
import { addressOf } from './line.js';
import { offerSheet } from './offer.js';
import { pages } from './pages.js';

const BESIDE_EACH_OTHER = matchMedia('(min-width: 1001px)');
const TABS = { pages: 'Pages', content: 'Content' };
const DRAW = { match: offerSheet, pages, content, send: finish };
const NAMES = { match: 'The match', send: 'Approve and send' };

export function createDesk(offer, data) {
  const turnTo = (step) => {
    location.hash = addressOf(offer, step);
  };
  const chat = createChat(offer, turnTo);
  const tabs = Object.entries(TABS).map(([id, label]) =>
    h(
      'button',
      {
        type: 'button',
        role: 'tab',
        id: `tab-${id}`,
        'aria-controls': 'sheet',
        onclick: () => turnTo(`tailor/${id}`),
        onkeydown: arrow,
      },
      label,
    ),
  );
  const next = h('span');
  const bar = h('div.bar', {}, h('div.tabs', { role: 'tablist', 'aria-label': 'The CV' }, tabs), next);
  const sheet = h('div.scroll', { id: 'sheet', tabindex: 0 });
  const element = h('div.panes', {}, chat.element, h('section.paper', { 'aria-label': 'This step' }, bar, sheet));
  let shown;
  let drawn = [];

  function arrow(event) {
    if (!['ArrowRight', 'ArrowLeft'].includes(event.key)) return;
    const to = tabs.find((tab) => tab !== event.currentTarget);
    to.focus();
    to.click();
  }

  // The step after this one is always one click away, and yellow once it makes sense.
  function drawBar(view, tab) {
    if (!(tab in TABS) && bar.contains(document.activeElement)) sheet.focus({ preventScroll: true });
    bar.hidden = !(tab in TABS);
    for (const button of tabs) {
      const on = button.id === `tab-${tab}`;
      button.setAttribute('aria-selected', String(on));
      button.tabIndex = on ? 0 : -1;
    }
    refresh(next, button('Approve and send', () => turnTo('send'), { id: 'to-send', kind: view.drafted ? 'go' : '' }));
    sheet.setAttribute('role', tab in TABS ? 'tabpanel' : 'region');
    if (tab in TABS) sheet.setAttribute('aria-labelledby', `tab-${tab}`);
    else sheet.removeAttribute('aria-labelledby');
    if (tab in NAMES) sheet.setAttribute('aria-label', NAMES[tab]);
    else sheet.removeAttribute('aria-label');
  }

  return {
    element,
    close: chat.close,
    show(view, turn, step, part, gaps) {
      const tab = step === 'tailor' ? (part in TABS ? part : 'pages') : step;
      chat.show(view, turn);
      const needed = [view, tab === 'match' && gaps];
      if (shown === tab && needed.every((part, i) => part === drawn[i])) return;
      drawBar(view, tab);
      refresh(sheet, DRAW[tab](view, data, chat, gaps));
      if (shown !== tab) {
        sheet.scrollTop = 0;
        // Under the conversation nobody sees the step change.
        if (!BESIDE_EACH_OTHER.matches && (shown || step !== 'tailor')) sheet.parentElement.scrollIntoView();
      }
      [shown, drawn] = [tab, needed];
    },
  };
}
