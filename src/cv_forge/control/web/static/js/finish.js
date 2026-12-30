// The last step: confirm the new words, approve, then send files or share a link.
import { command } from './api.js';
import { announce, button, count, h, mark, outside } from './dom.js';
import { editSentence, sources } from './content.js';
import { closeDrawer, openDrawer } from './drawer.js';

export function finish(view, data) {
  const { finish: last, cv } = view;
  const { approved } = last;
  return [
    step(
      'a',
      !last.waiting,
      last.waiting
        ? `Confirm ${count(last.waiting, 'new sentence', 'new sentences')}`
        : 'You stand behind every sentence',
      last.waiting > 0 && confirm(view),
    ),
    step(
      'b',
      approved?.is_current,
      approved?.is_current ? 'You approved this version' : 'Read both pages, then approve',
      !approved?.is_current && approve(view),
    ),
    step(
      'c',
      false,
      'Send it',
      approved ? sending(view, data) : h('p.soft', {}, 'Files and links appear here once you approve.'),
    ),
    approved &&
      step(
        'd',
        view.step === 'applied',
        view.step === 'applied' ? 'You applied' : 'Say when you have applied',
        h(
          'div.acts',
          {},
          button(
            view.step === 'applied' ? 'Not applied after all' : 'I applied',
            () => command(view.id, 'mark_applied', { applied: view.step !== 'applied' }),
            { id: 'applied', kind: view.step === 'applied' ? 'quiet' : 'go' },
          ),
          outside(view.url, 'Open the posting'),
        ),
        last.sent &&
          h(
            'p.soft.small',
            {},
            'You applied with an earlier version: ',
            h('a', { href: `/api/offers/${view.id}/files/${last.sent}/pdf`, download: '' }, 'its PDF'),
            '.',
          ),
      ),
  ];

  function confirm() {
    return [
      h(
        'p.soft',
        {},
        'The summary is the only new wording in this CV. Check that each sentence says no more than its sources.',
      ),
      h(
        'ol',
        {},
        cv.summary.map(
          (sentence, i) =>
            sentence.waits &&
            h(
              'li.stmt',
              {},
              h('p', {}, sentence.text),
              h(
                'div.acts',
                {},
                button(
                  'It is true',
                  () => command(view.id, 'vouch', { sentence: sentence.text, vouched: true }),
                  { id: `true-${i}`, kind: 'go', name: `It is true: ${sentence.text}` },
                ),
                button('Edit', () => editSentence(sentence, view, data), { id: `reword-${i}` }),
              ),
              sources(sentence, `check-${i}`),
            ),
        ),
      ),
    ];
  }

  function approve() {
    return [
      approved &&
        h(
          'p.soft',
          {},
          'You changed the CV since you approved it. The files and links below still show the approved one.',
        ),
      last.exposed.length > 0 &&
        h(
          'details',
          { 'data-id': 'exposed' },
          h('summary', {}, `Be ready to talk about ${count(last.exposed.length, 'point', 'points')}`),
          h(
            'ul',
            {},
            last.exposed.map((quote) => h('li.ev', {}, h('q', {}, quote))),
          ),
        ),
      h(
        'div.acts',
        {},
        button('Approve this version', () => command(view.id, 'approve', { revision: cv.revision }), {
          id: 'approve',
          kind: 'go',
          off: !last.can_approve,
        }),
        !last.can_approve &&
          h(
            'span.soft.small',
            {},
            last.waiting ? 'Confirm the sentences first.' : 'It has to print on two pages first.',
          ),
      ),
      h('p.soft.small', {}, 'This keeps the CV and the offer as they are now. Nothing is sent.'),
    ];
  }
}

const step = (letter, done, title, ...body) =>
  h('section.step', {}, mark(done ? '✓' : letter, done), h('div', {}, h('h2', {}, title), ...body));

