// Every offer the person chose, in a column under the step where it stands.
import { command, findCommand, finderCommand } from './api.js';
import { openAdding } from './add.js';
import { announce, button, count, day, h, outside, posted } from './dom.js';
import { comingBack } from './gap.js';
import { addressOf, sheetOf } from './line.js';
import { dial, strip } from './match.js';

// The server refuses to have more read at once.
export const MOST_AT_A_TIME = 10;
const go = (hash) => {
  location.hash = hash;
};

// What there is to do at each step, and what comes there while it is empty.
const COLUMNS = {
  find: ['Choose offers'],
  match: [
    'Decide which to go for',
    'The offers you choose come here. Claude reads each one and shows what in your CV answers it and what is missing.',
  ],
  tailor: ['Shape the CV', 'For a match worth your time, you and Claude write a two-page CV here.'],
  send: ['Send it', 'A CV you approved waits here, as a PDF or behind a link.'],
  applied: ['Wait for an answer', 'What you applied to, with the CV they got.'],
};

export function wall({ steps, away, shelf, reading }, gaps) {
  const isNew = Object.values(steps).every((offers) => !offers.length);
  return h(
    'div.wall',
    {},
    h('h1.unseen', {}, 'Your offers'),
    comingBack(gaps),
    h(
      'div.columns',
      {},
      Object.entries(COLUMNS).map(([step, [title, empty]]) =>
        h(
          'section',
          { 'aria-labelledby': `at-${step}` },
          h('h2', { id: `at-${step}`, 'data-id': `at-${step}`, tabindex: -1 }, title),
          step === 'find' && [choosing(shelf, isNew), toMatch(steps.find, reading)],
          step === 'match' &&
            reading > 0 &&
            button('Stop reading', () => finderCommand('stop_reading'), { id: 'stop-reading', kind: 'quiet' }),
          steps[step].length > 0
            ? h('ul', {}, steps[step].map(card))
            : empty && h('p.soft.small', {}, empty),
        ),
      ),
    ),
    away.length > 0 &&
      h(
        'details',
        { 'data-id': 'put-away' },
        h('summary', {}, `Put away: ${away.length}`),
        h('ul.away', {}, away.map(putAway)),
      ),
    h('p.soft.small', {}, 'Claude works here with your own login. It can read offers and write drafts, nothing else.'),
  );
}

// --- The first column: what there is to choose from ---

function choosing(shelf, isNew) {
  return h(
    'div.choosing',
    {},
    h('p', {}, shelfWords(shelf)),
    h(
      'div.acts',
      {},
      button(shelf.looked_at ? 'Go through them' : 'Find offers', () => go('find'), {
        id: 'to-find',
        kind: isNew ? 'go' : '',
      }),
      button('Add one you have', openAdding, { id: 'add', kind: 'quiet' }),
    ),
  );
}

function shelfWords(shelf) {
  if (!shelf.looked_at)
    return shelf.is_looking
      ? 'Asking the boards now.'
      : `The job boards of ${count(shelf.boards, 'company', 'companies')} have not been asked yet.`;
  if (!shelf.in_a_month) return 'Nothing of the last month is left to go through.';
  return [
    h('b', {}, String(shelf.in_a_month)),
    ` ${shelf.in_a_month === 1 ? 'offer' : 'offers'} of the last month to go through, ${shelf.in_a_week} from this week.`,
  ];
}

function toMatch(kept, reading) {
  const room = MOST_AT_A_TIME - reading;
  const ids = kept.slice(0, room).map((offer) => offer.id);
  return (
    kept.length > 0 &&
    h(
      'div.zone',
      {},
      h('h3.cap', {}, `Saved: ${kept.length}`),
      kept.length > 1 &&
        room > 0 &&
        button(kept.length > room ? `Match the first ${room}` : 'Match them all', () => finderCommand('read', { ids }), {
          id: 'match-all',
        }),
    )
  );
}

// Dismiss an offer, and say where it is to be found again.
export async function dismiss(offer) {
  if (!(await findCommand(offer.id, 'put', { standing: 'dismissed' }))) return false;
  const where = offer.is_their_own ? 'at the end of your offers' : 'under “Not for you” in the list to choose from';
  announce(`Put away. It is ${where} if you want it back.`);
  return true;
}

// --- A card ---

function card(offer) {
  return h(
    'li.offer-card',
    {},
    h(
      'h3',
      {},
      h('a', { href: `#${addressOf(offer.id, sheetOf(offer.step))}`, 'data-id': `open-${offer.id}` }, offer.title),
    ),
    dial(offer.figure),
    h('p.soft.small', {}, [offer.company, offer.place].filter(Boolean).join(' · ')),
    h('p.cap', {}, `${offer.origin} · ${posted(offer)}`),
    offer.is_gone && h('p.small.gone', {}, 'The company took it off its board'),
    h('div.stands', {}, stands(offer)),
    h('div.acts', {}, acts(offer)),
  );
}

// Where it stands, in words. Up to the match an offer has no desk.
function stands(offer) {
  if (offer.standing) return standsBeforeACv(offer);
  if (offer.working) return h('span.working.small', {}, 'Claude is working on it');
  const words = {
    tailor: () =>
      !offer.is_read ? 'Claude has not read it yet' : offer.drafted ? 'Drafted: review it' : 'Say what decides it, and Claude drafts it',
    send: () => (offer.changed_since_approval ? 'Changed since you approved it' : `Approved on ${day(offer.approved_at)}`),
    applied: () => `Applied on ${day(offer.applied_at)}`,
  }[offer.step]();
  return [h('span.small', {}, words), offer.links.map(shared)];
}

function standsBeforeACv(offer) {
  const failed = offer.reading?.trouble;
  if (failed && !offer.is_read) return h('span.small.gone', {}, 'Not read: open it to see why');
  if (offer.reading && !failed)
    return h('span.working.small', {}, offer.reading.has_begun ? 'Claude is reading it' : 'Waiting to be read');
  if (offer.is_reworded) return h('span.small.gone', {}, 'The company changed it since: match it again');
  if (!offer.is_read) return h('span.small', {}, 'Not matched yet');
  if (offer.is_out_of_date) return h('span.small.gone', {}, 'Your CV data changed: read it again');
  return [strip(offer), offer.gaps.length > 0 && h('span.gaps.small', {}, `Gap: ${offer.gaps.slice(0, 2).join('; ')}`)];
}

function acts(offer) {
  const named = (label, run, id, kind = 'quiet') =>
    button(label, run, { id: `${id}-${offer.id}`, kind, name: `${label}: ${offer.title}` });
  if (offer.standing) return named('Not for me', () => dismiss(offer), 'no');
  return [
    offer.step === 'send' && named('I applied', () => command(offer.id, 'mark_applied', { applied: true }), 'applied', ''),
    named('Put away', () => command(offer.id, 'archive', { archived: true }), 'away'),
  ];
}

const shared = (link) =>
  h(
    'div.small',
    {},
    outside(link.url, link.visibility === 'public' ? 'Public page' : 'Private page'),
    link.state !== 'live' && h('span.soft', {}, ', not confirmed'),
  );

function putAway(offer) {
  const back = () =>
    offer.standing
      ? findCommand(offer.id, 'put', { standing: 'kept' })
      : command(offer.id, 'archive', { archived: false });
  return h(
    'li',
    {},
    h('span', {}, [offer.title, offer.company].filter(Boolean).join(', '), offer.links?.map(shared)),
    button('Bring back', async () => (await back()) && announce('It is among your offers again.'), {
      id: `back-${offer.id}`,
      name: `Bring back: ${offer.title}`,
    }),
  );
}
