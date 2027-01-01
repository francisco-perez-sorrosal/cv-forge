// The gaps of all the matched offers: on the left each one with how many offers
// ask for it, on the right who asks, what the CV data says near it, and what the
// person means to do about it.
import { gapCommand } from './api.js';
import { HALTED } from './chat.js';
import { announce, button, count, h, refresh } from './dom.js';
import { openDrawer } from './drawer.js';
import { addressOfGap } from './gap.js';
import { addressOf } from './line.js';
import { COVERED } from './match.js';
import { MOST_AT_A_TIME } from './wall.js';

const LONGEST_ANSWER = 2000;
const BESIDE_EACH_OTHER = matchMedia('(min-width: 1001px)');
const named = new Intl.ListFormat('en');
const KEPT = { learn: 'Kept among what you want to learn.', leave: 'Kept among what is not for you.' };
// What the person wrote about a gap and has not kept, or took back.
const unsent = new Map();

export function createGaps() {
  let gaps;
  let pipeline;
  let selected;
  // The chosen gap as it was last seen: to know it again under another name.
  let last = null;
  let page = 0;
  // The gap about which the person is writing what they did.
  let telling = null;
  const head = h('header');
  const list = h('div.scroll.list', { tabindex: -1 });
  // Each is drawn again only when what it shows changed: one holds what is being
  // written while news of the others comes in.
  const about = h('header.offer');
  const deciding = h('div.decision');
  const asked = h('div.asked');
  const drawn = new Map();
  const detail = h(
    'section.scroll.detail',
    { 'aria-label': 'The chosen gap', tabindex: 0 },
    h('a.back', { href: '#gaps' }, '← All gaps'),
    about,
    deciding,
    asked,
  );
  const element = h('div.finder', {}, h('section.shelf', { 'aria-label': 'Gaps' }, head, list), detail);

  // --- The list ---

  function drawHead() {
    const { offers, topics, ungrouped, is_sorting, can_sort, trouble, request } = gaps;
    refresh(
      head,
      h('a.cap', { href: '#offers', 'data-id': 'home' }, '← Your offers'),
      h('h1', {}, 'Gaps'),
      h('p.soft.small', {}, `What ${offers === 1 ? 'the offer' : `the ${offers} offers`} you matched ask${offers === 1 ? 's' : ''} for and your CV data does not show, or shows in part.`),
      trouble && !is_sorting && h('p.warn', { role: 'alert' }, (HALTED[trouble.why] ?? HALTED.failed)(trouble.detail)),
      h(
        'div.acts',
        {},
        is_sorting && [
          h('span.working.small', { role: 'status' }, 'Claude is comparing them'),
          button('Stop', () => gapCommand('stop_sorting'), { id: 'stop-sorting', kind: 'quiet' }),
        ],
        can_sort &&
          topics.length > 1 &&
          button(ungrouped ? 'Find those that are the same' : 'Compare them again', () => gapCommand('sort_anew'), {
            id: 'sort',
            kind: ungrouped ? '' : 'quiet',
          }),
        request && button(`Add ${toAdd().length} to my CV data…`, openRequest, { id: 'request', kind: 'go' }),
      ),
    );
  }

  function drawList() {
    const { topics, offers } = gaps;
    const [open, answered] = [topics.filter((t) => !t.plan), (plan) => topics.filter((t) => t.plan === plan)];
    const [back, once] = [open.filter((t) => t.recurs), open.filter((t) => !t.recurs)];
    refresh(
      list,
      !topics.length && h('p.note', {}, empty(offers)),
      offers === 1 && topics.length > 0 && h('p.note', {}, 'Match a few more offers to see which of these keep coming back.'),
      zone('They keep coming back', back),
      zone('To add to your CV data', answered('add')),
      zone('To learn', answered('learn')),
      // With nothing that comes back, these are what there is to see.
      back.length ? folded('Asked once', once, 'once') : zone('Asked once', once),
      folded('Not for you', answered('leave'), 'leave'),
    );
  }

  const empty = (offers) =>
    offers
      ? 'Your CV data answers every point of what you matched.'
      : ['Match an offer first: what it asks for and your CV data does not show comes up here. ', h('a', { href: '#find' }, 'Find offers')];

  const zone = (title, topics) =>
    topics.length > 0 && [h('div.zone', {}, h('h2.cap', {}, `${title}: ${topics.length}`)), h('ul', {}, topics.map(line))];

  const folded = (title, topics, id) =>
    topics.length > 0 &&
    h(
      'details',
      { 'data-id': id, open: topics.some((topic) => topic.id === selected) },
      h('summary', {}, `${title}: ${topics.length}`),
      h('ul', {}, topics.map(line)),
    );

  const line = (topic) =>
    h(
      'li',
      {},
      h(
        'a.find',
        { href: `#${addressOfGap(topic.id)}`, 'data-id': topic.id, 'aria-current': topic.id === selected && 'true' },
        h('span.name', {}, topic.name),
        h('span.cap.when', {}, count(topic.offers.length, 'offer', 'offers')),
        h('span.soft.small', {}, [...new Set(topic.offers.map((offer) => offer.company || offer.title))].join(', ')),
        topic.required_by > 0 && h('span.cap.origin', {}, 'Required'),
      ),
    );

  // --- The chosen gap ---

  function update(region, state, draw) {
    const now = JSON.stringify(state);
    if (drawn.get(region) === now) return;
    drawn.set(region, now);
    refresh(region, draw());
  }

  function drawDetail(topic) {
    const { id, name, plan, words, near, offers, required_by: required } = topic;
    update(about, [name, offers.length, required, gaps.offers], () => [h('h2', {}, name), h('p.soft', {}, asking(topic))]);
    const isTelling = telling === id;
    const next = [id, plan, words, offers.length, offers.some(isBeingRead)];
    update(deciding, isTelling ? [isTelling, plan] : next, () => decision(topic));
    update(asked, [offers, offers.map(isBeingRead), near], () => [
      h('div', {}, h('h3.cap', {}, 'Who asks for it'), h('ul.askers', {}, offers.map(asker))),
      near.length > 0 &&
        h(
          'div.near',
          {},
          h('h3.cap', {}, 'What your CV data says near it'),
          h(
            'ul',
            {},
            near.map(({ text, work, years }) =>
              h('li.ev', {}, text, h('div.soft.small', {}, [work, years].filter(Boolean).join(', '))),
            ),
          ),
        ),
    ]);
  }

  function asking({ offers: { length: asked }, required_by: required }) {
    const who = gaps.offers === 1 ? 'The offer you matched' : `${asked} of the ${gaps.offers} offers you matched`;
    const how = !required
      ? 'It is nice to have.'
      : asked === 1
        ? 'It is required.'
        : `${required === asked ? 'All of them require' : count(required, 'requires', 'require')} it.`;
    return `${who} ${asked === 1 ? 'asks' : 'ask'} for this. ${how}`;
  }

  function asker(offer) {
    return h(
      'li',
      {},
      h(
        'div.colhead',
        {},
        h('a', { href: `#${addressOf(offer.id, 'match')}`, 'data-id': `asker-${offer.id}` }, [offer.title, offer.company].filter(Boolean).join(', ')),
        isBeingRead(offer) ? h('span.working.small', {}, 'Claude is reading it') : gain(offer),
      ),
      offer.points.map(({ quote, need, coverage, missing }) =>
        h(
          'div.ev',
          {},
          h('q', {}, quote),
          h('div', {}, h('span.cap', {}, need === 'must' ? 'Required' : 'Nice to have'), h(`span.state.${coverage}`, {}, COVERED[coverage])),
          missing && h('p.missing', {}, `Missing: ${missing}`),
        ),
      ),
    );
  }

  const gain = ({ figure, figure_with: then }) =>
    figure == null
      ? h('span.small.gone', {}, 'Your CV data changed: read it again')
      : h(
          'span.gain',
          { title: 'The match now, and what it would be if your CV data showed this' },
          h('span.cap', {}, 'Match'),
          ` ${figure}`,
          h('span', { 'aria-hidden': 'true' }, ' → '),
          h('span.unseen', {}, ', and with this it would be '),
          h('b', {}, String(then)),
        );

  const isBeingRead = ({ id }) => {
    const card = Object.values(pipeline.steps).flat().find((offer) => offer.id === id);
    return Boolean(card && (card.working || (card.reading && !card.reading.trouble)));
  };

  // --- What the person means to do about it ---

  const chosen = () => gaps.topics.find(({ id }) => id === selected);

  function decision({ id, plan, words, offers }) {
    const toggle = (to) => answer(plan === to ? null : { plan: to });
    return [
      h('h3', {}, 'What will you do about it?'),
      h(
        'div.acts',
        {},
        button('I have done this', tell, { id: 'add', pressed: plan === 'add' }),
        button('I want to learn it', () => toggle('learn'), { id: 'learn', pressed: plan === 'learn' }),
        button('Not for me', () => toggle('leave'), { id: 'leave', pressed: plan === 'leave' }),
      ),
      telling === id ? form(plan === 'add', unsent.get(id) ?? words) : plan === 'add' && whatComesNext(words, offers),
    ];
  }

  function tell() {
    telling = selected;
    show();
    detail.querySelector('textarea').focus();
  }

  // While it is open its gap may get another name: what is done goes by `selected`.
  function form(isKept, value) {
    const words = h('textarea', {
      id: 'told',
      'data-id': 'told',
      rows: 5,
      required: true,
      maxlength: LONGEST_ANSWER,
      placeholder: 'At Acme in 2024 I trained…',
      value,
      oninput: () => unsent.set(selected, words.value),
    });
    const keep = (event) => {
      event.preventDefault();
      answer({ plan: 'add', words: words.value.trim() });
    };
    const leave = () => {
      telling = null;
      show();
      detail.querySelector('[data-id="add"]').focus();
    };
    return h(
      'form.telling',
      { onsubmit: keep },
      h('label.cap', { for: 'told' }, 'What you did, where and when'),
      words,
      h('p.soft.small', {}, 'In your own words, with a figure if you have one. Nothing is added that you do not say.'),
      h(
        'div.acts',
        {},
        h('button.go', { type: 'submit', 'data-id': 'keep' }, 'Keep it'),
        button('Cancel', leave, { id: 'cancel', kind: 'quiet' }),
        isKept && button('Take it back', () => answer(null), { id: 'take-back', kind: 'quiet' }),
      ),
    );
  }

  async function answer(given) {
    if (given?.plan === 'add' && !given.words) return announce('Say what you did first.');
    const { id, words } = chosen();
    if (!(await gapCommand('answer', { topic: id, answer: given }))) return;
    if (given?.plan === 'add') unsent.delete(id);
    // Words that are not kept any more are there when the person comes back to them.
    else if (words && !unsent.has(id)) unsent.set(id, words);
    telling = null;
    show();
    announce(given ? (KEPT[given.plan] ?? 'Kept. Now add it to your CV data.') : 'Taken back.');
  }

  const whatComesNext = (words, offers) => [
    h('blockquote', {}, words),
    h(
      'ol.next',
      {},
      h('li', {}, 'Add it to your CV data. ', button('Copy the request…', openRequest, { id: 'copy-request' })),
      h('li', {}, 'Start the control center again, so that it reads your new CV data.'),
      h('li', {}, 'See how the match changes. ', button(`Read ${theOffers(offers.length)} again`, readAgain, { id: 'read-again', off: offers.some(isBeingRead) })),
    ),
  ];

  const theOffers = (number) =>
    number === 1 ? 'the offer' : number > MOST_AT_A_TIME ? `the first ${MOST_AT_A_TIME} offers` : `the ${number} offers`;

  async function readAgain() {
    if (await gapCommand('read_again', { topic: selected }))
      announce('Claude is reading them again. A gap that is closed leaves this list.');
  }

  // --- On to the CV data, which this program never changes ---

  const toAdd = () => gaps.topics.filter(({ plan }) => plan === 'add').map(({ name }) => name);

  function openRequest() {
    const text = h('textarea', { id: 'request-text', rows: 14, readonly: true, value: gaps.request });
    const copy = async () => {
      try {
        await navigator.clipboard.writeText(text.value);
        announce('Copied. Paste it into Claude Code.');
      } catch {
        text.select();
        announce('The browser did not let me copy it. It is selected: copy it yourself.');
      }
    };
    openDrawer(
      'Add it to your CV data',
      h('p', {}, `The control center never changes your CV data. Paste this into Claude Code in the folder of your CV data: it adds what you said about ${named.format(toAdd())}, and asks you for what is missing.`),
      h('div', {}, h('label.cap', { for: 'request-text' }, 'The request'), text),
      h('div.acts', {}, button('Copy it', copy, { id: 'copy', kind: 'go' })),
    );
  }

  // --- What is so now ---

  function show() {
    const topic = chosen() ?? renamed();
    drawHead();
    drawList();
    last = topic ?? null;
    detail.classList.toggle('none', !topic);
    if (topic) drawDetail(topic);
    else drawNone();
  }

  // Grouping may have put the gap in view under another name. The person goes
  // along, with the words they are writing about it.
  function renamed() {
    if (!last || last.id !== selected) return null;
    const points = ({ offers }) => offers.flatMap((offer) => offer.points.map(({ quote }) => `${offer.id} ${quote}`));
    const before = new Set(points(last));
    const topic = gaps.topics.find((one) => points(one).some((point) => before.has(point)));
    if (!topic) return null;
    if (unsent.has(last.id)) unsent.set(topic.id, unsent.get(last.id));
    unsent.delete(last.id);
    if (telling) telling = topic.id;
    selected = topic.id;
    location.replace(`#${addressOfGap(topic.id)}`);
    return topic;
  }

  function drawNone() {
    const words = 'No offer you matched asks for this any more, or it goes by another name now.';
    update(about, [selected], () => selected && h('p.note', {}, words));
    for (const region of [deciding, asked]) update(region, null, () => null);
    // Beside the list there is always a gap to look at.
    const first = list.querySelector('a.find');
    if (!selected && first && BESIDE_EACH_OTHER.matches) location.replace(first.getAttribute('href'));
  }

  return {
    element,
    show(nextGaps, nextPipeline, id) {
      const chose = id !== selected;
      if (chose && !selected) page = scrollY;
      if (chose) telling = null;
      [gaps, pipeline, selected] = [nextGaps, nextPipeline, id];
      if (!gaps) return;
      element.classList.toggle('one', Boolean(id));
      show();
      if (!chose) return;
      detail.scrollTop = 0;
      // On a phone the page itself scrolls, and the list and a gap take turns.
      if (!BESIDE_EACH_OTHER.matches) scrollTo(0, id ? 0 : page);
    },
    close() {},
  };
}