function sending(view, data) {
  const { approved, links, cannot_publish: closed } = view.finish;
  const file = (kind, label, go) =>
    h(
      go ? 'a.button.go' : 'a.button',
      { href: `/api/offers/${view.id}/files/${approved.folder}/${kind}`, download: '' },
      label,
    );
  return [
    h('h3', {}, 'As a file'),
    h('div.acts', {}, file('pdf', 'Save the PDF', true), file('source', 'Save its source')),
    h('p.soft.small', {}, `The PDF is called ${approved.stem}.pdf.`),
    h('h3', {}, 'As a link'),
    links.map((link) => linkLine(link, view)),
    closed
      ? h('p.soft', {}, closed)
      : h(
          'div.acts',
          {},
          button('Make a private link…', () => makePrivate(view), { id: 'private' }),
          button('Make a public page…', () => makePublic(view, data), { id: 'public' }),
        ),
  ];
}

function linkLine(link, view) {
  const copy = () =>
    navigator.clipboard.writeText(link.url).then(
      () => announce('Link copied.'),
      () => announce('Copy it from the page: the browser did not allow it.'),
    );
  const kind = link.visibility === 'public' ? 'Public' : 'Private';
  const doing =
    { uploading: ', uploading…', withdrawing: ', being withdrawn…', failed: ', not confirmed' }[link.state] ??
    '';
  const busy = link.state === 'uploading' || link.state === 'withdrawing';
  return h(
    'div.link',
    {},
    h('span.cap', {}, kind + doing),
    outside(link.url, link.url),
    link.trouble && h('p.warn', { role: 'alert' }, link.trouble),
    link.state === 'live' && !link.is_current && h('p.soft.small', {}, 'It shows an earlier version.'),
    !busy &&
      h(
        'div.acts',
        {},
        link.state === 'live' && button('Copy', copy, { id: `copy-${link.app}`, kind: 'go' }),
        (link.state === 'failed' || !link.is_current) &&
          button(
            link.state === 'failed' ? 'Try again' : 'Update it',
            () => command(view.id, 'update_link', { app: link.app }),
            { id: `update-${link.app}` },
          ),
        button('Withdraw…', () => withdraw(link, view), { id: `withdraw-${link.app}`, kind: 'quiet' }),
      ),
  );
}

function makePrivate(view) {
  openDrawer(
    'Make a private link',
    h(
      'p',
      {},
      'Your CV goes to a page of its own on Wasmer, under an address nobody can guess. Search engines are asked to leave it out.',
    ),
    h(
      'p',
      {},
      'Whoever has the link can read it and pass it on. The address does not name you or the company, but the CV does name you. You can withdraw it.',
    ),
    act('Publish it', () => command(view.id, 'publish', { visibility: 'private' })),
  );
}

function makePublic(view, data) {
  const plain = (words) =>
    words
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, '-')
      .replace(/^-|-$/g, '');
  const address = h('strong');
  const name = h('input', { id: 'page-name', value: plain(data.person), oninput: show });
  function show() {
    address.textContent = `https://cv-${plain(name.value)}.wasmer.app/`;
  }
  show();
  openDrawer(
    'Make a public page',
    h(
      'p',
      {},
      'Anybody can find this page, and search engines may list it. Leave the company’s name out if it should not be known that you applied.',
    ),
    h('label.cap', { for: 'page-name' }, 'Name in the address'),
    name,
    h('p', {}, address),
    act('Publish it', () => command(view.id, 'publish', { visibility: 'public', name: name.value })),
  );
}

function withdraw(link, view) {
  openDrawer(
    'Withdraw this link',
    h('p', {}, link.url),
    h(
      'p',
      {},
      'The page and its PDF are deleted from Wasmer. People you sent it to find nothing there, but copies they saved are theirs. The same link cannot be brought back.',
    ),
    act('Withdraw it', () => command(view.id, 'withdraw', { app: link.app })),
  );
}

// A button for what cannot be taken back at a click: it says when it is under way.
function act(label, run) {
  const go = button(
    label,
    async () => {
      go.disabled = true;
      announce('One moment…');
      if (await run()) {
        closeDrawer();
        announce('Done.');
      } else go.disabled = false;
    },
    { kind: 'go' },
  );
  return h('div.acts', {}, go, button('Not now', closeDrawer));
}
