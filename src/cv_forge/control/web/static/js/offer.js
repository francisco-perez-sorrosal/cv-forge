// What the offer asks for, against what the CV shows.
import { command } from './api.js';
import { button, count, h, mark, outside } from './dom.js';

const COVERED = { yes: 'Covered', partly: 'Partly', no: 'Gap' };

export function offerSheet(view, data, chat) {
  const waiting = view.requirements.filter((r) => r.needs_you);
  const order = [...waiting, ...view.requirements.filter((r) => !r.needs_you)];
  return [
    h(
      'div.colhead',
      {},
      h(
        'h2',
        {},
        waiting.length
          ? `${count(waiting.length, 'point needs', 'points need')} you`
          : 'Nothing here needs you',
      ),
      outside(view.url, 'Open the offer'),
    ),
    h(
      'ol',
      {},
      order.map((r) => requirement(r, view, chat)),
    ),
    h(
      'details',
      { 'data-id': 'posting', open: !view.requirements.length },
      h('summary', {}, 'The offer as you pasted it'),
      h('div.posting', {}, view.text),
    ),
  ];
}

function requirement(asked, view, chat) {
  const number = view.requirements.indexOf(asked);
  const settle = (settled) => command(view.id, 'settle', { quote: asked.quote, settled });
  return h(
    'li.req',
    {},
    mark(number + 1, asked.decisive),
    h(
      'div',
      {},
      h('q', {}, asked.quote),
      h(
        'div.acts',
        {},
        h(`span.state.${asked.coverage}`, {}, COVERED[asked.coverage]),
        asked.decisive && h('span.cap', {}, 'Decides it'),
        asked.settled && h('span.cap', {}, 'Settled'),
        asked.needs_you &&
          button(asked.coverage === 'no' ? 'Leave it open' : 'Good enough', () => settle(true), {
            id: `settle-${number}`,
          }),
        asked.settled && button('Look again', () => settle(false), { id: `settle-${number}`, kind: 'quiet' }),
      ),
      asked.evidence.length === 0
        ? h('p.soft.small', {}, 'Your CV data says nothing about this, and it will not be made up.')
        : h(
            'details',
            { 'data-id': `evidence-${number}` },
            h('summary', {}, count(asked.evidence.length, 'statement', 'statements')),
            h(
              'ul',
              {},
              asked.evidence.map((source) =>
                h('li.ev', {}, source.text, h('div.acts', {}, evidence(source, view, chat, number))),
              ),
            ),
          ),
    ),
  );
}

function evidence(source, view, chat, number) {
  if (view.cv.picks.includes(source.id)) return h('span.cap', {}, 'In this CV');
  if (!source.can_be_picked) return null;
  const add = () =>
    command(view.id, 'change', { on: view.cv.revision, edit: { picks: [...view.cv.picks, source.id] } });
  return [
    button('Add it', add, { id: `take-${number}-${source.id}` }),
    button('Ask about it', () => chat.pointAt(source), { id: `ask-${number}-${source.id}`, kind: 'quiet' }),
  ];
}
