// What the offer asks for, against what the CV shows, and what to do about it.
import { command } from './api.js';
import { announce, button, count, h, outside } from './dom.js';
import { dial, matchPlan } from './match.js';

const MOST_DECISIVE = 3;

export function offerSheet(view, data, chat) {
  const asks = view.requirements;
  const waiting = asks.filter((ask) => ask.needs_you).length;
  return [
    h(
      'div.colhead.summed',
      {},
      dial(view.figure, 'large'),
      h('h2', {}, waiting ? `${count(waiting, 'point needs', 'points need')} you` : 'Nothing here needs you'),
      outside(view.url, 'Open the offer'),
    ),
    asks.length > 0 &&
      matchPlan(view.id, asks, view.works, {
        first: asks.findIndex((ask) => ask.needs_you),
        note,
        acts: (ask) => acts(ask, view),
        of: (source, ask) => evidence(source, view, chat, asks.indexOf(ask)),
      }),
    h(
      'details',
      { 'data-id': 'posting', open: !asks.length },
      h('summary', {}, 'The offer in full'),
      h('div.posting', {}, view.text),
    ),
  ];
}

// What a glance at a point should tell on the desk, beside how it is covered.
function note(ask) {
  const unprinted = ask.evidence.length > 0 && !ask.printed;
  return [
    ask.decisive && h('span.tag.decides', {}, 'Decides it'),
    unprinted && h('span.tag', {}, 'Not in this CV'),
    ask.settled && h('span.tag', {}, 'Settled'),
  ];
}

function acts(ask, view) {
  const number = view.requirements.indexOf(ask);
  const settle = (settled) => command(view.id, 'settle', { quote: ask.quote, settled });
  const decide = () => {
    const decisive = view.requirements.filter((r) => r.decisive).map((r) => r.quote);
    const quotes = ask.decisive ? decisive.filter((q) => q !== ask.quote) : [...decisive, ask.quote];
    if (quotes.length > MOST_DECISIVE) announce(`Mark ${MOST_DECISIVE} at most: unmark one first.`);
    else command(view.id, 'decide', { quotes });
  };
  return [
    button('Decides the job', decide, { id: `decides-${number}`, pressed: ask.decisive }),
    ask.needs_you &&
      button(ask.coverage === 'no' ? 'Leave it open' : 'Good enough', () => settle(true), {
        id: `settle-${number}`,
      }),
    ask.settled && button('Look again', () => settle(false), { id: `settle-${number}`, kind: 'quiet' }),
  ];
}

function evidence(source, view, chat, number) {
  if (view.cv.picks.includes(source.id)) return h('span.cap', {}, 'In this CV');
  if (!source.can_be_picked) return null;
  const add = () =>
    command(view.id, 'change', { on: view.cv.revision, edit: { picks: [...view.cv.picks, source.id] } });
  return [
    button('Add it to the CV', add, { id: `take-${number}-${source.id}` }),
    button('Ask about it', () => chat.pointAt(source), { id: `ask-${number}-${source.id}`, kind: 'quiet' }),
  ];
}
