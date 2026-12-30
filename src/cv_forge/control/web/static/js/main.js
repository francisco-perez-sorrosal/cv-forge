// Start the page, follow the address, and draw what the server says is so.
import { catalogue, follow } from './api.js';
import { $, h, refresh } from './dom.js';
import { createDesk } from './desk.js';
import { createFinder, findingQuery } from './find.js';
import { closeDrawer } from './drawer.js';
import { applications, cover, isAdding, offers } from './sheets.js';

const SHEETS = { cover, offers, applications };
const TITLES = { cover: 'Cover', find: 'Find', offers: 'Offers', applications: 'Applications' };
const now = { overview: null, desk: null, turn: null, finds: null, search: null };
let data;
let desk;
let finder;
// Where the reader is: at one desk, at the finder, or at the plain sheets.
let place;
let following;

const address = () => location.hash.slice(1).split('/').map(decodeURIComponent);

// News may come when the address has changed and `turnTo` has yet to hear of it:
// the sheet is not there then, and is drawn when it is.
function draw() {
  const [sheet, offer, tab] = address();
  document.body.classList.toggle('at-desk', sheet === 'desk');
  document.body.classList.toggle('at-find', sheet === 'find');
  if (sheet === 'desk') {
    if (now.desk?.id === offer) desk?.show(now.desk, now.turn, tab || 'pages');
    return;
  }
  if (!now.overview) return;
  if (sheet === 'find') {
    document.title = `${TITLES.find} · CV control center`;
    finder?.show(now.finds, now.search, offer);
    rail('find');
    return;
  }
  const name = SHEETS[sheet] ? sheet : 'cover';
  document.title = `${TITLES[name]} · CV control center`;
  // The form of an offer being pasted is left alone while news comes in.
  const typing = isAdding() && $('main').dataset.sheet === name;
  if (!typing) refresh($('main'), SHEETS[name](now.overview));
  $('main').dataset.sheet = name;
  rail(name);
}

function rail(current) {
  const line = (ref, name, number) =>
    h(
      'a',
      { href: `#${name}`, 'data-id': `to-${name}`, 'aria-current': current === name && 'page' },
      h('span.cap', {}, ref),
      TITLES[name],
      number > 0 && h('b', {}, String(number)),
    );
  const all = now.overview.offers;
  const working = all.filter((offer) => offer.working).length + now.overview.being_read;
  refresh(
    $('#rail'),
    line('A-00', 'cover'),
    line('A-01', 'find', now.overview.to_decide),
    line('A-02', 'offers', all.filter((o) => ['reading', 'tailoring'].includes(o.stage)).length),
    line('A-03', 'applications', all.filter((o) => ['approved', 'applied'].includes(o.stage)).length),
    h(
      'div.block',
      {},
      h('span.cap', {}, 'Claude'),
      h('span', {}, working ? `Working on ${working}` : 'Idle'),
      h('span.soft', {}, 'Your own login. It can read offers and write drafts, nothing else.'),
    ),
  );
}

function turnTo() {
  closeDrawer();
  const [sheet, offer] = address();
  const wanted = sheet === 'desk' ? `desk/${offer}` : sheet === 'find' ? 'find' : 'sheets';
  if (wanted !== place) {
    (desk ?? finder)?.close();
    desk = sheet === 'desk' ? createDesk(offer, data) : null;
    finder = sheet === 'find' ? createFinder(listen) : null;
    [now.desk, now.turn, now.finds, now.search] = [null, null, null, null];
    place = wanted;
    $('main').replaceChildren((desk ?? finder)?.element ?? h('p.loading', {}, 'One moment…'));
    delete $('main').dataset.sheet;
  } else if (wanted === 'sheets') {
    scrollTo(0, 0);
  }
  listen();
  draw();
}

// Follow what the sheet in view needs, unless that is followed already.
function listen() {
  const [sheet, offer] = address();
  const query = desk ? `desk=${encodeURIComponent(offer)}` : sheet === 'find' ? findingQuery() : '';
  if (query === following) return;
  following = query;
  follow(query, hear);
}

function hear(part, value) {
  if (part === 'refused') {
    $('main').replaceChildren(
      h('p.loading', {}, desk ? 'This offer is not on the board. ' : 'The control center did not answer. Load the page again. ', h('a', { href: '#cover' }, 'Back to the cover')),
    );
    return;
  }
  now[part] = value;
  draw();
}

try {
  // `now` is for what stays open while the CV moves on: a drawer.
  data = { ...(await catalogue()), now: () => now.desk };
  addEventListener('hashchange', turnTo);
  turnTo();
} catch (error) {
  $('main').replaceChildren(h('p.loading', {}, error.message || 'The control center does not answer.'));
}
