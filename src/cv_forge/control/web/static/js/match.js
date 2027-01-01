// The match drawn as a wiring plan: what they ask on the left, the work that
// shows it on the right, and a wire for each answer. A dashed wire answers in
// part; a point without a wire is a gap. The wires are for the eye only: the
// buttons at both ends say the same in words.
import { button, count, h, refresh } from './dom.js';

export const COVERED = { yes: 'Covered', partly: 'Partly', no: 'Gap' };
const SVG = 'http://www.w3.org/2000/svg';

// What is being looked at in each match, kept across redraws of the page.
const chosen = new Map();

const named = (names) => new Intl.ListFormat('en').format(names);

// The match in one figure, of 100, as a dial. Nothing before a reading.
export function dial(figure) {
  if (figure == null) return null;
  const ring = (kind, length) => {
    const circle = document.createElementNS(SVG, 'circle');
    const drawn = { class: kind, cx: 20, cy: 20, r: 17, pathLength: 100, 'stroke-dasharray': `${length} 100` };
    for (const [name, value] of Object.entries(drawn)) circle.setAttribute(name, value);
    return circle;
  };
  const face = document.createElementNS(SVG, 'svg');
  face.setAttribute('viewBox', '0 0 40 40');
  face.setAttribute('aria-hidden', 'true');
  face.append(ring('all', 100), ring('shown', figure));
  return h(
    'span.dial',
    { title: 'How much of what they ask your CV data shows, of 100' },
    face,
    h('span.unseen', {}, 'Match '),
    h('b', {}, String(figure)),
    h('span.unseen', {}, ' of 100'),
  );
}

// A mark for each point, required ones first: a match at a glance.
export function strip({ marks, counts }) {
  const plus = marks.findIndex((m) => m.need === 'plus');
  return h(
    'span.glance',
    {},
    h(
      'span.strip',
      { 'aria-hidden': 'true' },
      marks.map((m, i) => h(`i.${m.coverage}${i === plus && i > 0 ? '.first' : ''}`)),
    ),
    h('span', {}, tally(counts)),
  );
}

const tally = (counts) =>
  [
    counts.yes && `${counts.yes} covered`,
    counts.partly && `${counts.partly} partly`,
    counts.no && count(counts.no, 'gap', 'gaps'),
  ]
    .filter(Boolean)
    .join(' · ');

