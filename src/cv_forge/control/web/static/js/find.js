// Find offers: what the companies' boards list on the left, the chosen one on
// the right with its match. One key each to read, tailor, keep or dismiss.
import { findCommand, finderCommand, findOffer } from './api.js';
import { HALTED } from './chat.js';
import { ago, announce, button, count, h, outside, refresh } from './dom.js';
import { openDrawer } from './drawer.js';
import { dial, matchPlan, strip } from './match.js';
import { createSearch } from './search.js';

const FIRST = 5;
const MORE = 40;
// The server shows no more, and takes no longer filter.
const MOST = 400;
const LONGEST_FILTER = 80;
const ORDERS = { words: 'Shared words', newest: 'Newest' };
const ENOUGH_LETTERS_LATER = 250;
const PLACES_SHOWN = 4;

// What was filtered survives a look at another sheet.
const wanted = { words: '', order: 'words', most: MORE };
export const findingQuery = () => `sheet=find&${new URLSearchParams(wanted)}`;
const addressOf = (id) => `find/${encodeURIComponent(id)}`;
const go = (hash) => {
  location.hash = hash;
};

// `ask()` follows the shelf again after the filter or the order changed.
export function createFinder(ask) {
  let finds;
  let search;
  let selected;
  let shown = null;
  let shownFor = '';
  let last = null;
  let focusOn = null;
  let editing = null;
  const status = h('div.status');
  const undo = h('div.undo', { role: 'status' });
  const list = h('div.scroll.list', { onkeydown: key });
  const detail = h('section.scroll.detail', { 'aria-label': 'The chosen offer', tabindex: 0 });
  const orders = h('div.group', { role: 'group', 'aria-label': 'Order' });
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
      h('header', {}, h('h1', {}, 'Find offers'), status, h('div.filter', {}, filter, orders)),
      list,
      undo,
    ),
    detail,
  );

  let waiting;
  function typed() {
    clearTimeout(waiting);
    waiting = setTimeout(() => again({ words: filter.value.trim(), most: MORE }), ENOUGH_LETTERS_LATER);
  }

  function again(change) {
    Object.assign(wanted, change);
    ask();
  }

  // --- The list ---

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
    );
    refresh(
      orders,
      Object.entries(ORDERS).map(([order, name]) =>
        button(name, () => again({ order }), { id: `order-${order}`, pressed: wanted.order === order }),
      ),
    );
  }

  function edit() {
    editing = createSearch(search);
    openDrawer('What to look for', editing.element);
  }

  function drawList() {
    const { read, later, found, dismissed } = finds;
    const unread = found.filter((row) => !row.reading);
    const nothing = !read.length && !found.length;
    refresh(
      list,
      nothing && h('p.note', {}, emptyWords()),
      read.length > 0 && zone('Read, closest to your CV first', read),
      finds.reading > 0 &&
        h('div.acts', {}, button('Stop reading', () => finderCommand('stop_reading'), { id: 'stop-reading' })),
      found.length > 0 && [
        zone(
          `Not read yet: ${finds.found_in_all.toLocaleString()}`,
          found,
          unread.length > 1 &&
            finds.reading === 0 &&
            button(
              `Have Claude read the first ${Math.min(FIRST, unread.length)}`,
              () => finderCommand('read', { ids: unread.slice(0, FIRST).map((row) => row.id) }),
              { id: 'read-first' },
            ),
        ),
        finds.found_in_all > found.length &&
          (wanted.most < MOST
            ? button('Show more', () => again({ most: Math.min(wanted.most + MORE, MOST) }), { id: 'more' })
            : h('p.note', {}, `These are the first ${MOST}. Name a company, a title or a place to see others.`)),
      ],
      later.length > 0 && folded('later', `Kept for later: ${later.length}`, later),
      dismissed.length > 0 && folded('dismissed', `Not for you: ${finds.dismissed_in_all}`, dismissed),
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
  }

  function emptyWords() {
    if (finds.looked.progress) return 'The offers that fit appear here as each board answers.';
    if (wanted.words) return `No offer names “${wanted.words}”.`;
    return finds.looked.at
      ? 'No open offer fits what you look for. Widen the titles or the places.'
      : 'Look at the boards to see which offers fit.';
  }

  const zone = (title, rows, act) => [
    h('div.zone', {}, h('h2.cap', {}, title), act),
    h('ul', {}, rows.map((row) => h('li', {}, line(row)))),
  ];
  const folded = (name, title, rows) =>
    h(
      'details',
      { 'data-id': name },
      h('summary', {}, title),
      h('ul', {}, rows.map((row) => h('li', {}, line(row)))),
    );

  function line(row) {
    const place = row.place && row.more_places ? `${row.place} +${row.more_places}` : row.place;
    return h(
      'a.find',
      {
        href: `#${addressOf(row.id)}`,
        'data-id': row.id,
        'aria-current': row.id === selected && 'true',
      },
      h('span.name', {}, row.title),
      row.posted_on && h('span.cap.when', {}, ago(row.posted_on)),
      h('span.soft.small', {}, [row.company, place, row.pay].filter(Boolean).join(' · ')),
      dial(row.figure),
      h('span.fits', {}, fits(row)),
    );
  }

  function fits(row) {
    if (row.reading?.trouble) return h('span.soft.small', {}, 'Not read: open it to see why');
    if (row.reading)
      return h('span.working.small', {}, row.reading.has_begun ? 'Claude is reading it' : 'Waiting to be read');
    if (row.is_read)
      return [strip(row), row.gaps.length > 0 && h('span.gaps', {}, `Gap: ${row.gaps.slice(0, 2).join('; ')}`)];
    return row.terms.map((term) => h('span.term', {}, term));
  }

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
    const read = {
      label: offer.is_read ? 'Read it again' : 'Read it with Claude',
      key: 'r',
      run: () => finderCommand('read', { ids: [offer.id] }),
    };
    const tailor = { label: 'Tailor my CV to it', key: 't', run: () => take(offer) };
    const later = { label: 'Later', key: 'l', run: () => put(offer, 'later') };
    const no = { label: 'Not for me', key: 'x', run: () => put(offer, 'dismissed') };
    const back = { label: 'Bring it back', key: 'b', run: () => put(offer, 'open') };
    if (offer.standing === 'taken')
      return [{ label: 'Go on with your CV', key: 't', run: () => go(`desk/${offer.desk}`), first: true }];
    if (offer.standing === 'dismissed') return [{ ...back, first: true }];
    const decide = offer.standing === 'later' ? [back, no] : [later, no];
    if (offer.reading && !offer.reading.trouble) return [tailor, ...decide];
    return offer.is_read
      ? [{ ...tailor, first: true }, ...decide, read]
      : [{ ...read, first: true }, tailor, ...decide];
  }

  async function take(offer) {
    const taken = await findCommand(offer.id, 'take');
    if (taken) go(`desk/${taken.desk}/${offer.is_read ? 'offer' : 'pages'}`);
  }

  async function put(offer, standing) {
    const rows = lines();
    const place = rows.findIndex((row) => row.dataset.id === offer.id);
    const next = rows[place + 1] ?? rows[place - 1];
    const inList = list.contains(document.activeElement);
    if (!(await findCommand(offer.id, 'put', { standing }))) return;
    last = { id: offer.id, title: offer.title, standing: offer.standing };
    drawUndo({ later: 'Kept for later', dismissed: 'Put away', open: 'Brought back' }[standing]);
    if (standing === 'open' || !next) return void load();
    if (inList) focusOn = next.dataset.id;
    go(addressOf(next.dataset.id));
  }

  async function putBack() {
    const { id, standing } = last;
    if (!(await findCommand(id, 'put', { standing }))) return;
    last = null;
    drawUndo();
    focusOn = id;
    go(addressOf(id));
    load();
  }

  function drawUndo(words) {
    refresh(
      undo,
      words && h('span.small', {}, `${words}: ${last.title}`),
      words && button('Undo', putBack, { id: 'undo-put', kind: 'quiet', key: 'u' }),
    );
  }

  // --- The chosen offer ---

  // Its text and match are fetched when it is chosen, and when its line changes.
  async function load() {
    const id = selected;
    if (!id) return;
    const offer = await findOffer(id);
    if (id !== selected) return;
    if (!offer) {
      shown = null;
      refresh(detail, h('p.note', {}, 'This offer is not on its company’s board any more.'));
      return;
    }
    const isAnother = shown?.id !== id;
    shown = offer;
    drawDetail();
    if (isAnother) detail.scrollTop = 0;
  }

  function drawDetail() {
    const offer = shown;
    const places = offer.places.slice(0, PLACES_SHOWN).join('; ');
    const others = offer.places.length - PLACES_SHOWN;
    refresh(
      detail,
      h('a.back', { href: '#find' }, '← All offers'),
      h(
        'header.offer',
        {},
        dial(offer.figure, 'large'),
        h('h2', {}, offer.title),
        h(
          'p.soft',
          {},
          [
            offer.company,
            others > 0 ? `${places} and ${count(others, 'other place', 'other places')}` : places,
            offer.pay,
            offer.posted_on && `posted ${ago(offer.posted_on)}`,
          ]
            .filter(Boolean)
            .join(' · '),
        ),
        h(
          'div.acts',
          {},
          actsOn(offer).map((act) =>
            button(act.label, act.run, { id: `act-${act.key}`, kind: act.first ? 'go' : '', key: act.key }),
          ),
          outside(offer.url, 'Open the posting'),
        ),
      ),
      offer.is_gone && h('p.warn', {}, 'The company has taken this offer off its board.'),
      offer.is_out_of_date &&
        h('p.warn', {}, 'Your CV data changed since this was read, so there is no figure. Read it again.'),
      reading(offer),
      h(
        'details',
        { 'data-id': `text-${offer.id}`, open: !offer.is_read },
        h('summary', {}, 'The offer in full'),
        h('div.posting', {}, offer.text),
      ),
    );
  }

  function reading(offer) {
    const { reading: now } = offer;
    if (now?.trouble)
      return h('p.warn', { role: 'alert' }, (HALTED[now.trouble.why] ?? HALTED.failed)(now.trouble.detail));
    if (now)
      return h(
        'p.working',
        {},
        now.has_begun ? 'Claude is reading it. This takes about half a minute.' : 'Waiting for Claude.',
      );
    if (offer.is_read) return matchPlan(offer.id, offer.asks, offer.works);
    return (
      offer.terms.length > 0 &&
      h(
        'div.shares',
        {},
        h('span.cap', {}, 'Words it shares with your CV'),
        h('p', {}, offer.terms.map((term) => h('span.term', {}, term))),
        h('p.soft.small', {}, 'This only counts words. Claude’s reading shows what they ask and what in your work answers it.'),
      )
    );
  }

  function drawNothingChosen() {
    shown = null;
    const first = !finds.looked.at && !finds.looked.progress;
    refresh(
      detail,
      first
        ? h(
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
            ),
          )
        : h(
            'p.note',
            {},
            'Choose an offer to see it. With the focus on the list, the arrow keys move and the letters on the buttons act.',
          ),
    );
  }

  return {
    element,
    show(nextFinds, nextSearch, id) {
      const chose = id !== selected;
      [finds, search, selected] = [nextFinds, nextSearch, id];
      if (!finds) return;
      element.classList.toggle('one', Boolean(id));
      drawStatus();
      drawList();
      if (editing?.element.isConnected && search) editing.show(search);
      const row = [finds.read, finds.found, finds.later, finds.dismissed].flat().find((r) => r.id === id);
      const nowFor = JSON.stringify([id, row]);
      if (!id) {
        drawNothingChosen();
      } else if (chose || nowFor !== shownFor) {
        load().catch(() => announce('The control center does not answer. Is it still running?'));
      }
      shownFor = nowFor;
    },
    close: () => clearTimeout(waiting),
  };
}
