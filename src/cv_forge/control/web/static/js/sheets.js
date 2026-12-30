// The sheets around the desk: the cover, the offers and the applications.
import { addOffer, command } from './api.js';
import { announce, button, count, day, h, mark, outside } from './dom.js';

const go = (hash) => {
  location.hash = hash;
};
const standing = (offers, ...stages) => offers.filter((offer) => stages.includes(offer.stage));

// What an offer waits for, in words and with the button that takes you there.
function next(offer) {
  if (offer.working) return ['Claude is working on it', 'Open'];
  if (offer.stage === 'reading') return ['Claude has not read it yet', 'Open'];
  if (offer.stage === 'applied') return [`You applied on ${day(offer.applied_at)}`, 'Open'];
  if (offer.changed_since_approval) return ['Changed since you approved it', 'Look again'];
  if (offer.stage === 'approved') return ['Approved and ready to send', 'Send it'];
  return offer.drafted ? ['Your CV is drafted', 'Review'] : ['Tell Claude what decides it', 'Start'];
}

function row(offer, index) {
  const [state, label] = next(offer);
  const facts = [offer.place, state].filter(Boolean).join(' · ');
  return h(
    'li',
    {},
    mark(index + 1, index === 0),
    h('div', {}, h('h2', {}, offer.name), h('p.soft', {}, facts)),
    button(label, () => go(`desk/${offer.id}`), {
      id: `open-${offer.id}`,
      kind: index ? '' : 'go',
      name: `${label}: ${offer.name}`,
    }),
  );
}

export function cover({ offers, to_decide: toDecide }) {
  const open = standing(offers, 'reading', 'tailoring', 'approved');
  if (!offers.length) return welcome(toDecide);
  const steps = [
    ['Being read', standing(offers, 'reading').length],
    ['Being tailored', standing(offers, 'tailoring').length],
    ['Ready to send', standing(offers, 'approved').length],
    ['Applied', standing(offers, 'applied').length],
  ];
  return h(
    'div.cover',
    {},
    h('h1', {}, open.length ? 'What needs you' : 'Nothing needs you'),
    h(
      'section',
      {},
      open.length
        ? h('ol.rows', {}, open.map(row))
        : h('p.note', {}, 'Every offer is handled. Add another when you find one.'),
    ),
    h(
      'section',
      {},
      toDecide > 0 && h('p.note', {}, waitingToDecide(toDecide)),
      h(
        'div.acts',
        {},
        button('Find offers', () => go('find'), { id: 'find', kind: open.length ? '' : 'go' }),
        button('Add one you have', () => go('offers'), { id: 'add' }),
      ),
    ),
    h(
      'section',
      {},
      h('h2.cap', {}, 'Where every offer stands'),
      h(
        'ol.line',
        {},
        steps.map(([name, n]) => h(n ? 'li.on' : 'li', {}, h('b', {}, String(n)), h('span.soft', {}, name))),
      ),
    ),
  );
}

const waitingToDecide = (number) =>
  `Claude read ${count(number, 'offer that waits', 'offers that wait')} for you to decide.`;

function welcome(toDecide) {
  return h(
    'div.cover',
    {},
    h('h1', {}, 'A CV for each offer'),
    h(
      'p.note',
      {},
      'Find a job offer or paste one. Claude reads it, you say what decides it, and together you shape a two-page CV from what your CV data already says.',
    ),
    h(
      'section',
      {},
      toDecide > 0 && h('p.note', {}, waitingToDecide(toDecide)),
      button('Find offers', () => go('find'), { id: 'find', kind: 'go' }),
    ),
    h('section', {}, h('h2', {}, 'Or add one you have'), addForm()),
  );
}

// An offer being added survives a look at another sheet.
let adding = { text: '', url: '' };
export const isAdding = () => Boolean(adding.text || adding.url);