// `more` is what the sheet around it adds: { chose(ask) }, and on the desk
// { first, note(ask), acts(ask), of(source, ask) }. `beyond(ask)` tells what the
// other offers say of a gap.
export function matchPlan(id, asks, unsorted, more = {}) {
  const works = opposite(unsorted);
  const linked = asks.map((ask) => [...new Set(ask.evidence.map((e) => e.work).filter(Boolean))]);
  const wires = document.createElementNS(SVG, 'svg');
  wires.setAttribute('class', 'wires');
  wires.setAttribute('aria-hidden', 'true');
  const askButtons = asks.map(askButton);
  const workButtons = works.map(workButton);
  const readout = h('div.readout', { role: 'region', 'aria-label': 'The match in words', tabindex: 0 });
  const wiring = h('div.wiring', {}, h('div.asks', {}, askLists()), wires, workList());
  const element = h('div.plan', {}, readout, wiring);
  if (!chosen.has(id) && more.first >= 0) chosen.set(id, { ask: asks[more.first].quote });
  let hovered = null;

  function askLists() {
    return [
      ['must', 'They require'],
      ['plus', 'Nice to have'],
    ].map(([need, title]) => {
      const mine = askButtons.filter((_, i) => asks[i].need === need);
      return mine.length > 0 && [h('h3.cap', {}, title), h('ul', {}, mine.map((b) => h('li', {}, b)))];
    });
  }

  function workList() {
    return h(
      'div.works',
      {},
      h('h3.cap', {}, 'What shows it in your CV'),
      works.length
        ? h('ul', {}, workButtons.map((b) => h('li', {}, b)))
        : h('p.soft.small', {}, 'Nothing in your CV data answers this offer.'),
    );
  }

  function askButton(ask, i) {
    const by = linked[i].map((work) => works.find((w) => w.id === work)?.name).filter(Boolean);
    const state = h(`span.state.${ask.coverage}`, {}, h('span.word', {}, COVERED[ask.coverage]));
    return end('button.ask', { ask: ask.quote }, `ask-${id}-${i}`, [
      h('span.name', {}, ask.area, more.note?.(ask)),
      by.length > 0 && h('span.by', {}, `Shown by ${named(by)}`),
      state,
    ]);
  }

  function workButton(work) {
    return end(work.leads ? 'button.work.leads' : 'button.work', { work: work.id }, `work-${id}-${work.id}`, [
      h('span.name', {}, work.name),
      h('span.about', {}, [work.years, ...work.capabilities, work.place].filter(Boolean).join(' · ')),
      h('span.by', {}, `Answers ${count(work.answers.length, 'point', 'points')}`),
    ]);
  }

  // Either end of a wire: pointing at it lights what it is wired to.
  function end(tag, what, name, children) {
    const point = (to) => () => {
      hovered = to;
      light();
    };
    return h(
      tag,
      {
        type: 'button',
        'data-id': name,
        onclick: () => choose(is(chosen.get(id), what) ? null : what),
        onpointerenter: point(what),
        onpointerleave: point(null),
      },
      children,
    );
  }

  function choose(what) {
    const left = what ? null : [...askButtons, ...workButtons].find((b) => b.getAttribute('aria-pressed') === 'true');
    chosen.set(id, what);
    hovered = null;
    light();
    read();
    readout.scrollTop = 0;
    more.chose?.(asks.find((ask) => is(what, { ask: ask.quote })));
    // The button that led here goes away with what it closed.
    left?.focus({ preventScroll: true });
  }

  function light() {
    const now = hovered ?? chosen.get(id);
    const ask = asks.findIndex((a) => is(now, { ask: a.quote }));
    const work = works.findIndex((w) => is(now, { work: w.id }));
    const lit = (i, w) => i === ask || w === works[work]?.id;
    element.classList.toggle('lit', ask >= 0 || work >= 0);
    askButtons.forEach((b, i) => {
      b.classList.toggle('on', i === ask || Boolean(works[work]?.answers.includes(i)));
      b.setAttribute('aria-pressed', String(is(chosen.get(id), { ask: asks[i].quote })));
    });
    workButtons.forEach((b, i) => {
      b.classList.toggle('on', i === work || Boolean(linked[ask]?.includes(works[i].id)));
      b.setAttribute('aria-pressed', String(is(chosen.get(id), { work: works[i].id })));
    });
    for (const wire of wires.children) {
      wire.classList.toggle('on', lit(Number(wire.dataset.ask), wire.dataset.work));
    }
  }

  // Above the drawing: the match in short, or what was chosen in it.
  function read() {
    const now = chosen.get(id);
    const ask = asks.find((a) => is(now, { ask: a.quote }));
    const work = works.find((w) => is(now, { work: w.id }));
    const close = button('Back to the whole', () => choose(null), { kind: 'quiet', id: `close-${id}` });
    readout.classList.toggle('chosen', Boolean(ask || work));
    refresh(
      readout,
      ask ? aboutAsk(ask, works, more, close) : work ? aboutWork(work, asks, close) : verdict(asks, works),
    );
  }

  // From the middle of one end to the middle of the other.
  function wire() {
    const frame = wires.getBoundingClientRect();
    if (!frame.width) return;
    wires.setAttribute('viewBox', `0 0 ${frame.width} ${frame.height}`);
    const middle = (b) => {
      const box = b.getBoundingClientRect();
      return box.top + box.height / 2 - frame.top;
    };
    const drawn = asks.flatMap((ask, i) =>
      linked[i].map((name) => {
        const to = workButtons[works.findIndex((w) => w.id === name)];
        if (!to) return null;
        const [y1, y2, half] = [middle(askButtons[i]), middle(to), frame.width / 2];
        const path = document.createElementNS(SVG, 'path');
        path.setAttribute('d', `M0 ${y1}C${half} ${y1} ${half} ${y2} ${frame.width} ${y2}`);
        path.setAttribute('class', `wire ${ask.coverage}`);
        path.dataset.ask = i;
        path.dataset.work = name;
        return path;
      }),
    );
    wires.replaceChildren(...drawn.filter(Boolean));
    light();
  }

  new ResizeObserver(wire).observe(wiring);
  light();
  read();
  return element;
}

