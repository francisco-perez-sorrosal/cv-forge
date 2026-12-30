// What to look for and on whose boards, in the drawer.
import { finderCommand } from './api.js';
import { announce, button, count, h, refresh } from './dom.js';

const LISTS = {
  titles: ['Titles that fit', 'A title has to hold one of these.'],
  not_titles: ['Titles to leave out', 'One of these is enough to leave an offer out.'],
  places: ['Places', 'An offer has to be in one of these.'],
  focus: ['What the work should be about', 'This only puts the offers in order. It hides none.'],
};

const split = (text) => [...new Set(text.split(/[,\n]/).map((word) => word.trim()).filter(Boolean))];

export function createSearch(search) {
  const fields = Object.fromEntries(
    Object.keys(LISTS).map((name) => [
      name,
      h('textarea', {
        id: `look-${name}`,
        rows: 3,
        'aria-describedby': `about-${name}`,
        value: search[name].join(', '),
      }),
    ]),
  );
  const remote = h('input', { type: 'checkbox', id: 'look-remote', checked: search.remote });
  const link = h('input', { id: 'board-link', type: 'url', placeholder: 'https://jobs.ashbyhq.com/company' });
  const company = h('input', { id: 'board-company' });
  const boards = h('div');

  async function save(event) {
    event.preventDefault();
    const { focus, ...lists } = Object.fromEntries(
      Object.entries(fields).map(([name, field]) => [name, split(field.value)]),
    );
    const criteria = { ...lists, remote: remote.checked };
    if (await finderCommand('change_search', { criteria, focus })) announce('Saved. The list follows.');
  }

  async function add(event) {
    event.preventDefault();
    if (!link.value.trim()) {
      announce('Paste a link to one of the company’s jobs first.');
      link.focus();
      return;
    }
    adding.disabled = true;
    const added = await finderCommand('add_board', { link: link.value, company: company.value });
    adding.disabled = false;
    if (!added) return;
    [link.value, company.value] = ['', ''];
    link.focus();
  }

  function show(now) {
    refresh(
      boards,
      h('h3', {}, `${count(now.boards.length, 'company', 'companies')} looked at`),
      h(
        'ul.boards',
        {},
        now.boards.map((board) =>
          h(
            'li',
            {},
            h('span', {}, board.company),
            h('span.soft.small', {}, board.trouble ? `No answer: ${board.trouble}` : count(board.found, 'offer fits', 'offers fit')),
            button('Remove', () => finderCommand('remove_board', { id: board.id }), {
              id: `remove-${board.id}`,
              kind: 'quiet',
              name: `Remove ${board.company}`,
            }),
          ),
        ),
      ),
    );
  }

  const adding = h('button', { type: 'submit' }, 'Add this company');
  const element = h(
    'div.search',
    {},
    h(
      'form',
      { onsubmit: save },
      Object.entries(LISTS).map(([name, [title, about]]) =>
        h(
          'div',
          {},
          h('label.cap', { for: `look-${name}` }, title),
          fields[name],
          h('p.soft.small', { id: `about-${name}` }, about),
        ),
      ),
      h('label.check', {}, remote, 'Remote jobs in the United States as well'),
      h('div.acts', {}, h('button.go', { type: 'submit' }, 'Save')),
    ),
    h(
      'form',
      { onsubmit: add },
      h('h3', {}, 'Add a company'),
      h('p.soft.small', {}, 'Any company whose jobs are on Ashby, Greenhouse or Lever: paste the link of one of them.'),
      h('div', {}, h('label.cap', { for: 'board-link' }, 'Link to a job'), link),
      h('div', {}, h('label.cap', { for: 'board-company' }, 'Name of the company (optional)'), company),
      h('div.acts', {}, adding),
    ),
    boards,
  );
  show(search);
  return { element, show };
}