function addForm() {
  const text = h('textarea', {
    id: 'offer-text',
    rows: 9,
    required: true,
    placeholder: 'The whole posting, as you found it',
    value: adding.text,
    oninput: () => {
      adding.text = text.value;
    },
  });
  const url = h('input', {
    id: 'offer-url',
    type: 'url',
    placeholder: 'https://',
    value: adding.url,
    oninput: () => {
      adding.url = url.value;
    },
  });
  const add = async (event) => {
    event.preventDefault();
    if (!text.value.trim()) {
      announce('Paste the text of the offer first.');
      text.focus();
      return;
    }
    send.disabled = true;
    const added = await addOffer(text.value, url.value.trim());
    send.disabled = false;
    if (!added) return;
    adding = { text: '', url: '' };
    go(`desk/${added.id}`);
  };
  const send = h('button.go', { type: 'submit' }, 'Read it with Claude');
  return h(
    'form.add',
    { onsubmit: add },
    h('div', {}, h('label.cap', { for: 'offer-text' }, 'The offer'), text),
    h('div', {}, h('label.cap', { for: 'offer-url' }, 'Its link, to come back to it (optional)'), url),
    h(
      'div.acts',
      {},
      send,
      h('span.soft.small', {}, 'Claude reads the text you paste; it does not open the link.'),
    ),
  );
}

export function offers({ offers: all }) {
  const live = all.filter((offer) => offer.stage !== 'archived');
  const put = all.filter((offer) => offer.stage === 'archived');
  return h(
    'div',
    {},
    h('h1', {}, 'Offers'),
    addForm(),
    live.length > 0 &&
      h(
        'ol.rows',
        {},
        live.map((offer, i) => {
          const line = row(offer, i);
          line.append(
            button('Put away', () => command(offer.id, 'archive', { archived: true }), {
              id: `away-${offer.id}`,
              kind: 'quiet',
              name: `Put away: ${offer.name}`,
            }),
          );
          line.classList.add('two');
          return line;
        }),
      ),
    put.length > 0 &&
      h(
        'details',
        { 'data-id': 'put-away' },
        h('summary', {}, count(put.length, 'offer put away', 'offers put away')),
        h(
          'ul.rows',
          {},
          put.map((offer) =>
            h(
              'li',
              {},
              mark('–'),
              h('div', {}, h('span', {}, offer.name), offer.links.map(shared)),
              button('Bring back', () => command(offer.id, 'archive', { archived: false }), {
                id: `back-${offer.id}`,
                name: `Bring back: ${offer.name}`,
              }),
            ),
          ),
        ),
      ),
  );
}

const shared = (link) =>
  h(
    'div',
    {},
    outside(link.url, link.visibility === 'public' ? 'Public page' : 'Private page'),
    link.state !== 'live' && h('span.soft', {}, ', not confirmed'),
  );

export function applications({ offers: all }) {
  const list = standing(all, 'approved', 'applied');
  if (!list.length) {
    return h(
      'div',
      {},
      h('h1', {}, 'Applications'),
      h('p.note', {}, 'None yet. When you approve a CV it is kept here with the offer as it was that day.'),
    );
  }
  const line = (offer) =>
    h(
      'tr',
      {},
      h('td', {}, h('strong', {}, offer.name), offer.place && h('div.soft.small', {}, offer.place)),
      h(
        'td',
        {},
        offer.stage === 'applied'
          ? `Applied on ${day(offer.applied_at)}`
          : `Approved on ${day(offer.approved_at)}`,
      ),
      h('td', {}, offer.links.length ? offer.links.map(shared) : h('span.soft', {}, 'No link')),
      h(
        'td',
        {},
        h(
          'div.acts',
          {},
          button(
            offer.stage === 'applied' ? 'Not applied after all' : 'I applied',
            () => command(offer.id, 'mark_applied', { applied: offer.stage !== 'applied' }),
            { id: `applied-${offer.id}`, kind: offer.stage === 'applied' ? 'quiet' : 'go' },
          ),
          button('Open', () => go(`desk/${offer.id}/finish`), {
            id: `see-${offer.id}`,
            name: `Open: ${offer.name}`,
          }),
          outside(offer.url, 'The offer'),
        ),
      ),
    );
  return h(
    'div',
    {},
    h('h1', {}, 'Applications'),
    h(
      'table',
      {},
      h(
        'thead',
        {},
        h(
          'tr',
          {},
          ['Offer', 'State', 'Shared', 'Next'].map((name) => h('th', { scope: 'col' }, name)),
        ),
      ),
      h('tbody', {}, list.map(line)),
    ),
  );
}
