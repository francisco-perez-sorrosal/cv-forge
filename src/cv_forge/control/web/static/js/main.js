// Start the page, follow the address, and draw what the server says is so.
//
// There are four sheets: `#offers`, every offer under its step; `#find`, what
// there is to choose from; `#offer/<id>/<step>`, one offer at one step; and
// `#gaps/<topic>`, what the matched offers ask for and the CV does not show.
import { catalogue, follow } from './api.js';
import { $, h, outside, posted, refresh } from './dom.js';
import { createDesk } from './desk.js';
import { createFinder, findingQuery } from './find.js';
import { closeDrawer } from './drawer.js';
import { createGaps } from './gaps.js';
import { STEPS, addressOf, lineOf, lineOfAll } from './line.js';
import { dial } from './match.js';
import { wall } from './wall.js';
import { createWeighing } from './weigh.js';

const SHEETS = ['offers', 'find', 'offer', 'gaps'];
const CREATE = { find: () => createFinder(listen), gaps: createGaps };
const DESK_STEPS = ['match', 'tailor', 'send'];
const NOTHING = { gaps: null, pipeline: null, desk: null, find: null, turn: null, finds: null, search: null };
const now = { ...NOTHING };
let data;
// The sheet in view, when it is one that lives on while news comes in.
let sheet;
let place;
let following;
// A column of the wall to go to once it is there.
let aim;

function address() {
  const [name, ...rest] = location.hash.slice(1).split('/').map(decodeURIComponent);
  return SHEETS.includes(name) ? [name, ...rest] : ['offers'];
}

// News may come when the address has changed and `turnTo` has yet to hear of it:
// the sheet is not there then, and is drawn when it is.
function draw() {
  const [name, id, step, part] = address();
  if (placeOf(name, id) !== place) return;
  if (name === 'offer') drawOffer(step, part);
  else if (now.pipeline) ({ find: drawFind, gaps: drawGaps, offers: drawWall })[name](id);
}

function drawWall() {
  titled('Your offers');
  refresh($('#top'), lineOfAll(now.pipeline));
  refresh($('#main'), wall(now.pipeline, now.gaps));
  if (aim) {
    const column = $(`#at-${CSS.escape(aim)}`);
    column?.focus();
    column?.scrollIntoView({ block: 'nearest' });
    aim = null;
  }
}

function drawFind(id) {
  titled('Find offers');
  refresh($('#top'), lineOfAll(now.pipeline, 'find'));
  sheet.show(now.finds, now.search, id, now.pipeline.steps.find.length);
}

function drawGaps(id) {
  titled('Gaps');
  refresh($('#top'), lineOfAll(now.pipeline));
  sheet.show(now.gaps, now.pipeline, id);
}

function drawOffer(asked, part) {
  const view = now.desk ?? now.find;
  if (!view) return;
  // An offer that got a CV goes on at its desk.
  if (now.find?.desk) {
    location.replace(`#${addressOf(now.find.desk, 'match')}`);
    return;
  }
  const step = now.desk && DESK_STEPS.includes(asked) ? asked : 'match';
  if (!sheet) {
    sheet = now.desk ? createDesk(view.id, data) : createWeighing();
    $('#main').replaceChildren(sheet.element);
  }
  const name = [view.title, view.company].filter(Boolean).join(', ');
  titled(`${name} · ${STEPS[step]}`);
  refresh($('#top'), heading(view, name), lineOf(view, step));
  if (now.desk) sheet.show(view, now.turn, step, part, now.gaps);
  else sheet.show(view, now.gaps);
}

const heading = (view, name) =>
  h(
    'div.heading',
    {},
    h('a.cap', { href: '#offers', 'data-id': 'home' }, '← Your offers'),
    dial(view.figure),
    h(
      'div',
      {},
      h('h1', {}, name),
      h(
        'p.soft.small',
        {},
        [view.place, posted(view)].filter(Boolean).join(' · '),
        ' · ',
        outside(view.url, view.whence) || view.whence,
      ),
    ),
  );

const titled = (words) => {
  document.title = `${words} · CV control center`;
};
const placeOf = (name, id) => (name === 'offer' ? `offer/${id}` : name);

function turnTo() {
  const [name, id] = address();
  // A list chooses by itself what is shown beside it: no reason to close a drawer.
  if (!(name in CREATE) || name !== place) closeDrawer();
  if (name === 'offers') aim = id;
  if (placeOf(name, id) !== place) {
    const isFirst = place === undefined;
    sheet?.close();
    Object.assign(now, NOTHING);
    place = placeOf(name, id);
    sheet = CREATE[name]?.();
    document.body.dataset.sheet = name;
    $('#main').replaceChildren(sheet?.element ?? h('p.loading', {}, 'One moment…'));
    // What was pressed to get here is gone: go on from the new sheet.
    if (!isFirst) $('#main').focus({ preventScroll: true });
    scrollTo(0, 0);
  }
  listen();
  draw();
}

// Follow what the sheet in view needs, unless that is followed already.
function listen() {
  const [name, id] = address();
  const query = { offer: `offer=${encodeURIComponent(id)}`, find: findingQuery(), gaps: 'sheet=gaps', offers: '' }[name];
  if (query === following) return;
  following = query;
  follow(query, hear);
}

function hear(part, value) {
  if (part === 'refused') {
    const words = place.startsWith('offer/') ? 'This offer is not here any more. ' : 'The control center did not answer. Load the page again. ';
    $('#main').replaceChildren(h('p.loading', {}, words, h('a', { href: '#offers' }, 'See your offers')));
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
  $('#main').replaceChildren(h('p.loading', {}, error.message || 'The control center does not answer.'));
}