// Each piece of work goes as near as it can to the points it answers, so that
// the wires run level and few of them cross.
function opposite(works) {
  const middle = ({ answers }) => answers.reduce((sum, i) => sum + i, 0) / answers.length;
  return [...works].sort((a, b) => middle(a) - middle(b));
}

const is = (a, b) => Boolean(a && b) && a.ask === b.ask && a.work === b.work;

// The whole match in two or three sentences, before anybody looks at a wire.
function verdict(asks, works) {
  const leads = works.filter((w) => w.leads);
  const led = new Set(leads.flatMap((w) => w.answers));
  const areas = (coverage) => asks.filter((a) => a.coverage === coverage).map((a) => a.area);
  const [gaps, partly] = [areas('no'), areas('partly')];
  const line = (title, words, kind = 'dt.cap') => h('div', {}, h(kind, {}, title), h('dd', {}, words));
  return [
    h(
      'dl.verdict',
      {},
      leads.length > 0 &&
        line(
          'Lead with',
          `${named(leads.map((w) => w.name))}: ${led.size} of the ${asks.length} points rest on ${leads.length > 1 ? 'them' : 'it'}`,
          'dt.cap.lead',
        ),
      partly.length > 0 && line('Partly', named(partly)),
      line('Gaps', gaps.length ? named(gaps) : 'None: your CV data answers every point, at least in part'),
    ),
    h('p.soft.small', {}, 'The figure is how much of what they ask your CV data shows: partly counts half, and what they require counts double. It is not a chance of getting the job. Choose a point or a piece of your work to see their words beside yours.'),
  ];
}

function aboutAsk(ask, works, more, close) {
  const from = (source) => {
    const work = works.find((w) => w.id === source.work);
    // A list of skills begins with its own name.
    if (!work || source.text.startsWith(work.name)) return null;
    return h('div.soft.small', {}, [work.name, work.years].filter(Boolean).join(', '));
  };
  return [
    h(
      'div.colhead',
      {},
      h('h3', {}, ask.area, ' ', h(`span.state.${ask.coverage}`, {}, COVERED[ask.coverage])),
      close,
    ),
    h(
      'div.sides',
      {},
      h('div', {}, h('span.cap', {}, 'They ask'), h('q', {}, ask.quote)),
      h(
        'div',
        {},
        h('span.cap', {}, 'Your CV data says'),
        ask.missing && h('p.missing', {}, `Missing: ${ask.missing}`),
        ask.evidence.length
          ? h(
              'ul',
              {},
              ask.evidence.map((source) =>
                h(
                  'li.ev',
                  {},
                  source.text,
                  from(source),
                  more.of && h('div.acts', {}, more.of(source, ask)),
                ),
              ),
            )
          : h(
              'p.soft.small',
              {},
              'Nothing about this, and it will not be made up.',
            ),
      ),
    ),
    more.beyond?.(ask),
    more.acts && h('div.acts', {}, more.acts(ask)),
  ];
}

function aboutWork(work, asks, close) {
  return [
    h('div.colhead', {}, h('h3', {}, work.name), close),
    h('p.soft.small', {}, [work.place, work.years, ...work.capabilities].filter(Boolean).join(' · ')),
    h(
      'ul',
      {},
      work.answers.map((i) =>
        h(
          'li.ev',
          {},
          h('strong', {}, asks[i].area),
          ' ',
          h(`span.state.${asks[i].coverage}`, {}, COVERED[asks[i].coverage]),
          asks[i].evidence.filter((e) => e.work === work.id).map((e) => h('div', {}, e.text)),
        ),
      ),
    ),
  ];
}
