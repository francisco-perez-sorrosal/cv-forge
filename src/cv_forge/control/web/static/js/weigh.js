// The second step: the offer on the left, how the CV answers it on the right,
// and the decision whether to go for it.
import { findCommand, finderCommand } from './api.js';
import { HALTED } from './chat.js';
import { button, h, refresh } from './dom.js';
import { beyond } from './gap.js';
import { addressOf } from './line.js';
import { matchPlan } from './match.js';
import { posting } from './posting.js';
import { dismiss } from './wall.js';

const go = (hash) => {
  location.hash = hash;
};

export function createWeighing() {
  // On a phone the match stands between these two.
  const head = h('div.head');
  const text = h('div.text');
  const offer = h('section.scroll.theirs', { 'aria-label': 'The offer', tabindex: 0 }, head, text);
  const match = h('section.scroll', { id: 'sheet', 'aria-label': 'The match', tabindex: 0 });
  let shown;
  let known;
  let words;
  return {
    element: h('div.panes', {}, offer, match),
    close() {},
    show(view, gaps) {
      if (view === shown && gaps === known) return;
      if (view !== shown) {
        words = posting(view.text, view.asks);
        refresh(head, decision(view), facts(view));
        refresh(text, h('h2', {}, 'The offer in full'), words.element);
      }
      [shown, known] = [view, gaps];
      refresh(match, matching(view, gaps, words.point));
    },
  };
}

function decision(view) {
  const read = () => finderCommand('read', { ids: [view.id] });
  const isReading = view.reading && !view.reading.trouble;
  const no = button('Not for me', async () => (await dismiss(view)) && go('offers/match'), { id: 'no' });
  if (view.standing === 'dismissed')
    return h(
      'div.decision',
      {},
      h('h2', {}, 'You put this one away'),
      button('Bring it back', () => findCommand(view.id, 'put', { standing: 'kept' }), { id: 'back', kind: 'go' }),
    );
  const isMatched = view.is_read && !view.is_out_of_date;
  return h(
    'div.decision',
    {},
    h('h2', {}, isMatched ? 'Worth a CV of its own?' : 'How well does it match?'),
    view.is_gone && h('p.warn', {}, 'The company has taken this offer off its board.'),
    view.is_reworded &&
      h('p.warn', {}, 'The company changed this offer since it was matched, so that match is gone. Match it again.'),
    view.is_out_of_date &&
      h('p.warn', {}, 'Your CV data changed since this was read, so there is no figure. Read it again.'),
    h(
      'div.acts',
      {},
      isMatched && button('Tailor my CV to it', () => tailor(view), { id: 'tailor', kind: 'go', off: isReading }),
      !isMatched &&
        button(view.is_read ? 'Read it again' : 'Match it with my CV', read, { id: 'match', kind: 'go', off: isReading }),
      no,
      isMatched && button('Read it again', read, { id: 'again', kind: 'quiet', off: isReading }),
    ),
  );
}

async function tailor(view) {
  const taken = await findCommand(view.id, 'take');
  if (taken) go(addressOf(taken.desk, 'tailor'));
}

// What the top of the sheet does not say already.
function facts({ pay, places }) {
  const told = [
    ['Pay', pay],
    ['Places', places.length > 1 && places.join('; ')],
  ].filter(([, value]) => value);
  return (
    told.length > 0 &&
    h('dl.facts', {}, told.map(([name, value]) => h('div', {}, h('dt.cap', {}, name), h('dd', {}, value))))
  );
}

function matching(view, gaps, point) {
  const { reading: now } = view;
  const drawn = () =>
    matchPlan(view.id, view.asks, view.works, {
      chose: (ask) => point(ask?.quote),
      beyond: (ask) => beyond(gaps, view.id, ask),
    });
  if (now?.trouble) {
    const why = (HALTED[now.trouble.why] ?? HALTED.failed)(now.trouble.detail);
    // The match from before still holds when a second reading fails.
    return [h('p.warn', { role: 'alert' }, why), view.is_read && drawn()];
  }
  if (now)
    return h(
      'div.waiting',
      { role: 'status' },
      h('p.working', {}, now.has_begun ? 'Claude is reading it against your CV data' : 'Waiting for Claude'),
      h(
        'p.soft',
        {},
        'This takes about half a minute. You need not wait here: the match also comes up among your offers.',
      ),
      h('a', { href: '#find' }, 'Choose more offers meanwhile'),
    );
  if (view.is_read) return drawn();
  return h(
    'div.waiting',
    {},
    h('p', {}, 'Nobody has read this offer against your CV yet.'),
    view.terms.length > 0 &&
      h('p.soft', {}, `It shares these words with it: ${view.terms.join(', ')}.`),
  );
}
