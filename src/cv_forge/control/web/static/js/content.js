// The words of the CV, to change by hand: swap, move, drop, add, edit the summary.
import { command } from './api.js';
import { announce, button, count, h } from './dom.js';
import { closeDrawer, openDrawer } from './drawer.js';

export function content(view, data, chat) {
  const { cv } = view;
  // A drawer may have been open while the CV changed: what it chose goes into
  // the CV as it is now, and never over somebody else's change.
  const repick = (change) => {
    const latest = data.now().cv;
    const picks = change(latest.picks);
    if (!picks) {
      announce('That statement is not in the CV any more.');
      return null;
    }
    return command(view.id, 'change', { on: latest.revision, edit: { picks } });
  };
  const others = (role) =>
    data.statements.filter((s) => (!role || s.role === role) && !cv.picks.includes(s.id));
  const choose = (title, statements, take, quote) =>
    openDrawer(
      title,
      quote && h('q.ev', {}, quote),
      search(statements, data, async (id) => {
        if (await take(id)) closeDrawer();
      }),
    );
  const swap = (statement, role) =>
    choose(
      'Swap this statement',
      others(role),
      (id) =>
        repick((picks) => picks.includes(statement.id) && picks.map((p) => (p === statement.id ? id : p))),
      statement.text,
    );
  const add = (role) => choose('Add a statement', others(role), (id) => repick((picks) => [...picks, id]));
  const move = (from, to, all, role) => {
    const order = moved(all, from, to, cv.jobs.find((job) => job.role === role).by_project);
    const own = new Set(order);
    return repick(
      (picks) =>
        order.every((id) => picks.includes(id)) && picks.map((p) => (own.has(p) ? order.shift() : p)),
    );
  };

  const line = (statement, i, all, role) =>
    h(
      'li.stmt',
      {},
      h('p', {}, statement.text),
      statement.why && h('p.soft.small', {}, statement.why),
      h(
        'div.acts',
        {},
        button('Ask about it', () => chat.pointAt(statement), { id: `ask-${statement.id}`, kind: 'quiet' }),
        button('Swap', () => swap(statement, role), { id: `swap-${statement.id}`, kind: 'quiet' }),
        button('↑', () => move(i, i - 1, all, role), {
          id: `up-${statement.id}`,
          kind: 'quiet',
          off: i === 0,
          name: 'Move up',
        }),
        button('↓', () => move(i, i + 1, all, role), {
          id: `down-${statement.id}`,
          kind: 'quiet',
          off: i === all.length - 1,
          name: 'Move down',
        }),
        button('Drop', () => repick((picks) => picks.filter((p) => p !== statement.id)), {
          id: `drop-${statement.id}`,
          kind: 'quiet',
          off: cv.picks.length === 1,
        }),
      ),
    );
  const job = ({ role, statements }) =>
    h(
      'section',
      {},
      heading(data.roles[role]),
      h(
        'ol',
        {},
        statements.map((statement, i) => line(statement, i, statements, role)),
      ),
      others(role).length > 0 &&
        button('Add from this job', () => add(role), { id: `add-${role}`, kind: 'quiet' }),
    );

  return [
    cv.gone.length > 0 &&
      h(
        'div.warn',
        {},
        h(
          'strong',
          {},
          `${count(cv.gone.length, 'statement is', 'statements are')} not in your CV data any more`,
        ),
        h(
          'div.acts',
          {},
          button('Take them out', () => repick((picks) => picks.filter((p) => !cv.gone.includes(p))), {
            id: 'take-out',
          }),
        ),
      ),
    cv.missing.length > 0 &&
      h(
        'div.warn',
        {},
        h('strong', {}, `${count(cv.missing.length, 'job', 'jobs')} of your public CV left out`),
        h('span', {}, 'A reader may see a gap.'),
        cv.missing.map((role) =>
          h(
            'div.acts',
            {},
            h('span', {}, `${data.roles[role].title}, ${data.roles[role].years}`),
            button('Add a statement', () => add(role), { id: `fill-${role}` }),
          ),
        ),
      ),
    h('h2', {}, 'Summary'),
    h(
      'ol',
      {},
      cv.summary.map((sentence, i) => summaryLine(sentence, i, view, data)),
    ),
    h('h2', {}, count(cv.picks.length, 'statement', 'statements')),
    cv.jobs.map(job),
    h('h2', {}, 'Also printed'),
    h(
      'dl.also',
      {},
      cv.skills.map((line) => [h('dt', {}, line.label), h('dd', {}, line.keywords.join(', '))]),
      plain('Patents', cv.patents),
      plain('Publications', cv.publications),
      plain('Education', cv.education),
    ),
    h('p.soft.small', {}, 'To change these, ask Claude.'),
  ];
}

