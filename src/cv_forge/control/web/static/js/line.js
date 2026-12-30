// The one way every offer goes, drawn at the top of every sheet. Over all the
// offers it counts how many stand at each step; over one offer it shows how far
// that one has come, and leads to its steps.
import { h, mark } from './dom.js';

export const STEPS = { find: 'Find', match: 'Match', tailor: 'Tailor', send: 'Send', applied: 'Applied' };
const ORDER = Object.keys(STEPS);

export const addressOf = (id, step) => `offer/${encodeURIComponent(id)}/${step}`;

// The sheet an offer is worked on at a step. What was applied to is where it was sent.
export const sheetOf = (step) => ({ find: 'match', applied: 'send' })[step] ?? step;

export function lineOfAll({ steps }, here) {
  return line('Steps, with how many offers stand at each', (step) => ({
    href: step === 'find' ? '#find' : `#offers/${step}`,
    here: step === here && 'page',
    number: steps[step].length,
    busy: steps[step].some((offer) => offer.working || (offer.reading && !offer.reading.trouble)),
  }));
}

// A match has to be there before a CV, so an offer without a desk has no more steps yet.
export function lineOf(offer, here) {
  const reached = ORDER.indexOf(offer.step ?? 'match');
  const open = offer.step ? ['match', 'tailor', 'send'] : ['match'];
  return line('Steps of this offer', (step, i) => ({
    href: step === 'find' ? '#find' : open.includes(step) && `#${addressOf(offer.id, step)}`,
    here: step === here && 'step',
    done: i < reached || (step === 'applied' && offer.step === 'applied'),
  }));
}

function line(label, node) {
  return h(
    'nav.line',
    { 'aria-label': label },
    h(
      'ol',
      {},
      ORDER.map((step, i) => {
        const { href, here, done, number, busy } = node(step, i);
        return h(
          `li${done || number ? '.on' : ''}${here ? '.here' : ''}`,
          {},
          h(
            href ? 'a' : 'span',
            { href, 'data-id': `step-${step}`, 'aria-current': here },
            mark(done ? '✓' : i + 1, here),
            h('span.name', {}, STEPS[step]),
            number > 0 && [h('b', {}, String(number)), h('span.unseen', {}, number === 1 ? ' offer' : ' offers')],
            busy && h('span.working', {}, h('span.unseen', {}, ', Claude is at work')),
            done && h('span.unseen', {}, ', done'),
          ),
        );
      }),
    ),
  );
}
