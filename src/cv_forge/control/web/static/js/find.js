// The first step: what the companies' boards list on the left, the chosen offer
// on the right. Here an offer is only chosen or put away; what is chosen goes on
// to its match, and to the wall of the person's own offers.
import { findCommand, finderCommand, findOffer } from './api.js';
import { openAdding } from './add.js';
import { ago, announce, button, count, h, outside, posted, refresh } from './dom.js';
import { openDrawer } from './drawer.js';
import { addressOf as addressOfStep } from './line.js';
import { posting } from './posting.js';
import { createSearch } from './search.js';

const FIRST = 5;
const MORE = 40;
// The server shows no more, and takes no longer filter.
const MOST = 400;
const LONGEST_FILTER = 80;
const ORDERS = { words: 'Shared words', newest: 'Newest' };
const WITHIN = { week: 'Week', fortnight: '2 weeks', month: 'Month', any: 'Any time' };
const IN_WORDS = { week: 'last week', fortnight: 'last two weeks', month: 'last month' };
const TYPING_ENDS = 250;
const FRESH_DAYS = 7;
const BESIDE_EACH_OTHER = matchMedia('(min-width: 1001px)');

// How the list is filtered survives a look at another sheet; how old an offer
// may be and the order survive the day.
const REMEMBERED = 'cv-forge.find';
const wanted = { words: '', within: 'month', source: '', order: 'words', most: MORE, ...remembered() };
export const findingQuery = () => `sheet=find&${new URLSearchParams(wanted)}`;
// Where the person was in the list, to go on from there.
const left = { scroll: 0, page: 0, next: null };

const addressOf = (id) => `find/${encodeURIComponent(id)}`;
const go = (hash) => {
  location.hash = hash;
};

function remembered() {
  const { within, order } = JSON.parse(localStorage.getItem(REMEMBERED) ?? '{}');
  return { ...(within in WITHIN && { within }), ...(order in ORDERS && { order }) };
}

