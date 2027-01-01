// A gap where it is met: over the wall, and beside a point of one match. Each
// leads to the sheet of gaps, where the person says what to do about it.
import { count, h } from './dom.js';

const MOST_NAMED = 3;

export const addressOfGap = (id) => `gaps/${encodeURIComponent(id)}`;

export const PLANS = {
  add: 'You have done this: add it to your CV data',
  learn: 'You want to learn this',
  leave: 'You said this is not for you',
};

// Over the wall: what keeps coming back, or why nothing does yet.
export function comingBack(gaps) {
  if (!gaps?.offers) return null;
  const open = gaps.topics.filter((topic) => topic.recurs && !topic.plan);
  const all = h('a', { href: '#gaps', 'data-id': 'to-gaps' }, 'All gaps');
  if (!open.length) return h('p.coming-back.small', {}, h('span', {}, nothingBack(gaps)), gaps.topics.length > 0 && all);
  return h(
    'nav.coming-back',
    { 'aria-label': 'Gaps that keep coming back' },
    h('span.cap', { 'aria-hidden': 'true' }, 'Gaps that keep coming back'),
    h(
      'ul',
      {},
      open.slice(0, MOST_NAMED).map((topic) =>
        h(
          'li',
          {},
          h('a', { href: `#${addressOfGap(topic.id)}`, 'data-id': `gap-${topic.id}` }, topic.name),
          h('span.soft.small', {}, ` in ${topic.offers.length} of ${gaps.offers} offers`),
        ),
      ),
    ),
    all,
  );
}

function nothingBack({ offers, topics, is_sorting }) {
  if (!topics.length) return `Your CV data answers every point of ${offers === 1 ? 'the offer' : `the ${offers} offers`} you matched.`;
  if (is_sorting) return 'Claude is comparing the gaps of the offers you matched.';
  if (offers === 1) return 'Match a few more offers to see which gaps keep coming back.';
  if (topics.some((topic) => topic.recurs)) return 'You decided about every gap that keeps coming back.';
  return `No gap comes back in the ${offers} offers you matched.`;
}

// Beside a point of one match: who else asks for it, and what the person said.
export function beyond(gaps, offer, ask) {
  const asksHere = ({ id, points }) => id === offer && points.some(({ quote }) => quote === ask.quote);
  const topic = gaps?.topics.find(({ offers }) => offers.some(asksHere));
  if (!topic) return null;
  const others = topic.offers.length - 1;
  return h(
    'p.small',
    {},
    others > 0
      ? `${count(others, 'other offer', 'other offers')} you matched ${others === 1 ? 'asks' : 'ask'} for this too. `
      : 'No other offer you matched asks for this. ',
    topic.plan && `${PLANS[topic.plan]}. `,
    h(
      'a',
      { href: `#${addressOfGap(topic.id)}`, 'data-id': `gap-${topic.id}` },
      topic.plan ? 'See this gap' : 'Say what you will do about it',
    ),
  );
}