// The ids of a job with the one at `from` moved to `to`. Where a job is told by
// project, a statement that leaves its project takes the whole project along.
function moved(all, from, to, byProject) {
  const ids = all.map((s) => s.id);
  if (!byProject || all[from].entry === all[to].entry) {
    [ids[from], ids[to]] = [ids[to], ids[from]];
    return ids;
  }
  const projects = [...new Set(all.map((s) => s.entry))];
  const [a, b] = [projects.indexOf(all[from].entry), projects.indexOf(all[to].entry)];
  [projects[a], projects[b]] = [projects[b], projects[a]];
  return projects.flatMap((project) => all.filter((s) => s.entry === project).map((s) => s.id));
}

const heading = (role) =>
  h(
    'div.role',
    {},
    h('h3', {}, role.title, h('span.soft', {}, ` ${role.employer}`)),
    h('span.cap', {}, role.years),
  );
const plain = (name, titles) =>
  titles.length > 0 && [
    h('dt', {}, name),
    h(
      'dd',
      {},
      h(
        'ul',
        {},
        titles.map((title) => h('li', {}, title)),
      ),
    ),
  ];

function summaryLine(sentence, i, view, data) {
  return h(
    'li.stmt',
    {},
    h('p', {}, sentence.text),
    sentence.waits && h('span.state.no', {}, 'New words: yours to confirm'),
    h(
      'div.acts',
      {},
      button('Edit', () => editSentence(sentence, view, data), { id: `edit-${i}`, kind: 'quiet' }),
      button(
        'Drop',
        () => resummarize(view, data, (summary) => summary.filter((s) => s.text !== sentence.text)),
        { id: `cut-${i}`, kind: 'quiet', off: view.cv.summary.length === 1 },
      ),
    ),
    sources(sentence, `sources-${i}`),
  );
}

export const sources = (sentence, id) =>
  h(
    'details',
    { 'data-id': id },
    h('summary', {}, `Rests on ${count(sentence.sources.length, 'source', 'sources')}`),
    h(
      'ul',
      {},
      sentence.sources.map((source) => h('li.ev', {}, source.text)),
    ),
  );

// Change the summary as it is now, not as it was when a drawer opened.
function resummarize(view, data, change) {
  const { revision, summary } = data.now().cv;
  const plain = summary.map(({ text, cites }) => ({ text, cites }));
  return command(view.id, 'change', { on: revision, edit: { summary: change(plain) } });
}

export function editSentence(sentence, view, data) {
  const place = view.cv.summary.findIndex((s) => s.text === sentence.text);
  let replaced = sentence.text;
  const box = h('textarea', { id: 'sentence', rows: 5, value: sentence.text });
  const news = h('div', { role: 'alert' });
  const keep = async () => {
    const { summary } = data.now().cv;
    if (!summary.some((s) => s.text === replaced)) {
      // The words typed stay in the box; saving again puts them in its place.
      const instead = summary[Math.min(place, summary.length - 1)].text;
      replaced = instead;
      news.replaceChildren(
        h(
          'div.warn',
          {},
          h('strong', {}, 'The summary changed while you were writing.'),
          h('span', {}, 'Save again to put your words in the place of this sentence:'),
          h('q', {}, instead),
        ),
      );
      return;
    }
    const text = box.value.trim();
    if (await resummarize(view, data, (all) => all.map((s) => (s.text === replaced ? { ...s, text } : s))))
      closeDrawer();
  };
  openDrawer(
    'Edit this sentence',
    h('label.cap', { for: 'sentence' }, 'Your words'),
    box,
    news,
    h('p.soft.small', {}, 'A figure has to stand in one of the sources.'),
    h('div.acts', {}, button('Save', keep, { kind: 'go' })),
    h('h3', {}, 'What it rests on'),
    h(
      'ul',
      {},
      sentence.sources.map((source) => h('li.ev', {}, source.text)),
    ),
  );
}

// Statements to choose from, narrowed by the words typed.
export function search(statements, data, take) {
  const list = h('div', { 'aria-live': 'polite' });
  const box = h('input', { type: 'search', id: 'find', oninput: fill });
  function fill() {
    const words = box.value.toLowerCase().split(/\s+/).filter(Boolean);
    const found = statements.filter((s) =>
      words.every((word) => `${s.text} ${s.entry}`.toLowerCase().includes(word)),
    );
    list.replaceChildren(
      h('p.cap', {}, `${found.length} to choose from`),
      ...found.map((s) =>
        h(
          'div.alt',
          {},
          h('span.cap', {}, `${s.entry}, ${data.roles[s.role].years}`),
          h('p', {}, s.text),
          h(
            'div',
            {},
            button('Use this', () => take(s.id), { name: `Use this: ${s.text}` }),
          ),
        ),
      ),
    );
  }
  fill();
  return [h('label.cap', { for: 'find' }, 'Search your CV'), box, list];
}
