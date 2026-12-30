// Start the page, follow the address, and draw what the server says is so.
import { catalogue, follow } from './api.js';
import { $, h, refresh } from './dom.js';
import { createDesk } from './desk.js';
import { closeDrawer } from './drawer.js';
import { applications, cover, isAdding, offers } from './sheets.js';

const SHEETS = { cover, offers, applications };
const TITLES = { cover: 'Cover', offers: 'Offers', applications: 'Applications' };
const now = { overview: null, desk: null, turn: null };
let data;
let desk;
let following;

const address = () => location.hash.slice(1).split('/');

function draw() {
  const [sheet, offer, tab] = address();
  document.body.classList.toggle('at-desk', sheet === 'desk');
  if (sheet === 'desk') {
    if (now.desk?.id === offer) desk.show(now.desk, now.turn, tab || 'pages');
    return;
  }
  if (!now.overview) return;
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
  const working = all.filter((offer) => offer.working).length;
  refresh(
    $('#rail'),
    line('A-00', 'cover'),
    line('A-01', 'offers', all.filter((o) => ['reading', 'tailoring'].includes(o.stage)).length),
    line('A-02', 'applications', all.filter((o) => ['approved', 'applied'].includes(o.stage)).length),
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
  const wanted = sheet === 'desk' ? offer : null;
  if (wanted !== following) {
    desk?.close();
    desk = wanted && createDesk(wanted, data);
    [now.desk, now.turn, following] = [null, null, wanted];
    $('main').replaceChildren(desk ? desk.element : h('p.loading', {}, 'One moment…'));
    delete $('main').dataset.sheet;
    follow(wanted, hear);
  } else if (!wanted) {
    scrollTo(0, 0);
  }
  draw();
}

function hear(part, value) {
  if (part === 'refused') {
    $('main').replaceChildren(
      h('p.loading', {}, 'This offer is not on the board. ', h('a', { href: '#cover' }, 'Back to the cover')),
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
  following = undefined;
  turnTo();
} catch (error) {
  $('main').replaceChildren(h('p.loading', {}, error.message || 'The control center does not answer.'));
}