// `ask()` follows the shelf again after a filter or the order changed.
export function createFinder(ask) {
  let finds;
  let search;
  let selected;
  let shown = null;
  let last = null;
  // What the person decided here. The list learns of it a moment later, and
  // until then it still holds the offer.
  const decided = new Map();
  let focusOn = null;
  let editing = null;
  // Whether the list that comes next is another one, by a filter or the order.
  let isAnother = false;
  let isBack = left.scroll > 0 || left.page > 0;
  const status = h('div.status');
  const home = h('span');
  const undo = h('div.undo', { role: 'status' });
  const list = h('div.scroll.list', { onkeydown: key });
  const detail = h('section.scroll.detail', { 'aria-label': 'The chosen offer', tabindex: 0 });
  const ages = h('div.group.ages', { role: 'group', 'aria-label': 'Posted in the last' });
  const orders = h('div.group', { role: 'group', 'aria-label': 'Order' });
  const source = h('select', { 'aria-label': 'Where from', onchange: () => again({ source: source.value }) });
  const filter = h('input', {
    type: 'search',
    'aria-label': 'Only offers that name',
    placeholder: 'Company, title or place',
    value: wanted.words,
    maxlength: LONGEST_FILTER,
    oninput: typed,
  });
  const element = h(
    'div.finder',
    {},
    h(
      'section.shelf',
      { 'aria-label': 'Offers found' },
      h(
        'header',
        {},
        home,
        h('h1', {}, 'Find offers'),
        status,
        h('div.filter', {}, h('span.cap', { 'aria-hidden': 'true' }, 'Posted in the last'), ages),
        h('div.filter', {}, source, filter, orders),
      ),
      list,
      undo,
    ),
    detail,
  );

  let waiting;
  function typed() {
    clearTimeout(waiting);
    waiting = setTimeout(() => again({ words: filter.value.trim() }), TYPING_ENDS);
  }

  function again(change) {
    isAnother = !change.most;
    Object.assign(wanted, { most: MORE }, change);
    localStorage.setItem(REMEMBERED, JSON.stringify({ within: wanted.within, order: wanted.order }));
    if (isAnother) {
      list.scrollTop = 0;
      left.page = 0;
    }
    ask();
  }

  // --- The list and its filters ---

  function drawStatus() {
    const { looked } = finds;
    const words = looked.progress
      ? `Asking the boards: ${looked.progress.done} of ${looked.progress.of}`
      : looked.at
        ? `${count(looked.boards, 'board', 'boards')}, looked ${ago(looked.at)}${looked.troubles ? `, ${looked.troubles} did not answer` : ''}`
        : `${count(looked.boards, 'board', 'boards')}, not looked at yet`;
    refresh(
      status,
      h(looked.progress ? 'span.working.small' : 'span.soft.small', {}, words),
      button('Look now', () => finderCommand('look'), { id: 'look', kind: 'quiet', off: Boolean(looked.progress) }),
      button('What to look for', edit, { id: 'edit-search', kind: 'quiet', off: !search }),
      button('Add one you have', openAdding, { id: 'add', kind: 'quiet' }),
    );
    refresh(
      ages,
      Object.entries(WITHIN).map(([within, name]) =>
        button([name, ' ', h('b', {}, finds.within[within].toLocaleString())], () => again({ within }), {
          id: `within-${within}`,
          pressed: wanted.within === within,
        }),
      ),
    );
    refresh(
      orders,
      Object.entries(ORDERS).map(([order, name]) =>
        button(name, () => again({ order }), { id: `order-${order}`, pressed: wanted.order === order }),
      ),
    );
    drawSources();
  }

  // Drawn again only when it differs, or an open choice would close.
  function drawSources() {
    // The company chosen may have left the list of those looked at.
    if (wanted.source && !finds.sources.some(({ id }) => id === wanted.source)) again({ source: '' });
    const choices = finds.sources.filter(({ id, found }) => found > 0 || id === wanted.source);
    const drawn = JSON.stringify(choices);
    if (source.dataset.drawn === drawn) return;
    source.dataset.drawn = drawn;
    source.replaceChildren(
      h('option', { value: '' }, 'From everywhere'),
      h(
        'optgroup',
        { label: 'Companies’ own job boards' },
        choices.map(({ id, company, found }) => h('option', { value: id }, `${company} (${found})`)),
      ),
    );
    source.value = wanted.source;
  }

  function edit() {
    editing = createSearch(search);
    openDrawer('What to look for', editing.element);
  }

  function drawList() {
    const { found, dismissed } = finds;
    refresh(
      list,
      found.length
        ? zone(found)
        : h('div.none', {}, h('p.note', {}, emptyWords()), widened()),
      finds.found_in_all > found.length &&
        (wanted.most < MOST
          ? button('Show more', () => again({ most: Math.min(wanted.most + MORE, MOST) }), { id: 'more' })
          : h('p.note', {}, `These are the first ${MOST}. Name a company, a title or a place to see others.`)),
      dismissed.length > 0 &&
        h(
          'details',
          { 'data-id': 'dismissed' },
          h('summary', {}, `Not for you: ${finds.dismissed_in_all}`),
          h('ul', {}, dismissed.map((row) => h('li', {}, line(row)))),
        ),
    );
    const rows = lines();
    const stop = rows.find((row) => row.dataset.id === selected) ?? rows[0];
    for (const row of rows) row.tabIndex = row === stop ? 0 : -1;
    // The row to go to may come only with the next news of the shelf.
    const next = focusOn && rows.find((row) => row.dataset.id === focusOn);
    if (next) {
      next.focus();
      focusOn = null;
    }
    if (isBack && found.length) {
      list.scrollTop = left.scroll;
      if (!selected) scrollTo(0, left.page);
      isBack = false;
    }
  }

  const zone = (found) => [
    h(
      'div.zone',
      {},
      h('h2.cap', {}, `To go through: ${finds.found_in_all.toLocaleString()}`),
      found.length > 1 &&
        button(`Match the first ${Math.min(FIRST, found.length)}`, () => matchFirst(found.slice(0, FIRST)), {
          id: 'match-first',
        }),
    ),
    h('ul', {}, found.map((row) => h('li', {}, line(row)))),
  ];

  async function matchFirst(rows) {
    if (await finderCommand('read', { ids: rows.map((row) => row.id) })) go('offers/match');
  }

  function emptyWords() {
    if (finds.looked.progress) return 'The offers that fit appear here as each board answers.';
    if (wanted.words) return `No offer of this age names “${wanted.words}”.`;
    if (!finds.looked.at) return 'Look at the boards to see which offers fit.';
    if (wanted.source && !finds.within.any) return 'You went through every offer of this company.';
    if (finds.within.any > 0) return `Nothing you have not gone through was posted in the ${IN_WORDS[wanted.within]}.`;
    if (finds.is_any_decided) return 'You went through every offer that fits. New ones appear here after the next look.';
    return 'No open offer fits what you look for. Widen the titles or the places.';
  }

  // The shortest look further back that shows something.
  function widened() {
    if (wanted.source && !wanted.words && !finds.within.any)
      return button('From everywhere', () => again({ source: '' }), { id: 'widen' });
    const further = Object.keys(WITHIN).find((within) => finds.within[within] > 0);
    return (
      further &&
      button(
        further === 'any' ? `Show older ones: ${finds.within.any.toLocaleString()}` : `Show the ${IN_WORDS[further]}: ${finds.within[further]}`,
        () => again({ within: further }),
        { id: 'widen' },
      )
    );
  }

  function line(row) {
    const place = row.place && row.more_places ? `${row.place} +${row.more_places}` : row.place;
    return h(
      'a.find',
      { href: `#${addressOf(row.id)}`, 'data-id': row.id, 'aria-current': row.id === selected && 'true' },
      h('span.name', {}, row.title),
      h(isFresh(row) ? 'span.cap.when.fresh' : 'span.cap.when', {}, ago(row.posted_on ?? row.found_on)),
      h('span.soft.small', {}, [row.company, place, row.pay].filter(Boolean).join(' · ')),
      h('span.cap.origin', {}, row.origin),
      h('span.fits', {}, row.terms.map((term) => h('span.term', {}, term))),
    );
  }

  const isFresh = (row) => (Date.now() - new Date(row.posted_on ?? row.found_on)) / 86_400_000 <= FRESH_DAYS;

  // --- Keys, while the focus is on an offer of the list ---

  const lines = () => [...list.querySelectorAll('a.find')].filter((a) => a.checkVisibility());

  function key(event) {
    const row = event.target.closest('a.find');
    if (!row || event.metaKey || event.ctrlKey || event.altKey) return;
    const step = { ArrowDown: 1, j: 1, ArrowUp: -1, k: -1 }[event.key];
    if (step) {
      const next = lines()[lines().indexOf(row) + step];
      if (next) {
        next.focus();
        go(addressOf(next.dataset.id));
      }
    } else if (event.key === 'u' && last) {
      putBack();
    } else {
      const act = shown?.id === row.dataset.id && actsOn(shown).find(({ key: k }) => k === event.key);
      if (!act) return;
      act.run();
    }
    event.preventDefault();
  }

  // --- What can be done with the chosen one ---

  function actsOn(offer) {
    if (offer.standing === 'dismissed')
      return [{ label: 'Bring it back', key: 'b', run: () => put(offer, 'kept'), first: true }];
    if (offer.standing !== 'open') return [{ label: 'Go on with it', key: 'm', run: () => goOnWith(offer), first: true }];
    return [
      { label: 'Match it with my CV', key: 'm', run: () => choose(offer), first: true },
      { label: 'Save for later', key: 's', run: () => put(offer, 'kept') },
      { label: 'Not for me', key: 'x', run: () => put(offer, 'dismissed') },
    ];
  }

  const goOnWith = (offer) => go(addressOfStep(offer.desk ?? offer.id, offer.desk ? 'tailor' : 'match'));

  // The offer goes on to its match, and the person with it. The way back leads
  // to the next one of the list.
  async function choose(offer) {
    const next = after(offer.id);
    if (!(await finderCommand('read', { ids: [offer.id] }))) return;
    left.next = next;
    location.replace(`#${next ? addressOf(next) : 'find'}`);
    goOnWith(offer);
  }

  // On a phone the person goes back to the list, where they can undo it.
  function after(id) {
    if (!BESIDE_EACH_OTHER.matches) return null;
    const rows = [stillIn(finds.found, 'open'), stillIn(finds.dismissed, 'dismissed')].find((some) =>
      some.some((row) => row.id === id)) ?? [];
    const place = rows.findIndex((row) => row.id === id);
    return (rows[place + 1] ?? rows[place - 1])?.id ?? null;
  }

  const stillIn = (rows, standing) => rows.filter(({ id }) => (decided.get(id) ?? standing) === standing);

  async function put(offer, standing) {
    // It stays in view until the next one comes, and a second click finds it there.
    if (offer.isPut) return;
    offer.isPut = true;
    const next = after(offer.id);
    const inList = list.contains(document.activeElement);
    offer.isPut = await findCommand(offer.id, 'put', { standing });
    if (!offer.isPut) return;
    decided.set(offer.id, standing);
    last = { id: offer.id, title: offer.title, standing: offer.standing };
    drawUndo(standing === 'kept' ? 'Among your offers' : 'Put away');
    if (inList) focusOn = next;
    go(next ? addressOf(next) : 'find');
  }

  async function putBack() {
    const { id, standing } = last;
    if (!(await findCommand(id, 'put', { standing }))) return;
    decided.set(id, standing);
    last = null;
    drawUndo();
    focusOn = id;
    go(addressOf(id));
  }

  function drawUndo(words) {
    refresh(
      undo,
      words && h('span.small', {}, `${words}: ${last.title}`),
      words && button('Undo', putBack, { id: 'undo-put', kind: 'quiet', key: 'u' }),
    );
  }

  // --- The chosen offer ---

  // Its text is fetched when it is chosen, and when its line in the list changes.
  let shownFor = '';
  async function load() {
    const id = selected;
    const offer = await findOffer(id);
    if (id !== selected) return;
    if (!offer) {
      shown = null;
      refresh(detail, h('p.note', {}, 'This offer is not on its company’s board any more.'));
      return;
    }
    const isNew = shown?.id !== id;
    shown = offer;
    drawDetail(offer);
    if (isNew) detail.scrollTop = 0;
  }

  function drawDetail(offer) {
    refresh(
      detail,
      h('a.back', { href: '#find' }, '← All of them'),
      h(
        'header.offer',
        {},
        h('h2', {}, offer.title),
        h('p.soft', {}, [offer.company, offer.places.join('; '), offer.pay].filter(Boolean).join(' · ')),
        h('p.soft.small', {}, `${offer.whence} · ${posted(offer)} · `, outside(offer.url, 'Open the posting')),
        h(
          'div.acts',
          {},
          actsOn(offer).map((act) =>
            button(act.label, act.run, { id: `act-${act.key}`, kind: act.first ? 'go' : '', key: act.key }),
          ),
        ),
      ),
      offer.is_gone && h('p.warn', {}, 'The company has taken this offer off its board.'),
      offer.terms.length > 0 &&
        h(
          'div.shares',
          {},
          h('span.cap', {}, 'Words it shares with your CV'),
          h('p', {}, offer.terms.map((term) => h('span.term', {}, term))),
        ),
      posting(offer.text).element,
    );
  }

  function drawStart() {
    refresh(
      detail,
      h(
        'div.start',
        {},
        h('h2', {}, 'Offers from the companies themselves'),
        h(
          'p.note',
          {},
          `This asks the public job boards of ${finds.looked.boards} companies around San Francisco that work with AI, and keeps the engineering and research offers. After the first time it looks once a day while it runs. Nothing about you is sent.`,
        ),
        h(
          'div.acts',
          {},
          button('Look now', () => finderCommand('look'), { id: 'first-look', kind: 'go' }),
          button('Change what to look for', edit, { id: 'first-edit' }),
          button('Add one you have', openAdding, { id: 'first-add' }),
        ),
      ),
    );
  }

  function drawNothingChosen() {
    shown = null;
    if (!finds.looked.at && !finds.looked.progress) drawStart();
    else refresh(detail);
    // Beside the list there is always an offer to look at: where the person was.
    const rows = stillIn(finds.found, 'open');
    if (!BESIDE_EACH_OTHER.matches || !rows.length) return;
    const known = rows.find((row) => row.id === left.next);
    if (!known) list.scrollTop = 0;
    location.replace(`#${addressOf((known ?? rows[0]).id)}`);
  }

  return {
    element,
    show(nextFinds, nextSearch, id, saved) {
      const chose = id !== selected;
      const hasCome = isAnother && nextFinds && nextFinds !== finds;
      if (chose && !selected) left.page = scrollY;
      [finds, search, selected] = [nextFinds, nextSearch, id];
      left.next = id ?? left.next;
      if (!finds) return;
      element.classList.toggle('one', Boolean(id));
      refresh(home, h('a.cap', { href: '#offers/find', 'data-id': 'home' }, `← Your offers${saved ? `, ${saved} saved` : ''}`));
      drawStatus();
      drawList();
      // On a phone the page itself scrolls, and the list and an offer take turns.
      if (chose && !BESIDE_EACH_OTHER.matches) scrollTo(0, id ? 0 : left.page);
      if (editing?.element.isConnected && search) editing.show(search);
      const row = [finds.found, finds.dismissed].flat().find((r) => r.id === id);
      const nowFor = JSON.stringify([id, row]);
      if (!id) drawNothingChosen();
      else if (chose || nowFor !== shownFor)
        load().catch(() => announce('The control center does not answer. Is it still running?'));
      shownFor = nowFor;
      if (!hasCome) return;
      isAnother = false;
      // What is acted on must be in the list that the person sees.
      if (id && !row && BESIDE_EACH_OTHER.matches) location.replace('#find');
    },
    close() {
      clearTimeout(waiting);
      left.scroll = list.scrollTop;
      if (!selected) left.page = scrollY;
    },
  };
}
